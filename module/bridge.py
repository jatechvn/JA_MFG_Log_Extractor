"""Route target SSH/SFTP through the dual-NIC Windows bridge."""
import getpass
import ipaddress
import logging
import os
import socket
import threading
import warnings
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple, Union

import paramiko

from . import config
from .exceptions import SshConnectionError
from .winrm_socket import WinRMSocket

logger = logging.getLogger("log_downloader.bridge")


@dataclass
class BridgeSettings:
    mode: str = config.LOCAL_SETTINGS["bridge"].get("connection", "auto")
    host: str = config.LOCAL_SETTINGS["bridge"]["host"]
    username: str = config.LOCAL_SETTINGS["bridge"]["username"]
    password: str = field(default=config.LOCAL_SETTINGS["bridge"].get("password", ""), repr=False)
    transport: str = config.LOCAL_SETTINGS["bridge"].get("transport", "auto")
    ssh_port: int = config.LOCAL_SETTINGS["bridge"].get("ssh_port", 22)
    winrm_https: bool = config.LOCAL_SETTINGS["bridge"].get("winrm_https", False)
    target_network: str = config.LOCAL_SETTINGS["network"].get("target_network", "172.19.0.0/16")
    client_network: str = config.LOCAL_SETTINGS["network"].get("client_network", "172.21.0.0/16")

    def resolve_password(self) -> str:
        """Ask only when a bridge is actually needed; reuse for a batch."""
        if not self.password:
            self.password = os.environ.get("LOG_DL_BRIDGE_PASSWORD", "")
        if not self.password:
            self.password = config.LOCAL_SETTINGS["bridge"].get("password", "")
        if not self.password:
            self.password = os.environ.get("LOG_DL_WIN_PASSWORD", "")
        if not self.password:
            self.password = config.LOCAL_SETTINGS["windows_ssh"].get("password", "")
        if not self.password:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    self.password = getpass.getpass(
                        f"Mật khẩu bridge {self.username}@{self.host}: "
                    )
            except (EOFError, OSError, getpass.GetPassWarning) as exc:
                raise SshConnectionError(
                    "Không đọc được mật khẩu bridge; hãy điền bridge.password trong config.json hoặc đặt LOG_DL_BRIDGE_PASSWORD."
                ) from exc
        if not self.password:
            raise SshConnectionError("Chưa cung cấp mật khẩu máy bridge.")
        return self.password


