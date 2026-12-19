# -*- coding: utf-8 -*-
"""Tầng kết nối SSH/SFTP qua Bridge gián tiếp (172.21.168.241 -> 172.19.*.*) và Selective Fast Fetch.

Đặc điểm nổi bật:
- Tự động kết nối trực tiếp hoặc qua cầu nối (Bridge 172.21.168.241) bằng SSH direct-tcpip hoặc WinRM.
- Tự động thử chuỗi tài khoản (Linux root -> Linux seagate -> Windows V1801179).
- Tự động nhận diện hệ điều hành máy đích (Linux / Windows).
- Selective Fast Fetch: Khi phân tích trực tiếp, chỉ nén & tải các file log nhẹ cần thiết
  (debug.log, results.json, *.log, ctp_log_metadata.yaml, job.log, enc_logs/*), bỏ qua
  serial_logs, sysinfo, connection_configs, *.journal.sqlite, results.html giúp trích xuất
  chỉ mất 1-3 giây qua mạng xưởng.
- Tùy chọn --keep-raw-zip để giữ lại bản .zip gốc đầy đủ tại <App_Dir>/downloads/<IP>/.
"""
import logging
import os
import posixpath
import re
import shlex
import socket
import stat
import sys
import time
import uuid
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import paramiko

from . import config
from .bridge import BridgeConnector, BridgeSessionPool, BridgeSettings, should_use_bridge
from .exceptions import DownloadError, RemoteCommandError, SshConnectionError
from .log_finder import RemoteLogEntry, detect_log_stage, extract_start_epoch_from_name
from .path_utils import normalize_remote_path, safe_mkdir, to_long_path

logger = logging.getLogger("ja_mfg_extractor.remote_fetcher")

SELECTIVE_SKIP_DIRS = {"serial_logs", "sysinfo", "connection_configs"}
SELECTIVE_SKIP_SUFFIXES = (".journal.sqlite", "results.html", "results.tap", ".pcap")

SELECTIVE_STAGE_STEP_KEYWORDS = {
    "rbod_fin2": (
        "test_mfg_restore_default_setting",
        "rbod_test_mfg_default",
        "test_restore_defaults_factory_remove_certs",
        "restore_default",
        "test_rbod_rfwd",
        "test_restore_default_factory_firmware",
        "check_and_load_fw_test",
        "vpd_validation",
        "write_vpd",
    ),
    "jbod_cto": (
        "check_and_load_fw_test",
        "write_vpd",
        "vpd_validation",
        "restore_default",
    ),
}


def get_selective_step_keywords(entry_name: str, diagnose: bool = False) -> Optional[Tuple[str, ...]]:
    """Trả về danh sách từ khóa step cần giữ cho công đoạn; None = giữ tất cả step."""
    if diagnose:
        return None
    stage = detect_log_stage(entry_name)
    return SELECTIVE_STAGE_STEP_KEYWORDS.get(stage)


def should_keep_selective_relpath(rel_path: str, step_keywords: Optional[Sequence[str]] = None) -> bool:
    """Quyết định có giữ lại một file tương đối khi Selective Fast Fetch hay không."""
    norm = str(rel_path or "").replace("\\", "/").strip("/")
    if not norm:
        return False
    parts = [p for p in norm.split("/") if p]
    if any(p in SELECTIVE_SKIP_DIRS for p in parts[:-1]):
        return False
    if parts[-1].endswith(SELECTIVE_SKIP_SUFFIXES):
        return False
    if step_keywords:
        lower_parts = [p.lower() for p in parts]
        if "test-results" in lower_parts:
            tr_idx = lower_parts.index("test-results")
            # Direct files inside test-results/ are kept; step subdirs are filtered by keyword
            if tr_idx + 1 < len(lower_parts) - 1:
                step_dir = lower_parts[tr_idx + 1]
                if not any(kw in step_dir for kw in step_keywords):
                    return False
    return True


