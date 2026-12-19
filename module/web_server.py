# -*- coding: utf-8 -*-
"""Zero-dependency stdlib HTTP + SSE server serving REST APIs and static web/dist bundle."""

import json
import mimetypes
import queue
import socket
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import config as m_config
from .log_io import get_script_dir
from .mes_client import MesSessionManager
from .web_auth import (
    ADMIN_COOKIE_NAME,
    SESSION_TTL_SEC,
    AdminSessionManager,
    TooManyAttemptsError,
    UnauthorizedError,
    detect_lan_ipv4_addresses,
    extract_session_token,
    is_loopback_ip,
)
from .web_handlers_mes import (
    handle_mes_browser_sync,
    handle_mes_captcha,
    handle_mes_login,
    handle_mes_logout,
    handle_mes_resolve,
    handle_mes_status,
)
from .web_handlers_reports import (
    handle_download_report_folder,
    handle_download_reports_batch,
    handle_list_reports,
    handle_open_explorer,
    handle_read_report,
    handle_verify_sample,
)
from .web_handlers_system import (
    handle_catalog,
    handle_clipboard_read,
    handle_get_config,
    handle_health,
    handle_history,
    handle_pick_path,
    handle_stations,
    handle_update_config,
)
from .web_handlers_work import (
    handle_batch_run,
    handle_batch_scan,
    handle_cycle_time_run,
    handle_fleet_extract,
    handle_fleet_scan,
    handle_local_extract,
    handle_remote_batch_search,
    handle_remote_extract,
    handle_remote_search,
)
from .web_jobs import JobManager, is_terminal_event

_MAX_BODY_BYTES = 2 * 1024 * 1024

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


class JAWebHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address,
        RequestHandlerClass,
        *,
        static_dir: Path,
        lan_mode: bool = False,
        public_lan: bool = False,
        strict_lan_mode: Optional[bool] = None,
        app_version: str = "1.8.8",
        mes_session_path: Optional[Path] = None,
    ):
        super().__init__(server_address, RequestHandlerClass)
        self.job_manager = JobManager()
        self.auth = AdminSessionManager()
        self.mes = MesSessionManager(session_path=mes_session_path)
        self.static_dir = static_dir.resolve()
        self.lan_mode = bool(lan_mode)
        self.strict_lan_mode = bool(lan_mode) if strict_lan_mode is None else bool(strict_lan_mode)
        self.public_lan = bool(public_lan or lan_mode)
        self.bound_port = int(self.server_address[1])
        self.app_version = app_version