def build_bridge_settings(
    mode: Optional[str] = None,
    transport: Optional[str] = None,
    host: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> BridgeSettings:
    """Khởi tạo BridgeSettings từ config.json kết hợp tham số CLI ghi đè."""
    b_cfg = config.LOCAL_SETTINGS["bridge"]
    n_cfg = config.LOCAL_SETTINGS["network"]
    return BridgeSettings(
        mode=mode or b_cfg.get("connection", "auto"),
        host=host or b_cfg.get("host", "172.21.168.241"),
        username=username or b_cfg.get("username", "V1801179"),
        password=password if password is not None else b_cfg.get("password", ""),
        transport=transport or b_cfg.get("transport", "auto"),
        ssh_port=int(b_cfg.get("ssh_port", 22)),
        winrm_https=bool(b_cfg.get("winrm_https", False)),
        target_network=n_cfg.get("target_network", "172.19.0.0/16"),
        client_network=n_cfg.get("client_network", "172.21.0.0/16"),
    )


def should_use_bridge(host: str, port: int, settings: BridgeSettings) -> bool:
    """Prefer reachable direct targets; otherwise bridge 172.19 from 172.21."""
    if settings.mode != "auto":
        return settings.mode == "bridge"
    try:
        target = ipaddress.ip_address(host)
    except ValueError:
        return False
    if target not in ipaddress.ip_network(settings.target_network):
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            # UDP connect selects the local route without sending any packet.
            probe.connect((settings.host, settings.ssh_port))
            local_ip = ipaddress.ip_address(probe.getsockname()[0])
        if local_ip not in ipaddress.ip_network(settings.client_network):
            return False
    except OSError:
        return False
    try:
        with socket.create_connection((host, port), timeout=2):
            return False
    except OSError:
        return True


class BridgeConnector:
    """Own the bridge SSH client; each target auth attempt gets a new stream."""

    def __init__(self, settings: BridgeSettings):
        self.settings = settings
        self._client: Optional[paramiko.SSHClient] = None
        self._selected_transport = settings.transport
        self._lock = threading.Lock()

    def _candidate_passwords(self) -> list[str]:
        pwd = self.settings.resolve_password()
        cands = [pwd]
        alt = pwd[:-1] if pwd.endswith(".") else (pwd + ".")
        if alt and alt not in cands:
            cands.append(alt)
        return cands

    def open_socket(self, host: str, port: int, timeout: int) -> Union[paramiko.Channel, WinRMSocket]:
        passwords = self._candidate_passwords()
        if self._selected_transport in ("auto", "ssh"):
            last_ssh_exc = None
            for pwd in passwords:
                try:
                    channel = self._open_ssh(host, port, pwd, timeout)
                    self.settings.password = pwd
                    self._selected_transport = "ssh"
                    return channel
                except paramiko.AuthenticationException as exc:
                    last_ssh_exc = exc
                    self.close()
                    continue
                except (paramiko.SSHException, OSError) as exc:
                    last_ssh_exc = exc
                    self.close()
                    break
            if self._selected_transport == "ssh" and last_ssh_exc is not None:
                raise SshConnectionError(
                    f"SSH bridge {self.settings.host} thất bại: {type(last_ssh_exc).__name__}"
                ) from last_ssh_exc
            logger.info("SSH bridge không khả dụng; thử WinRM qua %s", self.settings.host)
            self._selected_transport = "winrm"

        last_winrm_exc = None
        for pwd in passwords:
            try:
                sock = WinRMSocket(
                    self.settings.host, self.settings.username, pwd,
                    host, port, timeout, self.settings.winrm_https,
                )
                self.settings.password = pwd
                return sock
            except (OSError, ValueError) as exc:
                last_winrm_exc = exc
                continue
        raise SshConnectionError(
            f"WinRM bridge {self.settings.host} thất bại: {last_winrm_exc}"
        ) from last_winrm_exc

    def _open_ssh(self, host: str, port: int, password: str, timeout: int) -> paramiko.Channel:
        with self._lock:
            tp = self._client.get_transport() if self._client is not None else None
            if self._client is None or tp is None or not tp.is_active():
                if self._client is not None:
                    self._client.close()
                    self._client = None
                client = paramiko.SSHClient()
                client.load_system_host_keys()
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                try:
                    client.connect(
                        self.settings.host, port=self.settings.ssh_port,
                        username=self.settings.username, password=password,
                        timeout=timeout, banner_timeout=timeout, auth_timeout=timeout,
                        allow_agent=False, look_for_keys=False,
                    )
                    client.get_transport().set_keepalive(15)
                except (paramiko.SSHException, OSError):
                    client.close()
                    raise
                self._client = client
            active_tp = self._client.get_transport()
        return active_tp.open_channel(
            "direct-tcpip", (host, port), ("127.0.0.1", 0), timeout=timeout,
        )

    def close(self) -> None:
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None


class _BridgePoolSlot:
    def __init__(self, connector: BridgeConnector, max_channels: int):
        self.connector = connector
        self.max_channels = max_channels
        self.in_use = 0


class BridgeSessionPool:
    """Tái sử dụng kết nối Jump Host cho quét đa trạm, giới hạn cứng <= 4 kênh/kết nối SSH."""

    def __init__(
        self,
        settings: BridgeSettings,
        max_channels_per_conn: int = config.MAX_BRIDGE_CHANNELS_PER_CONN,
        max_conns: int = 3,
        connector_factory: Optional[Callable[[BridgeSettings], BridgeConnector]] = None,
    ):
        self.settings = settings
        self.max_channels_per_conn = max(1, min(int(max_channels_per_conn), 4))
        self.max_conns = max(1, int(max_conns))
        self._connector_factory = connector_factory or (lambda s: BridgeConnector(s))
        self._cond = threading.Condition()
        self._slots: List[_BridgePoolSlot] = []
        self._closed = False
        self.peak_channels_per_conn = 0

    def __enter__(self) -> "BridgeSessionPool":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def connection_count(self) -> int:
        with self._cond:
            return len(self._slots)

    def _acquire_slot(self, timeout: int) -> _BridgePoolSlot:
        with self._cond:
            while True:
                if self._closed:
                    raise SshConnectionError("BridgeSessionPool đã đóng.")
                available = [s for s in self._slots if s.in_use < s.max_channels]
                if available:
                    slot = min(available, key=lambda s: s.in_use)
                    slot.in_use += 1
                    if slot.in_use > self.peak_channels_per_conn:
                        self.peak_channels_per_conn = slot.in_use
                    return slot
                if len(self._slots) < self.max_conns:
                    slot = _BridgePoolSlot(self._connector_factory(self.settings), self.max_channels_per_conn)
                    slot.in_use = 1
                    self._slots.append(slot)
                    if slot.in_use > self.peak_channels_per_conn:
                        self.peak_channels_per_conn = slot.in_use
                    return slot
                self._cond.wait(timeout=max(0.1, float(timeout)))

    def _release_slot(self, slot: _BridgePoolSlot) -> None:
        with self._cond:
            if slot.in_use > 0:
                slot.in_use -= 1
            self._cond.notify_all()

    def open_socket(
        self, host: str, port: int, timeout: int
    ) -> Tuple[Union[paramiko.Channel, WinRMSocket], Callable[[], None]]:
        slot = self._acquire_slot(timeout)
        released = threading.Event()

        def _release_once() -> None:
            if not released.is_set():
                released.set()
                self._release_slot(slot)

        try:
            sock = slot.connector.open_socket(host, port, timeout)
        except Exception:
            _release_once()
            raise
        return sock, _release_once

    def close(self) -> None:
        with self._cond:
            self._closed = True
            slots = list(self._slots)
            self._slots.clear()
            self._cond.notify_all()
        for slot in slots:
            try:
                slot.connector.close()
            except Exception:
                pass
