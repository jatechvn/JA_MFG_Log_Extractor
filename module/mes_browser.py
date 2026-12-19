# -*- coding: utf-8 -*-
"""Zero-dependency Chrome/Edge CDP browser helper to capture CloudMES session tokens.

Used by Headless CLI (--mes-auto / --mes-login-browser) and Web UI browser-sync endpoint.
"""

import base64
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

MES_BROWSER_URL = "https://vncmes.ces.myfiinet.com/#/zh-CN/ims/mes/report/test-record"
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_BROWSER_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


def _find_browser_executable() -> Optional[str]:
    for path in _BROWSER_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def _local_app_data() -> Path:
    root = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or "."
    return Path(root)


def _own_profile_dir(is_edge: bool) -> Path:
    return _local_app_data() / "JA_MFG_Log_Extractor" / "mes_browser_profile" / ("edge" if is_edge else "chrome")


def _candidate_cdp_profiles() -> List[Path]:
    base = _local_app_data()
    return [
        base / "JA_MFG_Log_Extractor" / "mes_browser_profile" / "chrome",
        base / "JA_MFG_Log_Extractor" / "mes_browser_profile" / "edge",
        base / "JA_MES_Tool" / "browser_profiles" / "chrome",
        base / "JA_MES_Tool" / "browser_profiles" / "edge",
    ]


def _probe_cdp_port(port: int, timeout: float = 1.5) -> Optional[List[Dict[str, Any]]]:
    url = f"http://127.0.0.1:{int(port)}/json"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(data, list):
                return [t for t in data if isinstance(t, dict)]
    except Exception:
        return None
    return None


def _read_devtools_port(profile_dir: Path) -> Optional[int]:
    port_file = profile_dir / "DevToolsActivePort"
    if not port_file.is_file():
        return None
    try:
        lines = port_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        if not lines:
            return None
        port = int(lines[0].strip())
        if 1 <= port <= 65535:
            return port
    except Exception:
        return None
    return None


def _pick_mes_target(targets: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for t in targets:
        if t.get("type") != "page":
            continue
        url = str(t.get("url") or "").lower()
        if "vncmes.ces.myfiinet.com" in url or "cloudmes" in url or "test-record" in url:
            if t.get("webSocketDebuggerUrl"):
                return t
    return None


def _find_ready_mes_endpoint() -> Optional[Tuple[int, Dict[str, Any]]]:
    # 1. Check known app browser profiles
    for prof in _candidate_cdp_profiles():
        port = _read_devtools_port(prof)
        if not port:
            continue
        targets = _probe_cdp_port(port)
        if not targets:
            continue
        mes_t = _pick_mes_target(targets)
        if mes_t:
            return port, mes_t
    # 2. Check common CDP debug port 9222 if user already has MES open
    targets_9222 = _probe_cdp_port(9222)
    if targets_9222:
        mes_t = _pick_mes_target(targets_9222)
        if mes_t:
            return 9222, mes_t
    return None


def _launch_browser_with_cdp() -> Optional[int]:
    exec_path = _find_browser_executable()
    if not exec_path:
        return None
    is_edge = "msedge" in exec_path.lower()
    profile_dir = _own_profile_dir(is_edge)
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        exec_path,
        "--remote-debugging-port=0",
        f"--user-data-dir={profile_dir}",
        "--profile-directory=Default",
        "--new-window",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-default-apps",
        "--disable-popup-blocking",
    ]
    if is_edge:
        args.extend([
            "--disable-features=msEdgeStartupBoost,msUnderside,msEdgeSidebar,msHubs,WebAuthentication",
            "--no-service-autorun",
        ])
    args.append(MES_BROWSER_URL)
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)

    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        port = _read_devtools_port(profile_dir)
        if port and _probe_cdp_port(port, timeout=1.0):
            return port
        time.sleep(0.3)
    return None


# ---------------------------------------------------------------------------
# Minimal RFC-6455 WebSocket client (stdlib only)
# ---------------------------------------------------------------------------