class _JAWebRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Suppress noisy per-request logs on stdout
        return

    @property
    def srv(self) -> JAWebHTTPServer:
        return self.server  # type: ignore[return-value]

    def _add_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Cache-Control", "no-store")

    def _client_ip(self) -> str:
        return str(self.client_address[0]) if self.client_address else ""

    def _is_local_client(self) -> bool:
        return is_loopback_ip(self._client_ip())

    def _effective_lan_mode(self) -> bool:
        return self.srv.strict_lan_mode or (not self._is_local_client())

    def _current_admin(self) -> Optional[Dict[str, Any]]:
        token = extract_session_token(self.headers)
        return self.srv.auth.validate_token(token)

    def _require_admin(self) -> Dict[str, Any]:
        sess = self._current_admin()
        if sess is None:
            raise UnauthorizedError("Cần đăng nhập Admin để xem hoặc sửa cấu hình.")
        return sess

    def _can_manage_mes(self) -> bool:
        return (not self._effective_lan_mode()) or (self._current_admin() is not None)

    def _require_mes_manager(self) -> None:
        if not self._can_manage_mes():
            raise UnauthorizedError("Chỉ máy chủ (Localhost) hoặc Admin mới được đăng nhập/đổi tài khoản MES.")

    def _send_json(
        self,
        status: int,
        payload: Dict[str, Any],
        *,
        extra_headers: Optional[List[Tuple[str, str]]] = None,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self._add_security_headers()
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        *,
        filename: str = "",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._add_security_headers()
        if filename:
            safe_name = filename.replace('"', "").replace("\r", "").replace("\n", "")
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            self.send_header("X-Download-Filename", safe_name)
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> Dict[str, Any]:
        length_raw = self.headers.get("Content-Length", "0").strip()
        try:
            length = int(length_raw) if length_raw else 0
        except ValueError as exc:
            raise ValueError("Header Content-Length không hợp lệ.") from exc
        if length < 0 or length > _MAX_BODY_BYTES:
            raise ValueError("Kích thước yêu cầu vượt giới hạn cho phép.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError("Body JSON không hợp lệ.") from exc
        if not isinstance(data, dict):
            raise ValueError("Body JSON phải là object.")
        return data

    def _dispatch_error(self, exc: Exception) -> None:
        if isinstance(exc, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        elif isinstance(exc, UnauthorizedError):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": str(exc)})
        elif isinstance(exc, TooManyAttemptsError):
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": str(exc)})
        elif isinstance(exc, PermissionError):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
        elif isinstance(exc, FileNotFoundError):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        else:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc) or type(exc).__name__})

    def _stream_job_events(self, job_id: str) -> None:
        snapshot, sub_q, is_done = self.srv.job_manager.subscribe(job_id)
        if snapshot is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy job '{job_id}'."})
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        def _send_ev(ev: Dict[str, Any]) -> bool:
            chunk = f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n".encode("utf-8")
            try:
                self.wfile.write(chunk)
                self.wfile.flush()
                return True
            except OSError:
                return False

        try:
            for ev in snapshot:
                if not _send_ev(ev):
                    return
                if is_terminal_event(ev):
                    return
            if is_done or sub_q is None:
                return
            while True:
                try:
                    ev = sub_q.get(timeout=15.0)
                except queue.Empty:
                    try:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                    except OSError:
                        return
                    continue
                if not _send_ev(ev):
                    return
                if is_terminal_event(ev):
                    return
        finally:
            self.srv.job_manager.unsubscribe(job_id, sub_q)

    def _serve_static(self, rel_path: str) -> None:
        static_root = self.srv.static_dir
        if not static_root.is_dir():
            raw = (
                "<!doctype html><meta charset='utf-8'><title>JA_MFG_Log_Extractor</title>"
                "<h2>Backend API đang chạy</h2>"
                "<p>Chưa tìm thấy bộ file tĩnh <code>web/dist/</code>. Hãy chạy <code>cd web && npm run build</code>.</p>"
            ).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        clean_rel = rel_path.lstrip("/")
        if ".." in Path(clean_rel).parts:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Đường dẫn không hợp lệ."})
            return

        target = (static_root / clean_rel).resolve() if clean_rel else (static_root / "index.html").resolve()
        try:
            target.relative_to(static_root)
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Đường dẫn ngoài thư mục tĩnh."})
            return

        if not target.is_file():
            # SPA fallback for client-side routes without file extension
            if not clean_rel or "." not in Path(clean_rel).name:
                target = (static_root / "index.html").resolve()
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy '{clean_rel}'."})
                return

        content_type, _ = mimetypes.guess_type(str(target))
        if not content_type:
            content_type = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if target.name == "index.html":
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        eff_lan = self._effective_lan_mode()
        try:
            if path == "/api/health":
                sess = self._current_admin()
                lan_urls = (
                    [f"http://{ip}:{self.srv.bound_port}/" for ip in detect_lan_ipv4_addresses()]
                    if self.srv.public_lan
                    else []
                )
                self._send_json(
                    200,
                    handle_health(
                        eff_lan,
                        self.srv.app_version,
                        public_lan=self.srv.public_lan,
                        lan_urls=lan_urls,
                        client_is_local=self._is_local_client(),
                        admin_user=(sess["username"] if sess else ""),
                    ),
                )
            elif path == "/api/auth/me":
                sess = self._current_admin()
                self._send_json(
                    200,
                    {
                        "authenticated": sess is not None,
                        "role": "admin" if sess is not None else "viewer",
                        "username": sess["username"] if sess is not None else "",
                    },
                )
            elif path == "/api/mes/status":
                self._send_json(
                    200,
                    handle_mes_status(self.srv.mes, qs, can_manage=self._can_manage_mes()),
                )
            elif path == "/api/mes/captcha":
                self._require_mes_manager()
                self._send_json(200, handle_mes_captcha(self.srv.mes))
            elif path == "/api/system/stations":
                self._send_json(200, handle_stations())
            elif path == "/api/system/catalog":
                self._send_json(200, handle_catalog())
            elif path == "/api/system/config":
                self._require_admin()
                self._send_json(200, handle_get_config())
            elif path == "/api/system/history":
                self._send_json(200, handle_history())
            elif path == "/api/system/clipboard":
                self._send_json(200, handle_clipboard_read(eff_lan))
            elif path == "/api/reports":
                self._send_json(200, handle_list_reports(qs, lan_mode=eff_lan))
            elif path == "/api/reports/read":
                self._send_json(200, handle_read_report(qs, lan_mode=eff_lan))
            elif path == "/api/reports/download":
                data, fname = handle_download_report_folder(qs, lan_mode=eff_lan)
                self._send_bytes(200, data, "application/zip", filename=fname)
            elif path == "/api/jobs":
                limit = int((qs.get("limit") or ["30"])[0])
                self._send_json(200, {"jobs": self.srv.job_manager.list_jobs(limit=limit)})
            elif path.startswith("/api/jobs/") and path.endswith("/events"):
                job_id = path[len("/api/jobs/"):-len("/events")].strip("/")
                self._stream_job_events(job_id)
            elif path.startswith("/api/jobs/"):
                job_id = path[len("/api/jobs/"):].strip("/")
                job = self.srv.job_manager.get_job(job_id)
                if job is None:
                    self._send_json(404, {"error": f"Không tìm thấy job '{job_id}'."})
                else:
                    self._send_json(200, job)
            elif path.startswith("/api/"):
                self._send_json(404, {"error": f"API endpoint không tồn tại: {path}"})
            else:
                self._serve_static(path)
        except Exception as exc:
            self._dispatch_error(exc)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        eff_lan = self._effective_lan_mode()
        try:
            body = self._read_json_body()
            if path == "/api/auth/login":
                username = str(body.get("username", "") or "").strip()
                password = str(body.get("password", "") or "")
                admin_cfg = m_config.LOCAL_SETTINGS.get("web_admin", {})
                exp_user = str(admin_cfg.get("username", "FT") or "FT")
                exp_pass = str(admin_cfg.get("password", "123") or "123")
                tok = self.srv.auth.authenticate(username, password, self._client_ip(), exp_user, exp_pass)
                if not tok:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sai tài khoản hoặc mật khẩu Admin."})
                    return
                cookie_val = f"{ADMIN_COOKIE_NAME}={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL_SEC}"
                self._send_json(
                    200,
                    {"ok": True, "authenticated": True, "role": "admin", "username": exp_user},
                    extra_headers=[("Set-Cookie", cookie_val)],
                )
            elif path == "/api/auth/logout":
                self.srv.auth.revoke_token(extract_session_token(self.headers))
                cookie_val = f"{ADMIN_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
                self._send_json(
                    200,
                    {"ok": True, "authenticated": False, "role": "viewer", "username": ""},
                    extra_headers=[("Set-Cookie", cookie_val)],
                )
            elif path == "/api/mes/login":
                self._require_mes_manager()
                res = handle_mes_login(self.srv.mes, body)
                self._send_json(200 if res.get("ok") else HTTPStatus.UNAUTHORIZED, res)
            elif path == "/api/mes/logout":
                self._require_mes_manager()
                self._send_json(200, handle_mes_logout(self.srv.mes, body))
            elif path == "/api/mes/browser-sync":
                self._require_mes_manager()
                self._send_json(200, handle_mes_browser_sync(self.srv.mes, body))
            elif path == "/api/mes/resolve":
                self._send_json(200, handle_mes_resolve(self.srv.mes, body))
            elif path == "/api/system/pick-path":
                self._send_json(200, handle_pick_path(body, eff_lan))
            elif path == "/api/reports/open-explorer":
                self._send_json(200, handle_open_explorer(body, eff_lan))
            elif path == "/api/reports/download-batch":
                data, fname = handle_download_reports_batch(body, lan_mode=eff_lan)
                self._send_bytes(200, data, "application/zip", filename=fname)
            elif path == "/api/reports/verify-sample":
                self._send_json(200, handle_verify_sample(body, lan_mode=eff_lan))
            elif path == "/api/local/extract":
                self._send_json(202, handle_local_extract(body, self.srv.job_manager))
            elif path == "/api/batch/scan":
                self._send_json(200, handle_batch_scan(body))
            elif path == "/api/batch/run":
                self._send_json(202, handle_batch_run(body, self.srv.job_manager))
            elif path == "/api/cycle-time/run":
                self._send_json(202, handle_cycle_time_run(body, self.srv.job_manager))
            elif path == "/api/remote/search":
                self._send_json(200, handle_remote_search(body))
            elif path == "/api/remote/batch-search":
                self._send_json(202, handle_remote_batch_search(body, self.srv.job_manager, mes_manager=self.srv.mes))
            elif path == "/api/remote/extract":
                self._send_json(202, handle_remote_extract(body, self.srv.job_manager))
            elif path == "/api/fleet/scan":
                self._send_json(202, handle_fleet_scan(body, self.srv.job_manager))
            elif path == "/api/fleet/extract":
                self._send_json(202, handle_fleet_extract(body, self.srv.job_manager))
            elif path.startswith("/api/jobs/") and path.endswith("/cancel"):
                job_id = path[len("/api/jobs/"):-len("/cancel")].strip("/")
                ok = self.srv.job_manager.cancel_job(job_id)
                self._send_json(200, {"ok": ok, "job_id": job_id})
            else:
                self._send_json(404, {"error": f"API endpoint không tồn tại: {path}"})
        except Exception as exc:
            self._dispatch_error(exc)

    def do_PUT(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
            if path == "/api/system/config":
                self._require_admin()
                self._send_json(200, handle_update_config(body))
            else:
                self._send_json(404, {"error": f"API endpoint không tồn tại: {path}"})
        except Exception as exc:
            self._dispatch_error(exc)


def find_available_port(host: str, preferred_port: int = 8765, max_tries: int = 35) -> int:
    for offset in range(max_tries):
        cand = preferred_port + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, cand))
                return cand
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def create_web_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    static_dir: Optional[Path] = None,
    lan_mode: bool = False,
    public_lan: bool = False,
    app_version: str = "1.8.8",
    mes_session_path: Optional[Path] = None,
) -> JAWebHTTPServer:
    resolved_static = static_dir or (Path(get_script_dir()) / "web" / "dist")
    return JAWebHTTPServer(
        (host, int(port)),
        _JAWebRequestHandler,
        static_dir=resolved_static,
        lan_mode=lan_mode,
        public_lan=(public_lan or lan_mode),
        strict_lan_mode=lan_mode,
        app_version=app_version,
        mes_session_path=mes_session_path,
    )


