# -*- coding: utf-8 -*-
"""Tầng kết nối SSH/SFTP qua Bridge gián tiếp (172.21.168.241 -> 172.19.*.*) và Selective Fast Fetch."""

import logging
import os
import posixpath
import socket
import stat
import sys
import time
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import paramiko

from . import config
from .bridge import BridgeConnector, BridgeSessionPool, BridgeSettings, should_use_bridge
from .exceptions import DownloadError, RemoteCommandError, SshConnectionError
from .log_finder import RemoteLogEntry
from .path_utils import normalize_remote_path, safe_mkdir, to_long_path
from .remote_commands import (
    DEFAULT_RECENT_SCAN_LIMIT,
    SELECTIVE_SKIP_DIRS,
    SELECTIVE_SKIP_SUFFIXES,
    SELECTIVE_STAGE_STEP_KEYWORDS,
    build_linux_find_command,
    build_linux_precompress_command,
    build_linux_recent_command,
    build_windows_find_command,
    build_windows_precompress_command,
    build_windows_recent_command,
    clamp_recent_limit,
    get_selective_step_keywords,
    infer_result_from_name,
    parse_find_output,
    should_keep_selective_relpath,
)

logger = logging.getLogger("ja_mfg_extractor.remote_fetcher")


class TransferProgress:
    """Hiển thị thanh tiến độ tải file SFTP trên CLI và/hoặc bắn callback cho Web SSE."""

    def __init__(
        self,
        label: str,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
        show_cli: bool = True,
    ):
        self.label = label[:42]
        self.full_label = label
        self.on_progress = on_progress
        self.show_cli = show_cli
        self.start_time = time.time()
        self.last_print = 0.0

    def update(self, transferred: int, total: int) -> None:
        now = time.time()
        if transferred < total and (now - self.last_print) < 0.15:
            return
        self.last_print = now
        if self.on_progress is not None:
            try:
                self.on_progress(self.full_label, int(transferred), int(total))
            except Exception:
                pass
        if not self.show_cli:
            return
        elapsed = max(0.001, now - self.start_time)
        speed_mb = (transferred / (1024 * 1024)) / elapsed
        total_mb = total / (1024 * 1024) if total > 0 else 0.0
        trans_mb = transferred / (1024 * 1024)
        pct = (transferred * 100.0 / total) if total > 0 else 100.0
        msg = f"\r  -> Đang tải {self.label}: {pct:5.1f}% ({trans_mb:.2f}/{total_mb:.2f} MB | {speed_mb:.2f} MB/s)"
        sys.stdout.write(msg)
        sys.stdout.flush()

    def finish(self) -> None:
        if self.show_cli:
            sys.stdout.write("\n")
            sys.stdout.flush()


def build_credentials_chain(
    custom_user: Optional[str] = None,
    custom_password: Optional[str] = None,
) -> Tuple[str, str, List[Tuple[str, str]]]:
    """Tạo danh sách tài khoản SSH ưu tiên: Linux root -> fallback_credentials -> Windows SSH."""
    if custom_user and custom_password is not None:
        return custom_user, custom_password, []

    primary_user = custom_user or config.DEFAULT_SSH_USER
    primary_pass = custom_password if custom_password is not None else config.DEFAULT_SSH_PASSWORD

    fallbacks: List[Tuple[str, str]] = []
    for fb_user, fb_pass in config.LOCAL_SETTINGS.get("ssh", {}).get("fallback_credentials", []):
        if fb_user and fb_pass and (fb_user, fb_pass) != (primary_user, primary_pass):
            fallbacks.append((fb_user, fb_pass))

    win_user = config.DEFAULT_WIN_SSH_USER
    win_pass = config.DEFAULT_WIN_SSH_PASSWORD
    if win_user and win_pass:
        for cand_pw in (win_pass, win_pass[:-1] if win_pass.endswith(".") else f"{win_pass}."):
            if cand_pw and (win_user, cand_pw) != (primary_user, primary_pass):
                if (win_user, cand_pw) not in fallbacks:
                    fallbacks.append((win_user, cand_pw))

    return primary_user, primary_pass, fallbacks