def _encode_ws_frame(payload: bytes, opcode: int = 0x1, mask: bool = True) -> bytes:
    header = bytearray([0x80 | (opcode & 0x0F)])
    length = len(payload)
    mask_bit = 0x80 if mask else 0x00
    if length < 126:
        header.append(mask_bit | length)
    elif length <= 0xFFFF:
        header.append(mask_bit | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(mask_bit | 127)
        header.extend(struct.pack("!Q", length))
    if mask:
        mask_key = os.urandom(4)
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        return bytes(header) + masked
    return bytes(header) + payload


def _parse_ws_frame(buf: bytes) -> Optional[Tuple[int, bytes, int]]:
    """Parse one complete WebSocket frame from buf. Returns (opcode, payload, consumed_bytes) or None."""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    opcode = b0 & 0x0F
    is_masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    offset = 2
    if length == 126:
        if len(buf) < 4:
            return None
        length = struct.unpack("!H", buf[2:4])[0]
        offset = 4
    elif length == 127:
        if len(buf) < 10:
            return None
        length = struct.unpack("!Q", buf[2:10])[0]
        offset = 10
    mask_key = b""
    if is_masked:
        if len(buf) < offset + 4:
            return None
        mask_key = buf[offset:offset + 4]
        offset += 4
    if len(buf) < offset + length:
        return None
    payload = buf[offset:offset + length]
    if is_masked:
        payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
    return opcode, payload, offset + length


class _SimpleCdpWebSocket:
    def __init__(self, ws_url: str, timeout: float = 5.0):
        parsed = urllib.parse.urlparse(ws_url)
        if parsed.scheme != "ws":
            raise ValueError(f"Unsupported CDP WebSocket scheme: {parsed.scheme}")
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._buf = bytearray()

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        self._sock.sendall(req)

        # Read HTTP upgrade response headers
        header_bytes = b""
        while b"\r\n\r\n" not in header_bytes:
            chunk = self._sock.recv(4096)
            if not chunk:
                self.close()
                raise ConnectionError("CDP WebSocket handshake closed early.")
            header_bytes += chunk
            if len(header_bytes) > 65536:
                self.close()
                raise ConnectionError("CDP WebSocket handshake header too large.")
        head, leftover = header_bytes.split(b"\r\n\r\n", 1)
        if b"101" not in head.splitlines()[0]:
            self.close()
            raise ConnectionError(f"CDP WebSocket handshake failed: {head.splitlines()[0]!r}")
        expected_accept = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest())
        if expected_accept.lower() not in head.lower():
            self.close()
            raise ConnectionError("Invalid Sec-WebSocket-Accept from CDP.")
        if leftover:
            self._buf.extend(leftover)

    def send_json(self, obj: Dict[str, Any]) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self._sock.sendall(_encode_ws_frame(raw, opcode=0x1, mask=True))

    def recv_json(self, timeout: float = 1.0) -> Optional[Dict[str, Any]]:
        self._sock.settimeout(timeout)
        deadline = time.monotonic() + timeout
        while True:
            parsed = _parse_ws_frame(bytes(self._buf))
            if parsed is not None:
                opcode, payload, consumed = parsed
                del self._buf[:consumed]
                if opcode == 0x8:  # close
                    return None
                if opcode == 0x9:  # ping -> pong
                    try:
                        self._sock.sendall(_encode_ws_frame(payload, opcode=0xA, mask=True))
                    except OSError:
                        return None
                    continue
                if opcode == 0x1:  # text
                    try:
                        data = json.loads(payload.decode("utf-8", errors="replace"))
                        return data if isinstance(data, dict) else None
                    except Exception:
                        continue
                continue
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None
            self._sock.settimeout(rem)
            try:
                chunk = self._sock.recv(8192)
            except socket.timeout:
                return None
            except OSError:
                return None
            if not chunk:
                return None
            self._buf.extend(chunk)

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Credential extraction helpers
# ---------------------------------------------------------------------------

def extract_credentials_from_cdp_message(msg: Dict[str, Any], acc: Dict[str, str]) -> bool:
    """Update accumulator dict from a single CDP event/response. Returns True if bearer token seen."""
    method = msg.get("method")
    # 1. Cookie list from Network.getCookies (id == 3)
    if msg.get("id") == 3:
        cookies = (msg.get("result") or {}).get("cookies") or []
        parts: List[str] = []
        for c in cookies:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name") or "")
            val = str(c.get("value") or "")
            if name and val:
                parts.append(f"{name}={val}")
            if name == "CloudMES-token" and val and val.lower() != "undefined":
                if not acc.get("token"):
                    acc["token"] = val.strip()
        if parts and not acc.get("cookie"):
            acc["cookie"] = "; ".join(parts)

    # 2. Live API request headers from Network.requestWillBeSent
    if method == "Network.requestWillBeSent":
        req = (msg.get("params") or {}).get("request") or {}
        url = str(req.get("url") or "")
        if "vncmes.ces.myfiinet.com" in url and "/api/" in url:
            headers = req.get("headers") or {}
            if isinstance(headers, dict):
                for k, v in headers.items():
                    lk = str(k).lower()
                    val = str(v or "").strip()
                    if not val:
                        continue
                    if lk == "authorization" and re.match(r"^bearer\s+", val, flags=re.IGNORECASE):
                        tok = re.sub(r"^bearer\s+", "", val, flags=re.IGNORECASE).strip()
                        if tok and tok.lower() != "undefined":
                            acc["token"] = tok
                            acc["from_network"] = "1"
                    elif lk == "uuid":
                        acc["uuid"] = val
                    elif lk == "operation-id":
                        acc["operation_id"] = val
                    elif lk == "cookie":
                        acc["cookie"] = val
                        m = re.search(r"CloudMES-token=([^;\s]+)", val)
                        if m and not acc.get("token") and m.group(1).lower() != "undefined":
                            acc["token"] = m.group(1).strip()
    return bool(acc.get("token"))