def run_web_server(
    *,
    host: Optional[str] = None,
    port: int = 8765,
    open_browser: bool = True,
    lan_mode: bool = False,
    public_lan: Optional[bool] = None,
    app_version: str = "1.8.8",
) -> None:
    admin_cfg = m_config.LOCAL_SETTINGS.get("web_admin", {})
    if lan_mode:
        eff_public_lan = True
    elif public_lan is not None:
        eff_public_lan = bool(public_lan)
    else:
        eff_public_lan = bool(admin_cfg.get("public_lan", True))

    bind_host = host or ("0.0.0.0" if eff_public_lan else "127.0.0.1")
    chosen_port = find_available_port(bind_host, preferred_port=int(port or admin_cfg.get("port", 8765) or 8765))
    srv = create_web_server(
        bind_host,
        chosen_port,
        lan_mode=lan_mode,
        public_lan=eff_public_lan,
        app_version=app_version,
    )
    local_url = f"http://127.0.0.1:{chosen_port}/"
    lan_ips = detect_lan_ipv4_addresses() if eff_public_lan else []

    mode_label = "LAN STRICT" if lan_mode else ("PUBLIC LAN" if eff_public_lan else "LOCAL ONLY")
    print(f"\n  JA_MFG_Log_Extractor v{app_version} — Web Server ({mode_label})")
    print(f"  Local URL   : {local_url} (bind: {bind_host}:{chosen_port})")
    if lan_ips:
        for ip in lan_ips:
            print(f"  LAN Share   : http://{ip}:{chosen_port}/")
        print(f"  Firewall    : Cho phép inbound TCP {chosen_port} nếu máy khác chưa truy cập được.")
    print(f"  Admin Auth  : Config được bảo vệ bằng tài khoản Admin ('{admin_cfg.get('username', 'FT')}').")
    print("  Press Ctrl+C to stop.\n")

    if open_browser:
        threading.Timer(0.35, lambda: webbrowser.open(local_url)).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopping web server...")
    finally:
        srv.server_close()