class TransferProgress:
    """Hiển thị thanh tiến độ tải file SFTP gọn nhẹ trên dòng lệnh."""

    def __init__(self, label: str):
        self.label = label[:42]
        self.start_time = time.time()
        self.last_print = 0.0

    def update(self, transferred: int, total: int) -> None:
        now = time.time()
        if transferred < total and (now - self.last_print) < 0.15:
            return
        self.last_print = now
        elapsed = max(0.001, now - self.start_time)
        speed_mb = (transferred / (1024 * 1024)) / elapsed
        total_mb = total / (1024 * 1024) if total > 0 else 0.0
        trans_mb = transferred / (1024 * 1024)
        pct = (transferred * 100.0 / total) if total > 0 else 100.0
        msg = f"\r  -> Đang tải {self.label}: {pct:5.1f}% ({trans_mb:.2f}/{total_mb:.2f} MB | {speed_mb:.2f} MB/s)"
        sys.stdout.write(msg)
        sys.stdout.flush()

    def finish(self) -> None:
        sys.stdout.write("\n")
        sys.stdout.flush()


def build_credentials_chain(
    custom_user: Optional[str] = None,
    custom_password: Optional[str] = None,
) -> Tuple[str, str, List[Tuple[str, str]]]:
    """Tạo danh sách tài khoản SSH ưu tiên:
    Nếu người dùng không chỉ định riêng, tự động thử:
    1. Linux SSH chính (root)
    2. Linux SSH dự phòng (seagate)
    3. Windows SSH (V1801179)
    """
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
        self.used_bridge: bool = False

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
                if "Win" in win_val or not err:
                    self.remote_os = "windows"
                else:
                    self.remote_os = "linux"
            else:
                self.remote_os = "linux"
        except Exception:
            self.remote_os = "linux"

    @property
    def is_connected(self) -> bool:
        """Kiểm tra phiên SSH hiện tại còn đang hoạt động hay không."""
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

    def fetch_selective_log_to_temp(
        self,
        entry: RemoteLogEntry,
        temp_root: Path,
        keep_raw_zip_dir: Optional[Path] = None,
        diagnose: bool = False,
    ) -> Tuple[Path, Optional[Path]]:
        """Tải log từ máy đích về thư mục tạm để phân tích ngay lập tức.

        - Nếu keep_raw_zip_dir được truyền vào (--keep-raw-zip):
          Tải bản .zip đầy đủ về keep_raw_zip_dir và trả về (saved_path, saved_path).
        - Nếu keep_raw_zip_dir là None (Mặc định - Selective Fast Fetch):
          Chỉ nén và tải các file log nhẹ cần cho trích xuất (debug.log, results.json, *.log,
          ctp_log_metadata.yaml, job.log, enc_logs/*), bỏ qua serial_logs/sysinfo/sqlite;
          khi không bật diagnose, tự lọc thêm step theo công đoạn (rbod_fin2 / jbod_cto).
        """
        safe_mkdir(temp_root)

        if keep_raw_zip_dir is not None:
            safe_mkdir(keep_raw_zip_dir)
            saved_path = self.download_entry(entry, keep_raw_zip_dir, selective=False)
            return saved_path, saved_path

        step_keywords = get_selective_step_keywords(entry.name, diagnose=diagnose)

        # Selective Fast Fetch vào temp_root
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

        # Fallback: tải qua SFTP (có lọc bỏ các thư mục nặng & step không cần khi selective=True)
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
                    progress = TransferProgress(entry.name) if self.show_progress else None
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
        """Nén thư mục trực tiếp trên máy đích trước khi tải qua SFTP.

        Khi selective=True, loại bỏ các thư mục/file nặng không cần cho phân tích
        (serial_logs, sysinfo, connection_configs, *.journal.sqlite, results.html, results.tap)
        và lọc thêm step theo step_keywords nếu có (an toàn: fallback giữ toàn bộ step nếu không khớp).
        """
        clean_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", entry.name)
        rand_tag = uuid.uuid4().hex[:8]
        norm_remote_path = normalize_remote_path(entry.remote_path)

        local_zip_path = local_parent_dir / f"{entry.name}.zip"
        long_local_zip_path = to_long_path(local_zip_path)

        if self.remote_os == "linux":
            parent_dir = posixpath.dirname(norm_remote_path) or "/"
            base_dir = posixpath.basename(norm_remote_path)
            remote_temp_zip = f"/tmp/ja_mfg_{clean_name}_{rand_tag}.zip"
            q_parent = shlex.quote(parent_dir)
            q_zip = shlex.quote(remote_temp_zip)
            q_base = shlex.quote(base_dir)
            if selective:
                kw_repr = repr(tuple(k.lower() for k in step_keywords)) if step_keywords else "()"
                py_selective = (
                    "import os,sys,zipfile; "
                    "zf=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED); "
                    "base=sys.argv[2]; "
                    "skip={'serial_logs','sysinfo','connection_configs'}; "
                    "suf=('.journal.sqlite','results.html','results.tap','.pcap'); "
                    f"kws={kw_repr}; "
                    "for r,dirs,files in os.walk(base):\n"
                    "  dirs[:]=[d for d in dirs if d not in skip]\n"
                    "  if kws and os.path.basename(r).lower()=='test-results':\n"
                    "    matched=[d for d in dirs if any(k in d.lower() for k in kws)]\n"
                    "    if matched: dirs[:]=matched\n"
                    "  for f in files:\n"
                    "    if not f.endswith(suf): zf.write(os.path.join(r,f))\n"
                    "zf.close()"
                )
                q_py = shlex.quote(py_selective)
                if step_keywords:
                    compress_cmd = (
                        f"(cd {q_parent} && ("
                        f"python3 -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                        f"python -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                        f"zip -rq {q_zip} {q_base} "
                        f"-x '*/serial_logs/*' '*/sysinfo/*' '*/connection_configs/*' "
                        f"'*/*.journal.sqlite' '*/results.html' '*/results.tap' '*.pcap'"
                        f"))"
                    )
                else:
                    compress_cmd = (
                        f"(cd {q_parent} && ("
                        f"zip -rq {q_zip} {q_base} "
                        f"-x '*/serial_logs/*' '*/sysinfo/*' '*/connection_configs/*' "
                        f"'*/*.journal.sqlite' '*/results.html' '*/results.tap' '*.pcap' 2>/dev/null || "
                        f"python3 -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                        f"python -c {q_py} {q_zip} {q_base}"
                        f"))"
                    )
            else:
                compress_cmd = (
                    f"(cd {q_parent} && ("
                    f"zip -rq {q_zip} {q_base} 2>/dev/null || "
                    f"python3 -m zipfile -c {q_zip} {q_base} 2>/dev/null || "
                    f"python -m zipfile -c {q_zip} {q_base}"
                    f"))"
                )
            cleanup_cmd = f"rm -f {q_zip}"
        else:
            import base64
            win_path = norm_remote_path.replace("/", "\\").replace("'", "''")
            remote_temp_zip = f"$env:TEMP\\ja_mfg_{clean_name}_{rand_tag}.zip"
            if selective:
                step_filter_ps = ""
                if step_keywords:
                    kw_pattern = "|".join(re.escape(k.lower()) for k in step_keywords)
                    step_filter_ps = (
                        f"$matchedTr = @{{}}; "
                        f"Get-ChildItem -LiteralPath ('\\\\?\\' + $base) -Recurse -Directory -Force -ErrorAction SilentlyContinue | "
                        f"Where-Object {{ $_.Name -ieq 'test-results' }} | ForEach-Object {{ "
                        f"  $hasAny = @(Get-ChildItem -LiteralPath $_.FullName -Directory -Force -ErrorAction SilentlyContinue | "
                        f"    Where-Object {{ $_.Name -imatch '{kw_pattern}' }}).Count -gt 0; "
                        f"  $cleanTr = ($_.FullName -replace '^\\\\\\\\\\?\\\\','').ToLowerInvariant(); "
                        f"  $matchedTr[$cleanTr] = $hasAny "
                        f"}}; "
                    )
                    step_where_ps = (
                        f"-and ($( "
                        f"  $cf = ($_.FullName -replace '^\\\\\\\\\\?\\\\','').ToLowerInvariant(); "
                        f"  $keepStep = $true; "
                        f"  foreach ($trk in $matchedTr.Keys) {{ "
                        f"    if ($matchedTr[$trk] -and $cf.StartsWith($trk + '\\')) {{ "
                        f"      $rest = $cf.Substring($trk.Length + 1); "
                        f"      $idxSlash = $rest.IndexOf('\\'); "
                        f"      if ($idxSlash -gt 0) {{ "
                        f"        $sd = $rest.Substring(0, $idxSlash); "
                        f"        if ($sd -notmatch '{kw_pattern}') {{ $keepStep = $false }} "
                        f"      }} "
                        f"    }} "
                        f"  }}; "
                        f"  $keepStep "
                        f")) "
                    )
                else:
                    step_where_ps = ""
                ps_script = (
                    f"$ErrorActionPreference='Stop'; "
                    f"Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem; "
                    f"$z = Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip'; "
                    f"if (Test-Path -LiteralPath $z) {{ Remove-Item -LiteralPath $z -Force }}; "
                    f"$base = [System.IO.Path]::GetFullPath('{win_path}'); "
                    f"$parent = [System.IO.Path]::GetDirectoryName($base); "
                    f"{step_filter_ps}"
                    f"$arch = [System.IO.Compression.ZipFile]::Open($z, 'Create'); "
                    f"try {{ "
                    f"Get-ChildItem -LiteralPath ('\\\\?\\' + $base) -Recurse -File -Force | Where-Object {{ "
                    f"$_.FullName -notmatch '\\\\(serial_logs|sysinfo|connection_configs)\\\\' -and "
                    f"$_.Name -notmatch '(\\.journal\\.sqlite|results\\.html|results\\.tap|\\.pcap)$' "
                    f"{step_where_ps}"
                    f"}} | ForEach-Object {{ "
                    f"$cleanFull = $_.FullName -replace '^\\\\\\\\\\?\\\\',''; "
                    f"$rel = $cleanFull.Substring($parent.Length).TrimStart('\\').Replace('\\','/'); "
                    f"[System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($arch, $_.FullName, $rel, 'Fastest') | Out-Null "
                    f"}} "
                    f"}} finally {{ $arch.Dispose() }}; "
                    f"Write-Output $z"
                )
            else:
                ps_script = (
                    f"$ErrorActionPreference='Stop'; "
                    f"$z = Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip'; "
                    f"Compress-Archive -LiteralPath '{win_path}' -DestinationPath $z -Force; "
                    f"Write-Output $z"
                )
            b64_compress = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
            cleanup_ps = f"Remove-Item -LiteralPath (Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip') -Force -ErrorAction SilentlyContinue"
            b64_cleanup = base64.b64encode(cleanup_ps.encode("utf-16le")).decode("ascii")
            compress_cmd = f"powershell -NoProfile -NonInteractive -EncodedCommand {b64_compress}"
            cleanup_cmd = f"powershell -NoProfile -NonInteractive -EncodedCommand {b64_cleanup}"

        try:
            _, stdout, stderr = self._ssh_client.exec_command(compress_cmd, timeout=min(60, self.timeout * 3))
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

                progress = TransferProgress(entry.name) if self.show_progress else None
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
        # Chạy find kết hợp 1 lệnh sh duy nhất để lấy:
        # 1. end_mtime: thời điểm kết thúc ghi log / đẩy MES (max mtime của thư mục, <name>.log, ctp_log_metadata.yaml, mesdetails.log)
        # 2. test_result: PASS / FAIL / RUN / - dựa trên ctp_log_metadata.yaml và 256 KB cuối của <name>.log
        sh_script = (
            'for p in "$@"; do '
            'name=${p##*/}; '
            'if [ -d "$p" ]; then '
            '  tp="d"; '
            '  end_m=$(stat -c "%Y" "$p" "$p/$name.log" "$p/ctp_log_metadata.yaml" "$p/mesdetails.log" 2>/dev/null | sort -nr | head -n 1); '
            '  res="-"; '
            '  meta="$p/ctp_log_metadata.yaml"; '
            '  logf="$p/$name.log"; '
            '  if [ -f "$meta" ]; then '
            '    if grep -Eq "FAIL_CODE:|TEST_STATUS:[[:space:]]*(ERROR|STOPPED|FAIL)" "$meta" 2>/dev/null; then res="FAIL"; '
            '    elif grep -Eq "TEST_STATUS:[[:space:]]*COMPLETED" "$meta" 2>/dev/null; then res="PASS"; '
            '    elif grep -Eq "TEST_STATUS:[[:space:]]*RUNNING" "$meta" 2>/dev/null; then res="RUN"; fi; '
            '  fi; '
            '  if [ "$res" = "-" ] || [ "$res" = "RUN" ]; then '
            '    if [ -f "$logf" ]; then '
            '      tail_txt=$(tail -c 262144 "$logf" 2>/dev/null); '
            '      if printf "%s" "$tail_txt" | grep -Eq "Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL"; then res="FAIL"; '
            '      elif printf "%s" "$tail_txt" | grep -Eq "Script .* passed|updated test PASS successfully|FIS .PUT. PASS"; then res="PASS"; fi; '
            '    fi; '
            '  fi; '
            'else '
            '  tp="f"; '
            '  end_m=$(stat -c "%Y" "$p" 2>/dev/null); '
            '  res="-"; '
            '  case "$name" in '
            '    *.zip|*.ZIP) '
            '      stem="${name%.*}"; '
            '      if command -v unzip >/dev/null 2>&1; then '
            '        meta_txt=$(unzip -p "$p" "*/ctp_log_metadata.yaml" "ctp_log_metadata.yaml" 2>/dev/null); '
            '        if [ -n "$meta_txt" ]; then '
            '          if printf "%s" "$meta_txt" | grep -Eq "FAIL_CODE:|TEST_STATUS:[[:space:]]*(ERROR|STOPPED|FAIL)"; then res="FAIL"; '
            '          elif printf "%s" "$meta_txt" | grep -Eq "TEST_STATUS:[[:space:]]*COMPLETED"; then res="PASS"; '
            '          elif printf "%s" "$meta_txt" | grep -Eq "TEST_STATUS:[[:space:]]*RUNNING"; then res="RUN"; fi; '
            '        fi; '
            '        if [ "$res" = "-" ] || [ "$res" = "RUN" ]; then '
            '          tail_txt=$(unzip -p "$p" "$stem/$stem.log" "$stem.log" 2>/dev/null | tail -c 262144); '
            '          if [ -n "$tail_txt" ]; then '
            '            if printf "%s" "$tail_txt" | grep -Eq "Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL"; then res="FAIL"; '
            '            elif printf "%s" "$tail_txt" | grep -Eq "Script .* passed|updated test PASS successfully|FIS .PUT. PASS"; then res="PASS"; fi; '
            '          fi; '
            '        fi; '
            '      else '
            '        py_bin=$(command -v python3 2>/dev/null || command -v python 2>/dev/null); '
            '        if [ -n "$py_bin" ]; then '
            '          res=$("$py_bin" -c "import re,sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); ns=z.namelist(); r=\'-\'; m=next((n for n in ns if n==\'ctp_log_metadata.yaml\' or n.endswith(\'/ctp_log_metadata.yaml\')),None); t=z.read(m).decode(\'utf-8\',\'ignore\') if m else \'\'; r=(\'FAIL\' if re.search(r\'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)\',t) else (\'PASS\' if re.search(r\'TEST_STATUS:\\s*COMPLETED\',t) else (\'RUN\' if re.search(r\'TEST_STATUS:\\s*RUNNING\',t) else \'-\'))); st=sys.argv[2]; l=next((n for n in ns if n in (st+\'/\'+st+\'.log\',st+\'.log\')),None); f=(z.open(l) if (r in (\'-\',\'RUN\') and l) else None); b=b\'\'; exec(\'while True:\\n c=f.read(65536)\\n if not c: break\\n b=(b+c)[-262144:]\') if f else None; f.close() if f else None; lt=b.decode(\'utf-8\',\'ignore\'); r=(\'FAIL\' if (r in (\'-\',\'RUN\') and re.search(r\'Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL\',lt)) else (\'PASS\' if (r in (\'-\',\'RUN\') and re.search(r\'Script .* passed|updated test PASS successfully|FIS .PUT. PASS\',lt)) else r)); print(r)" "$p" "$stem" 2>/dev/null || echo "-"); '
            '        fi; '
            '      fi; '
            '      ;; '
            '  esac; '
            'fi; '
            'printf "%s\\t%s\\t%s\\t%s\\t%s\\n" "$name" "${end_m:-0}" "$tp" "$res" "$p"; '
            'done'
        )
        args = [
            "find",
            remote_base_path,
            "-mindepth", "1",
            "-maxdepth", "1",
            "-iname", f"*{serial_number}*",
            "-exec", "sh", "-c", sh_script, "_", "{}", "+",
        ]
        return " ".join(shlex.quote(arg) for arg in args)

    @staticmethod
    def _build_windows_find_command(remote_base_path: str, serial_number: str) -> str:
        import base64
        win_base = remote_base_path.replace("/", "\\").replace("'", "''")
        safe_sn = serial_number.replace("'", "''")
        ps_cmd = (
            f"Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue; "
            f"Get-ChildItem -LiteralPath '{win_base}' -Depth 1 -Force -ErrorAction SilentlyContinue | "
            f"Where-Object {{ $_.Name -like '*{safe_sn}*' }} | "
            f"ForEach-Object {{ "
            f"$endT = $_.LastWriteTime; $res = '-'; "
            f"if ($_.PSIsContainer) {{ "
            f"  $meta = Join-Path $_.FullName 'ctp_log_metadata.yaml'; "
            f"  $logf = Join-Path $_.FullName ($_.Name + '.log'); "
            f"  $mesf = Join-Path $_.FullName 'mesdetails.log'; "
            f"  foreach ($f in @($meta, $logf, $mesf)) {{ "
            f"    if (Test-Path -LiteralPath $f) {{ "
            f"      $ft = (Get-Item -LiteralPath $f).LastWriteTime; "
            f"      if ($ft -gt $endT) {{ $endT = $ft }} "
            f"    }} "
            f"  }}; "
            f"  if (Test-Path -LiteralPath $meta) {{ "
            f"    $mc = Get-Content -LiteralPath $meta -Raw -ErrorAction SilentlyContinue; "
            f"    if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
            f"    elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
            f"    elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
            f"  }}; "
            f"  if (($res -eq '-' -or $res -eq 'RUN') -and (Test-Path -LiteralPath $logf)) {{ "
            f"    $lt = (Get-Content -LiteralPath $logf -Tail 80 -ErrorAction SilentlyContinue) -join \"`n\"; "
            f"    if ($lt -match 'Failure routine duration:|Script .* failed|FAIL_CODE') {{ $res = 'FAIL' }} "
            f"    elseif ($lt -match 'Script .* passed|updated test PASS successfully|FIS ''PUT'' PASS') {{ $res = 'PASS' }} "
            f"  }} "
            f"}} elseif ($_.Extension -ieq '.zip') {{ "
            f"  $zf = $null; "
            f"  try {{ "
            f"    $zf = [System.IO.Compression.ZipFile]::OpenRead($_.FullName); "
            f"    $me = $zf.Entries | Where-Object {{ $_.FullName -match '(^|[\\\\/])ctp_log_metadata\\.yaml$' }} | Select-Object -First 1; "
            f"    if ($me) {{ "
            f"      $sr = New-Object System.IO.StreamReader($me.Open()); "
            f"      try {{ $mc = $sr.ReadToEnd() }} finally {{ $sr.Dispose() }}; "
            f"      if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
            f"      elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
            f"      elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
            f"    }}; "
            f"    if ($res -eq '-' -or $res -eq 'RUN') {{ "
            f"      $stem = [System.IO.Path]::GetFileNameWithoutExtension($_.Name); "
            f"      $escStem = [regex]::Escape($stem); "
            f"      $le = $zf.Entries | Where-Object {{ $_.FullName -match ('(^|[\\\\/])' + $escStem + '\\.log$') }} | Select-Object -First 1; "
            f"      if ($le) {{ "
            f"        $sr2 = New-Object System.IO.StreamReader($le.Open()); "
            f"        try {{ "
            f"          $buf = New-Object char[] 65536; $prev = ''; $curr = ''; "
            f"          while (($n = $sr2.Read($buf, 0, $buf.Length)) -gt 0) {{ "
            f"            $prev = $curr; $curr = -join $buf[0..($n - 1)]; "
            f"          }}; "
            f"          $lt = $prev + $curr; "
            f"        }} finally {{ $sr2.Dispose() }}; "
            f"        if ($lt -match 'Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL') {{ $res = 'FAIL' }} "
            f"        elseif ($lt -match 'Script .* passed|updated test PASS successfully|FIS .PUT. PASS') {{ $res = 'PASS' }} "
            f"      }} "
            f"    }} "
            f"  }} catch {{ }} finally {{ if ($zf) {{ $zf.Dispose() }} }} "
            f"}}; "
            f"$t = ([DateTimeOffset]$endT).ToUnixTimeSeconds(); "
            f"$k = if ($_.PSIsContainer) {{ 'd' }} else {{ 'f' }}; "
            f"$p = $_.FullName.Replace('\\','/'); "
            f"Write-Output \"$($_.Name)`t$t`t$k`t$res`t$p\" "
            f"}}"
        )
        b64 = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
        return f"powershell -NoProfile -NonInteractive -EncodedCommand {b64}"

    @staticmethod
    def _infer_result_from_name(name: str) -> str:
        """Dự đoán PASS/FAIL từ tên file/thư mục nếu không có metadata bên trong."""
        upper = name.upper()
        if re.search(r"(?:^|[_\-\.])PASS(?:$|[_\-\.])", upper):
            return "PASS"
        if re.search(r"(?:^|[_\-\.])FAIL(?:$|[_\-\.])", upper):
            return "FAIL"
        return "-"

    @staticmethod
    def _parse_find_output(output: str, remote_base_path: str) -> List[RemoteLogEntry]:
        entries: List[RemoteLogEntry] = []
        clean_base = remote_base_path.rstrip("/")
        for line in output.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            name, mtime_str, type_char = parts[0], parts[1], parts[2]
            test_result = "-"
            full_remote = f"{clean_base}/{name}"

            if len(parts) == 4:
                p3 = parts[3].strip()
                if p3.upper() in ("PASS", "FAIL", "RUN", "-"):
                    test_result = p3.upper()
                elif p3:
                    full_remote = p3
            elif len(parts) >= 5:
                p3 = parts[3].strip().upper()
                if p3 in ("PASS", "FAIL", "RUN", "-"):
                    test_result = p3
                if parts[4].strip():
                    full_remote = parts[4].strip()

            if test_result == "-":
                test_result = SshLogService._infer_result_from_name(name)

            entry_type = "dir" if type_char == "d" else "file"
            try:
                mtime_epoch = float(mtime_str)
            except ValueError:
                continue
            entries.append(
                RemoteLogEntry(
                    name=name,
                    remote_path=normalize_remote_path(full_remote),
                    mtime_epoch=mtime_epoch,
                    entry_type=entry_type,
                    test_result=test_result,
                    start_time_epoch=extract_start_epoch_from_name(name),
                )
            )
        return entries