def capture_credentials_from_cdp(
    ws_url: str,
    *,
    timeout_sec: float = 10.0,
    reload_page: bool = True,
) -> Optional[Dict[str, str]]:
    acc: Dict[str, str] = {}
    ws: Optional[_SimpleCdpWebSocket] = None
    try:
        ws = _SimpleCdpWebSocket(ws_url, timeout=4.0)
        ws.send_json({"id": 1, "method": "Network.enable", "params": {}})
        ws.send_json({
            "id": 3,
            "method": "Network.getCookies",
            "params": {"urls": ["https://vncmes.ces.myfiinet.com"]},
        })
        if reload_page:
            ws.send_json({"id": 2, "method": "Page.reload", "params": {}})

        deadline = time.monotonic() + timeout_sec
        cookie_seen_at: Optional[float] = None
        while time.monotonic() < deadline:
            msg = ws.recv_json(timeout=0.6)
            if msg is not None:
                if extract_credentials_from_cdp_message(msg, acc):
                    if acc.get("from_network") and acc.get("uuid"):
                        break
                    if cookie_seen_at is None:
                        cookie_seen_at = time.monotonic()
            # If we already captured a valid cookie token and waited ~2.5s for network headers, return it
            if acc.get("token") and cookie_seen_at is not None and (time.monotonic() - cookie_seen_at) >= 2.5:
                break
        if acc.get("token"):
            return {
                "token": acc["token"],
                "uuid": acc.get("uuid", ""),
                "operation_id": acc.get("operation_id", ""),
                "cookie": acc.get("cookie", ""),
            }
        return None
    except Exception:
        return None
    finally:
        if ws is not None:
            ws.close()


def capture_mes_credentials_via_browser(
    *,
    wait_login_sec: float = 120.0,
    launch_if_needed: bool = True,
    on_status: Optional[Callable[[str], None]] = None,
) -> Optional[Dict[str, str]]:
    """Find an open MES Chrome/Edge tab or launch one, then wait until a valid CloudMES token is captured."""
    def _emit(msg: str) -> None:
        if on_status is not None:
            on_status(msg)

    endpoint = _find_ready_mes_endpoint()
    if endpoint is not None:
        port, target = endpoint
        _emit(f"Phát hiện tab CloudMES đang mở (CDP port {port}), đang đọc token...")
        creds = capture_credentials_from_cdp(
            str(target["webSocketDebuggerUrl"]),
            timeout_sec=6.0,
            reload_page=True,
        )
        if creds:
            return creds
    elif launch_if_needed:
        _emit("Đang mở trình duyệt Chrome/Edge tới CloudMES để bạn đăng nhập...")
        launched_port = _launch_browser_with_cdp()
        if not launched_port:
            _emit("Không tìm thấy Chrome hoặc Edge để mở CloudMES.")
            return None
        endpoint = (launched_port, {})
    else:
        _emit("Không tìm thấy cửa sổ trình duyệt CloudMES nào đang mở với CDP.")
        return None

    deadline = time.monotonic() + max(5.0, float(wait_login_sec))
    _emit("Vui lòng đăng nhập CloudMES trên trình duyệt vừa mở (đang chờ token)...")
    while time.monotonic() < deadline:
        found = _find_ready_mes_endpoint()
        if found is not None:
            _, target = found
            ws_url = str(target.get("webSocketDebuggerUrl") or "")
            if ws_url:
                creds = capture_credentials_from_cdp(ws_url, timeout_sec=3.5, reload_page=False)
                if creds:
                    return creds
        time.sleep(2.0)
    _emit("Hết thời gian chờ đăng nhập CloudMES trên trình duyệt.")
    return None