class SshLogService:
    """Quản lý phiên SSH/SFTP tới máy test (trực tiếp hoặc qua Bridge 172.21.168.241)."""

    def __init__(
        self,
        host: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        port: int = config.DEFAULT_SSH_PORT,
        timeout: int = config.SSH_CONNECT_TIMEOUT_SEC,
        fallback_credentials: Optional[List[Tuple[str, str]]] = None,
        enable_precompress: bool = config.ENABLE_REMOTE_PRECOMPRESS,
        bridge_settings: Optional[BridgeSettings] = None,
        show_progress: bool = True,
        bridge_pool: Optional[BridgeSessionPool] = None,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
    ):
        if username is None or password is None:
            p_user, p_pass, auto_fb = build_credentials_chain(username, password)
            self.username = p_user
            self.password = p_pass
            self.fallback_credentials = fallback_credentials if fallback_credentials is not None else auto_fb
        else:
            self.username = username
            self.password = password
            self.fallback_credentials = fallback_credentials or []

        self.host = host
        self.port = port
        self.timeout = timeout
        self.enable_precompress = enable_precompress
        self._ssh_client: Optional[paramiko.SSHClient] = None
        self.bridge_settings = bridge_settings
        self.bridge_pool = bridge_pool
        self._bridge: Optional[BridgeConnector] = None
        self._pool_release: Optional[Callable[[], None]] = None
        self.remote_os: str = "linux"
        self.show_progress = show_progress
        self.on_progress = on_progress
        self.used_bridge: bool = False

    def _make_progress(self, label: str) -> Optional[TransferProgress]:
        if not self.show_progress and self.on_progress is None:
            return None
        return TransferProgress(label, on_progress=self.on_progress, show_cli=self.show_progress)

    def connect(self) -> None:
        """Thực hiện kết nối SSH tới máy đích (tự động qua Bridge nếu khác lớp mạng)."""
        if config.CONFIG_ERROR_MSG and not self.password:
            raise SshConnectionError(config.CONFIG_ERROR_MSG)
        if not self.password and not self.fallback_credentials:
            raise SshConnectionError(
                f"Chưa cấu hình mật khẩu SSH trong '{config.CONFIG_PATH}'. "
                f"Hãy sao chép 'config_sample.json' thành 'config.json' và điền mật khẩu."
            )

        credentials_to_try = [(self.username, self.password)]
        for cred in self.fallback_credentials:
            if cred not in credentials_to_try:
                credentials_to_try.append(cred)

        last_auth_error = None
        connected_client = None

        if self.bridge_settings and should_use_bridge(self.host, self.port, self.bridge_settings):
            if self.bridge_pool is None:
                self._bridge = BridgeConnector(self.bridge_settings)
            self.used_bridge = True
            logger.info(
                "Kết nối %s qua bridge %s (%s)",
                self.host,
                self.bridge_settings.host,
                self.bridge_settings.transport,
            )
        else:
            self.used_bridge = False
            logger.info("Kết nối trực tiếp tới %s", self.host)

        for user, pwd in credentials_to_try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            target_socket = None
            attempt_release: Optional[Callable[[], None]] = None
            try:
                if self.used_bridge:
                    if self.bridge_pool is not None:
                        target_socket, attempt_release = self.bridge_pool.open_socket(self.host, self.port, self.timeout)
                    elif self._bridge is not None:
                        target_socket = self._bridge.open_socket(self.host, self.port, self.timeout)
                client.connect(
                    hostname=self.host,
                    port=self.port,
                    username=user,
                    password=pwd,
                    timeout=self.timeout,
                    banner_timeout=self.timeout,
                    auth_timeout=self.timeout,
                    look_for_keys=False,
                    allow_agent=False,
                    sock=target_socket,
                )
                connected_client = client
                self._pool_release = attempt_release
                self.username = user
                self.password = pwd
                logger.info("Đã kết nối SSH thành công tới %s@%s:%s", self.username, self.host, self.port)
                break
            except paramiko.AuthenticationException as exc:
                last_auth_error = exc
                client.close()
                if target_socket is not None:
                    target_socket.close()
                if attempt_release is not None:
                    attempt_release()
                continue
            except SshConnectionError:
                client.close()
                if attempt_release is not None:
                    attempt_release()
                self.disconnect()
                raise
            except (paramiko.SSHException, socket.timeout, socket.error, OSError) as exc:
                client.close()
                if target_socket is not None:
                    target_socket.close()
                if attempt_release is not None:
                    attempt_release()
                self.disconnect()
                raise SshConnectionError(
                    f"Không kết nối được tới {self.host}:{self.port}: {exc}"
                ) from exc

        if connected_client is None:
            self.disconnect()
            if last_auth_error:
                raise SshConnectionError(
                    f"Sai tài khoản/mật khẩu SSH trên {self.host}:{self.port} "
                    f"(đã thử: {', '.join(u for u, _ in credentials_to_try)})"
                ) from last_auth_error
            raise SshConnectionError(f"Không thể kết nối SSH tới {self.host}:{self.port}")

        transport = connected_client.get_transport()
        if transport:
            transport.set_keepalive(config.SSH_KEEPALIVE_INTERVAL_SEC)

        self._ssh_client = connected_client
        self._detect_remote_os()

    def _detect_remote_os(self) -> None:
        """Nhận diện hệ điều hành của máy đích (Linux hay Windows)."""
        try:
            _, stdout, stderr = self._ssh_client.exec_command("uname -s", timeout=min(5, self.timeout))
            output = stdout.read().decode("utf-8", errors="replace").strip().lower()
            err = stderr.read().decode("utf-8", errors="replace").strip().lower()

            if any(os_name in output for os_name in ("linux", "darwin", "freebsd", "sunos")):
                self.remote_os = "linux"
            elif "not recognized" in err or "cannot find" in err or not output:
                _, win_out, _ = self._ssh_client.exec_command(
                    "[System.Environment]::OSVersion.Platform", timeout=min(5, self.timeout)
                )
                win_val = win_out.read().decode("utf-8", errors="replace").strip()
                self.remote_os = "windows" if ("Win" in win_val or not err) else "linux"
            else:
                self.remote_os = "linux"
        except Exception:
            self.remote_os = "linux"

    @property
    def is_connected(self) -> bool:
        if self._ssh_client is None:
            return False
        transport = self._ssh_client.get_transport()
        return bool(transport and transport.is_active())

    def disconnect(self) -> None:
        if self._ssh_client is not None:
            self._ssh_client.close()
            self._ssh_client = None
        if self._pool_release is not None:
            try:
                self._pool_release()
            finally:
                self._pool_release = None
        if self._bridge is not None:
            self._bridge.close()
            self._bridge = None

    def find_matching_entries(
        self,
        remote_base_path: Optional[str],
        serial_number: str,
        candidate_paths: Optional[List[str]] = None,
    ) -> Tuple[List[RemoteLogEntry], str]:
        """Tìm các thư mục/file log khớp với serial_number trên máy đích."""
        if not remote_base_path:
            remote_base_path = (
                config.DEFAULT_WIN_REMOTE_BASE_PATH
                if self.remote_os == "windows"
                else config.DEFAULT_REMOTE_BASE_PATH
            )
        if candidate_paths is None:
            candidate_paths = (
                config.WINDOWS_CANDIDATE_PATHS
                if self.remote_os == "windows"
                else config.LINUX_CANDIDATE_PATHS
            )

        norm_base_path = normalize_remote_path(remote_base_path)
        try:
            entries = self._execute_find_in_path(norm_base_path, serial_number)
            if entries:
                return entries, norm_base_path
        except Exception as exc:
            logger.debug("Tìm tại '%s' gặp lỗi (%s), chuyển sang quét candidate_paths...", norm_base_path, exc)

        for cand in candidate_paths or []:
            norm_cand = normalize_remote_path(cand)
            if norm_cand == norm_base_path:
                continue
            try:
                cand_entries = self._execute_find_in_path(norm_cand, serial_number)
                if cand_entries:
                    return cand_entries, norm_cand
            except Exception as exc:
                logger.debug("Quét thư mục ứng viên '%s' thất bại: %s", norm_cand, exc)

        return [], norm_base_path

    def _execute_find_in_path(self, remote_path: str, serial_number: str) -> List[RemoteLogEntry]:
        if self.remote_os == "windows":
            command = self._build_windows_find_command(remote_path, serial_number)
        else:
            command = self._build_linux_find_command(remote_path, serial_number)

        _, stdout, stderr = self._ssh_client.exec_command(command, timeout=self.timeout)
        exit_status = stdout.channel.recv_exit_status()
        output = stdout.read().decode("utf-8", errors="replace")
        error_output = stderr.read().decode("utf-8", errors="replace").strip()

        if exit_status != 0 and self.remote_os == "linux":
            raise RemoteCommandError(
                f"Lệnh liệt kê log tại '{remote_path}' trên {self.host} thất bại "
                f"(exit={exit_status}): {error_output or 'không rõ nguyên nhân'}"
            )

        return self._parse_find_output(output, remote_path)

    def find_recent_entries(
        self,
        remote_base_path: Optional[str],
        limit: int = DEFAULT_RECENT_SCAN_LIMIT,
        stages: Optional[Sequence[str]] = None,
        candidate_paths: Optional[List[str]] = None,
        fallback_unfiltered: bool = True,
    ) -> Tuple[List[RemoteLogEntry], str]:
        """Scan only the N newest entries on the remote station (sorted & truncated remotely to avoid Bridge overflow)."""
        if not remote_base_path:
            remote_base_path = (
                config.DEFAULT_WIN_REMOTE_BASE_PATH
                if self.remote_os == "windows"
                else config.DEFAULT_REMOTE_BASE_PATH
            )
        if candidate_paths is None:
            candidate_paths = (
                config.WINDOWS_CANDIDATE_PATHS
                if self.remote_os == "windows"
                else config.LINUX_CANDIDATE_PATHS
            )

        safe_limit = clamp_recent_limit(limit)
        norm_base_path = normalize_remote_path(remote_base_path)
        paths_to_try = [norm_base_path]
        for cand in candidate_paths or []:
            norm_cand = normalize_remote_path(cand)
            if norm_cand not in paths_to_try:
                paths_to_try.append(norm_cand)

        stage_passes: List[Optional[Sequence[str]]] = [stages]
        if stages and fallback_unfiltered:
            stage_passes.append(None)

        for eff_stages in stage_passes:
            for p_try in paths_to_try:
                try:
                    entries = self._execute_recent_in_path(p_try, safe_limit, eff_stages)
                    if entries:
                        return entries, p_try
                except Exception as exc:
                    logger.debug("Quét log mới nhất tại '%s' lỗi (%s), thử thư mục kế tiếp...", p_try, exc)

        return [], norm_base_path

    def _execute_recent_in_path(
        self,
        remote_path: str,
        limit: int,
        stages: Optional[Sequence[str]] = None,
    ) -> List[RemoteLogEntry]:
        if self.remote_os == "windows":
            command = self._build_windows_recent_command(remote_path, limit, stages=stages)
        else:
            command = self._build_linux_recent_command(remote_path, limit, stages=stages)

        _, stdout, stderr = self._ssh_client.exec_command(command, timeout=self.timeout)
        exit_status = stdout.channel.recv_exit_status()
        output = stdout.read().decode("utf-8", errors="replace")
        error_output = stderr.read().decode("utf-8", errors="replace").strip()

        if exit_status != 0 and self.remote_os == "linux":
            raise RemoteCommandError(
                f"Lệnh liệt kê log mới nhất tại '{remote_path}' trên {self.host} thất bại "
                f"(exit={exit_status}): {error_output or 'không rõ nguyên nhân'}"
            )

        return self._parse_find_output(output, remote_path)

    def fetch_selective_log_to_temp(
        self,
        entry: RemoteLogEntry,
        temp_root: Path,
        keep_raw_zip_dir: Optional[Path] = None,
        diagnose: bool = False,
    ) -> Tuple[Path, Optional[Path]]:
        """Tải log từ máy đích về thư mục tạm để phân tích ngay lập tức."""
        safe_mkdir(temp_root)

        if keep_raw_zip_dir is not None:
            safe_mkdir(keep_raw_zip_dir)
            saved_path = self.download_entry(entry, keep_raw_zip_dir, selective=False)
            return saved_path, saved_path

        step_keywords = get_selective_step_keywords(entry.name, diagnose=diagnose)

        if entry.entry_type == "dir" and self.enable_precompress:
            selective_zip = self._try_remote_precompress_dir(
                entry, temp_root, selective=True, step_keywords=step_keywords
            )
            if selective_zip is not None and selective_zip.is_file():
                extract_target = temp_root / entry.name
                try:
                    with zipfile.ZipFile(to_long_path(selective_zip), "r") as zf:
                        for member in zf.infolist():
                            rel_norm = os.path.normpath(member.filename)
                            if rel_norm.startswith("..") or os.path.isabs(rel_norm):
                                continue
                            dest_path = temp_root / rel_norm
                            if member.is_dir() or member.filename.endswith("/") or member.filename.endswith("\\"):
                                safe_mkdir(dest_path)
                            else:
                                safe_mkdir(dest_path.parent)
                                with zf.open(member, "r") as src_f, open(to_long_path(dest_path), "wb") as dst_f:
                                    while True:
                                        chunk = src_f.read(1024 * 256)
                                        if not chunk:
                                            break
                                        dst_f.write(chunk)
                    try:
                        os.remove(to_long_path(selective_zip))
                    except OSError:
                        pass
                    if extract_target.exists():
                        return extract_target, None
                    return temp_root, None
                except Exception as exc:
                    logger.debug("Giải nén selective zip thất bại (%s), dùng trực tiếp file zip", exc)
                    return selective_zip, None

        local_path = self.download_entry(entry, temp_root, selective=True, step_keywords=step_keywords)
        return local_path, None

    def download_entry(
        self,
        entry: RemoteLogEntry,
        local_parent_dir: Path,
        selective: bool = False,
        step_keywords: Optional[Sequence[str]] = None,
    ) -> Path:
        """Tải một thư mục hoặc file rời về local_parent_dir."""
        safe_mkdir(local_parent_dir)

        if entry.entry_type == "dir" and self.enable_precompress:
            precompressed_zip = self._try_remote_precompress_dir(
                entry, local_parent_dir, selective=selective, step_keywords=step_keywords
            )
            if precompressed_zip is not None:
                return precompressed_zip

        local_target = local_parent_dir / entry.name
        try:
            sftp = self._ssh_client.open_sftp()
            try:
                if entry.entry_type == "dir":
                    self._download_dir_recursive(
                        sftp,
                        entry.remote_path,
                        local_target,
                        selective=selective,
                        step_keywords=step_keywords,
                    )
                else:
                    progress = self._make_progress(entry.name)
                    try:
                        self._download_file_with_retry(
                            sftp,
                            entry.remote_path,
                            to_long_path(local_target),
                            callback=progress.update if progress else None,
                        )
                    finally:
                        if progress:
                            progress.finish()
            finally:
                sftp.close()
        except (paramiko.SSHException, socket.timeout, OSError) as exc:
            raise DownloadError(f"Tải '{entry.remote_path}' từ {self.host} thất bại: {exc}") from exc

        return local_target

    def _try_remote_precompress_dir(
        self,
        entry: RemoteLogEntry,
        local_parent_dir: Path,
        selective: bool = False,
        step_keywords: Optional[Sequence[str]] = None,
    ) -> Optional[Path]:
        """Nén thư mục trực tiếp trên máy đích trước khi tải qua SFTP."""
        local_zip_path = local_parent_dir / f"{entry.name}.zip"
        long_local_zip_path = to_long_path(local_zip_path)

        if self.remote_os == "linux":
            remote_temp_zip, compress_cmd, cleanup_cmd = build_linux_precompress_command(
                entry.name, entry.remote_path, selective=selective, step_keywords=step_keywords
            )
        else:
            remote_temp_zip, compress_cmd, cleanup_cmd = build_windows_precompress_command(
                entry.name, entry.remote_path, selective=selective, step_keywords=step_keywords
            )

        try:
            _, stdout, _ = self._ssh_client.exec_command(compress_cmd, timeout=min(60, self.timeout * 3))
            exit_status = stdout.channel.recv_exit_status()
            out_text = stdout.read().decode("utf-8", errors="replace").strip()
            if exit_status != 0:
                return None

            sftp = self._ssh_client.open_sftp()
            try:
                actual_remote_zip = remote_temp_zip
                if self.remote_os == "windows":
                    lines = [ln.strip() for ln in out_text.splitlines() if ln.strip()]
                    if lines:
                        actual_remote_zip = normalize_remote_path(lines[-1])
                        if not actual_remote_zip.startswith("/"):
                            actual_remote_zip = "/" + actual_remote_zip

                progress = self._make_progress(entry.name)
                try:
                    self._download_file_with_retry(
                        sftp,
                        actual_remote_zip,
                        long_local_zip_path,
                        callback=progress.update if progress else None,
                    )
                finally:
                    if progress:
                        progress.finish()
            finally:
                sftp.close()
                self._ssh_client.exec_command(cleanup_cmd)

            return local_zip_path
        except Exception:
            try:
                self._ssh_client.exec_command(cleanup_cmd)
            except Exception:
                pass
            return None

    def _download_file_with_retry(
        self,
        sftp: "paramiko.SFTPClient",
        remote_file: str,
        local_file: str,
        callback=None,
        max_retries: int = config.SFTP_MAX_RETRIES,
    ) -> None:
        for attempt in range(1, max_retries + 1):
            try:
                sftp.get(remote_file, local_file, callback=callback)
                return
            except (paramiko.SSHException, socket.timeout, socket.error, OSError) as exc:
                if attempt == max_retries:
                    raise DownloadError(f"Tải '{remote_file}' thất bại sau {max_retries} lần thử: {exc}") from exc
                time.sleep(1.0 * attempt)

    def _download_dir_recursive(
        self,
        sftp: "paramiko.SFTPClient",
        remote_dir: str,
        local_dir: Path,
        selective: bool = False,
        step_keywords: Optional[Sequence[str]] = None,
    ) -> None:
        safe_mkdir(local_dir)
        norm_remote_dir = normalize_remote_path(remote_dir)
        items = sftp.listdir_attr(norm_remote_dir)
        is_test_results_dir = posixpath.basename(norm_remote_dir.rstrip("/")).lower() == "test-results"
        active_step_filter = False
        if selective and step_keywords and is_test_results_dir:
            active_step_filter = any(
                stat.S_ISDIR(it.st_mode) and any(kw in it.filename.lower() for kw in step_keywords)
                for it in items
            )

        for item in items:
            fname = item.filename
            remote_item_path = f"{norm_remote_dir.rstrip('/')}/{fname}"
            local_item_path = local_dir / fname

            if stat.S_ISLNK(item.st_mode):
                continue
            if stat.S_ISDIR(item.st_mode):
                if selective and fname in SELECTIVE_SKIP_DIRS:
                    continue
                if active_step_filter and not any(kw in fname.lower() for kw in step_keywords):
                    continue
                self._download_dir_recursive(
                    sftp,
                    remote_item_path,
                    local_item_path,
                    selective=selective,
                    step_keywords=step_keywords,
                )
            elif stat.S_ISREG(item.st_mode):
                if selective and fname.endswith(SELECTIVE_SKIP_SUFFIXES):
                    continue
                self._download_file_with_retry(sftp, remote_item_path, to_long_path(local_item_path))

    @staticmethod
    def _build_linux_find_command(remote_base_path: str, serial_number: str) -> str:
        return build_linux_find_command(remote_base_path, serial_number)

    @staticmethod
    def _build_windows_find_command(remote_base_path: str, serial_number: str) -> str:
        return build_windows_find_command(remote_base_path, serial_number)

    @staticmethod
    def _build_linux_recent_command(
        remote_base_path: str,
        limit: int = DEFAULT_RECENT_SCAN_LIMIT,
        stages: Optional[Sequence[str]] = None,
    ) -> str:
        return build_linux_recent_command(remote_base_path, limit=limit, stages=stages)

    @staticmethod
    def _build_windows_recent_command(
        remote_base_path: str,
        limit: int = DEFAULT_RECENT_SCAN_LIMIT,
        stages: Optional[Sequence[str]] = None,
    ) -> str:
        return build_windows_recent_command(remote_base_path, limit=limit, stages=stages)

    @staticmethod
    def _infer_result_from_name(name: str) -> str:
        return infer_result_from_name(name)

    @staticmethod
    def _parse_find_output(output: str, remote_base_path: str) -> List[RemoteLogEntry]:
        return parse_find_output(output, remote_base_path)
