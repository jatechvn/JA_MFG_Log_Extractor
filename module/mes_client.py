# -*- coding: utf-8 -*-
"""CloudMES client, session persistence, silent auto-relogin & SN -> Test Host IP resolver.

Zero external Python dependencies (100% stdlib).
Mirrors the HTTPS JSON protocol used by JA_MES_Tool without logging or leaking secrets.
"""

import base64
import ctypes
import ctypes.wintypes
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ip_utils import parse_testhost_to_ip
from .log_io import get_default_reports_dir

MES_BASE_URL = "https://vncmes.ces.myfiinet.com"
MES_ORG_CODE = "CABG_VN"
MES_OPERATION_ID = "1826874274766209025"
MES_FACTORY_ID = "13"
MES_TIMEZONE = "+07:00"
MES_DEFAULT_COPE_CODE = "F_VN"
MES_BASIC_AUTH = "Basic dW5kZWZpbmVkOnVuZGVmaW5lZA=="
MES_DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_OBF_KEY = b"JA_MFG_Log_Extractor::CloudMES::v1"
_RESOLVE_CACHE_TTL_SEC = 60.0
_REQUEST_TIMEOUT_SEC = 18.0
_PASS_VALUES = {"PASS", "OK", "P", "SUCCESS", "1"}
_FAIL_VALUES = {"FAIL", "NG", "F", "ERROR", "0"}
_CAPTCHA_HINTS = ("captcha", "mã xác nhận", "验证码", "verify code", "validate code")


class MesError(Exception):
    """Domain exception for CloudMES operations."""

    def __init__(self, message: str, *, status_code: int = 0, requires_captcha: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.requires_captcha = requires_captcha


# ---------------------------------------------------------------------------
# DPAPI / Obfuscation helpers (for remembered MES password on disk)
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]


def _dpapi_protect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("DPAPI is Windows-only")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("DPAPI is Windows-only")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _xor_bytes(data: bytes, key: bytes = _OBF_KEY) -> bytes:
    klen = len(key)
    return bytes(b ^ key[i % klen] for i, b in enumerate(data))


def _protect_secret(plain: str) -> str:
    if not plain:
        return ""
    raw = plain.encode("utf-8")
    if sys.platform == "win32":
        try:
            enc = _dpapi_protect(raw)
            return "dpapi:" + base64.b64encode(enc).decode("ascii")
        except Exception:
            pass
    return "obf:" + base64.b64encode(_xor_bytes(raw)).decode("ascii")


def _unprotect_secret(encoded: str) -> str:
    if not encoded or not isinstance(encoded, str):
        return ""
    try:
        if encoded.startswith("dpapi:"):
            raw = base64.b64decode(encoded[6:].encode("ascii"))
            return _dpapi_unprotect(raw).decode("utf-8")
        if encoded.startswith("obf:"):
            raw = base64.b64decode(encoded[4:].encode("ascii"))
            return _xor_bytes(raw).decode("utf-8")
    except Exception:
        return ""
    return ""


# ---------------------------------------------------------------------------
# JWT / Record parsing helpers
# ---------------------------------------------------------------------------

def _strip_bearer(token: str) -> str:
    tok = (token or "").strip()
    return re.sub(r"^bearer\s+", "", tok, flags=re.IGNORECASE).strip()


def decode_jwt_account(token: str) -> str:
    """Decode account name from a JWT access token without verifying signature."""
    raw = _strip_bearer(token)
    parts = raw.split(".")
    if len(parts) < 2:
        return ""
    payload_b64 = parts[1].replace("-", "+").replace("_", "/")
    pad = len(payload_b64) % 4
    if pad:
        payload_b64 += "=" * (4 - pad)
    try:
        data = json.loads(base64.b64decode(payload_b64).decode("utf-8", errors="ignore"))
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    for key in ("user_account", "username", "account", "userName", "loginName", "sub"):
        val = str(data.get(key) or "").strip()
        if val:
            return val
    return ""


def _is_pass_result(val: str) -> bool:
    return (val or "").strip().upper() in _PASS_VALUES


def _is_fail_result(val: str) -> bool:
    return (val or "").strip().upper() in _FAIL_VALUES


def _normalize_ts(val: Any) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    digits = re.sub(r"[^0-9]", "", s)
    if len(digits) >= 14:
        return digits[:14]
    if len(digits) >= 8:
        return digits.ljust(14, "0")
    return s


def _safe_int(val: Any) -> int:
    s = str(val or "").strip()
    if not s:
        return 0
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else 0


_TS_FIELDS_PRIORITY = (
    "testEndDate",
    "endTime",
    "testDate",
    "testStartDate",
    "startTime",
    "lastEditedDt",
    "operateDt",
    "createdDt",
)


def _extract_effective_ts(rec: Dict[str, Any]) -> Tuple[str, str]:
    """Return (normalized_14_digits, raw_display_str) from the first valid timestamp field."""
    for field in _TS_FIELDS_PRIORITY:
        raw = str(rec.get(field) or "").strip()
        if not raw:
            continue
        norm = _normalize_ts(raw)
        if len(norm) >= 8 and norm.isdigit():
            return norm, raw
    return "", ""


def _record_sort_key(rec: Dict[str, Any]) -> Tuple[str, int, str, int]:
    """Single effective timestamp so a newer start-only run always outranks an older ended run."""
    eff_ts, _ = _extract_effective_ts(rec)
    has_end = 1 if _normalize_ts(rec.get("testEndDate") or rec.get("endTime")) else 0
    start_ts = _normalize_ts(rec.get("testStartDate") or rec.get("startTime"))
    return (eff_ts, has_end, start_ts, _safe_int(rec.get("testNo")))


def _extract_record_list(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("list", "records", "rows", "items"):
            val = data.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


def _extract_host_and_ip(rec: Dict[str, Any], ip_prefix: Optional[str]) -> Tuple[str, Optional[str]]:
    candidates = [
        rec.get("loc"),
        rec.get("stationId"),
        rec.get("lineStationCode"),
        rec.get("lineStation"),
        rec.get("eqpId"),
        rec.get("testLogPath"),
    ]
    first_non_empty = ""
    for raw in candidates:
        val = str(raw or "").strip()
        if not val:
            continue
        if not first_non_empty:
            first_non_empty = val
        ip = parse_testhost_to_ip(val, ip_prefix=ip_prefix)
        if ip:
            return val, ip
    return first_non_empty, None


def _build_stage_tokens(prefer_stages: Optional[List[str]]) -> List[str]:
    if not prefer_stages:
        return []
    tokens: List[str] = []
    for st in prefer_stages:
        s = str(st or "").strip().lower()
        if not s or s == "all":
            return []
        if s not in tokens:
            tokens.append(s)
        # Map full log prefix names to short MES process codes (e.g., rbod_fin2 -> fin2, jbod_cto -> cto)
        if "_" in s:
            short = s.split("_")[-1].strip()
            if short and len(short) >= 3 and short not in tokens:
                tokens.append(short)
    return tokens


def _matches_stage(rec: Dict[str, Any], stage_tokens: List[str]) -> bool:
    if not stage_tokens:
        return False
    hay = " ".join(
        str(rec.get(k) or "")
        for k in ("processCode", "currentProcessCode", "zipFileName", "testLogPath", "stationId")
    ).lower()
    return any(tok in hay for tok in stage_tokens)


def _select_best_test_record(
    records: List[Dict[str, Any]],
    *,
    prefer_status: Optional[str] = "pass",
    prefer_stages: Optional[List[str]] = None,
    ip_prefix: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], str, Optional[str], str, List[Dict[str, str]], str, str]:
    """Select best matching MES test record (prioritizes latest PASS matching stage)."""
    enriched: List[Tuple[Tuple[str, int, str, int], Dict[str, Any], str, str]] = []
    for rec in records:
        raw_host, ip = _extract_host_and_ip(rec, ip_prefix)
        if not ip:
            continue
        enriched.append((_record_sort_key(rec), rec, raw_host, ip))

    if not enriched:
        return None, "", None, "", [], "", ""

    enriched.sort(key=lambda t: t[0], reverse=True)

    candidates: List[Dict[str, str]] = []
    seen_ips = set()
    for _, rec, raw_host, ip in enriched:
        if ip in seen_ips:
            continue
        seen_ips.add(ip)
        _, eff_disp = _extract_effective_ts(rec)
        candidates.append({
            "test_host": raw_host,
            "ip": ip,
            "process_code": str(rec.get("processCode") or rec.get("currentProcessCode") or "").strip(),
            "test_result": str(rec.get("testResult") or rec.get("result") or "").strip().upper(),
            "test_end_date": eff_disp,
        })
        if len(candidates) >= 3:
            break

    want_status = (prefer_status or "pass").strip().lower()
    stage_tokens = _build_stage_tokens(prefer_stages)
    stage_label = "/".join(prefer_stages) if (prefer_stages and stage_tokens) else ""

    def _status_ok(rec: Dict[str, Any]) -> bool:
        res = str(rec.get("testResult") or rec.get("result") or "").strip()
        if want_status == "all":
            return True
        if want_status == "pass":
            return _is_pass_result(res)
        if want_status == "fail":
            return _is_fail_result(res)
        return res.upper() == want_status.upper()

    def _build_latest_other_note(chosen_rec: Dict[str, Any], chosen_ip: str) -> str:
        _, newest_rec, newest_host, newest_ip = enriched[0]
        if newest_rec is chosen_rec:
            return ""
        _, newest_disp = _extract_effective_ts(newest_rec)
        newest_res = str(newest_rec.get("testResult") or newest_rec.get("result") or "").strip().upper() or "N/A"
        newest_proc = str(newest_rec.get("processCode") or newest_rec.get("currentProcessCode") or "").strip() or "N/A"
        chosen_res = str(chosen_rec.get("testResult") or chosen_rec.get("result") or "").strip().upper() or "N/A"
        if newest_ip == chosen_ip and newest_res == chosen_res:
            return ""
        when_part = f" lúc {newest_disp}" if newest_disp else ""
        return f"Có bản ghi mới hơn{when_part} ({newest_res} / {newest_proc} tại {newest_host})"

    chosen_rec: Optional[Dict[str, Any]] = None
    chosen_host = ""
    chosen_ip = ""
    note = ""
    matched_criteria = ""

    # Tier 1: matching desired status AND preferred stage (newest first)
    if stage_tokens and want_status != "all":
        for _, rec, raw_host, ip in enriched:
            if _status_ok(rec) and _matches_stage(rec, stage_tokens):
                chosen_rec, chosen_host, chosen_ip = rec, raw_host, ip
                matched_criteria = f"{want_status.upper()} mới nhất ({stage_label})"
                break

    # Tier 2: matching desired status on any stage (newest first)
    if chosen_rec is None and want_status != "all":
        for _, rec, raw_host, ip in enriched:
            if _status_ok(rec):
                chosen_rec, chosen_host, chosen_ip = rec, raw_host, ip
                proc = str(rec.get("processCode") or rec.get("currentProcessCode") or "").strip()
                matched_criteria = f"{want_status.upper()} mới nhất"
                if stage_tokens:
                    note = f"Ưu tiên {want_status.upper()} mới nhất (stage: {proc or 'N/A'})"
                break

    # Tier 1b: if want_status == 'all' and stage_tokens set, prefer preferred stage newest
    if chosen_rec is None and stage_tokens and want_status == "all":
        for _, rec, raw_host, ip in enriched:
            if _matches_stage(rec, stage_tokens):
                chosen_rec, chosen_host, chosen_ip = rec, raw_host, ip
                matched_criteria = f"Mới nhất ({stage_label})"
                break

    # Tier 3: newest record with any valid IP
    if chosen_rec is None:
        _, chosen_rec, chosen_host, chosen_ip = enriched[0]
        got_res = str(chosen_rec.get("testResult") or chosen_rec.get("result") or "").strip().upper() or "N/A"
        if want_status == "pass":
            note = f"Không có bản ghi PASS; tạm dùng bản ghi mới nhất ({got_res})."
            matched_criteria = f"Fallback mới nhất ({got_res})"
        elif want_status == "fail":
            note = f"Không có bản ghi FAIL; tạm dùng bản ghi mới nhất ({got_res})."
            matched_criteria = f"Fallback mới nhất ({got_res})"
        else:
            matched_criteria = "Mới nhất (ALL)"

    latest_other_note = _build_latest_other_note(chosen_rec, chosen_ip)
    return chosen_rec, chosen_host, chosen_ip, note, candidates, matched_criteria, latest_other_note


def _default_ssl_context() -> ssl.SSLContext:
    ca_bundle = os.environ.get("JA_MES_CA_BUNDLE", "").strip()
    if ca_bundle and os.path.isfile(ca_bundle):
        ctx = ssl.create_default_context(cafile=ca_bundle)
    else:
        ctx = ssl.create_default_context()
    # Chỉ tắt xác thực TLS khi người dùng chủ động bật opt-in cho môi trường nội bộ đặc biệt
    if os.environ.get("JA_MES_INSECURE_SSL", "").strip() == "1":
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _default_mes_session_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "JA_MFG_Log_Extractor" / "mes_session.json"
    return Path.home() / ".ja_mfg_log_extractor" / "mes_session.json"


def _legacy_reports_session_path() -> Path:
    return Path(get_default_reports_dir()) / ".mes_session.json"


def _is_captcha_error(message: str) -> bool:
    low = (message or "").lower()
    return any(h in low for h in _CAPTCHA_HINTS)


# ---------------------------------------------------------------------------
# MesSessionManager
# ---------------------------------------------------------------------------

class MesSessionManager:
    """Thread-safe CloudMES session manager with disk persistence & silent auto-relogin."""

    def __init__(
        self,
        session_path: Optional[Path] = None,
        *,
        base_url: str = MES_BASE_URL,
        http_requester: Optional[Callable[..., Tuple[int, Dict[str, Any]]]] = None,
    ):
        self.base_url = base_url.rstrip("/")
        self._using_default_path = session_path is None
        self.session_path = Path(session_path) if session_path else _default_mes_session_path()
        self._http_requester = http_requester
        self._lock = threading.RLock()
        self._relogin_lock = threading.Lock()
        self._resolve_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}

        self._token: str = ""
        self._cookie: str = ""
        self._uuid: str = str(uuid.uuid4())
        self._operation_id: str = MES_OPERATION_ID
        self._account: str = ""
        self._username: str = ""
        self._saved_password: str = ""
        self._login_method: str = "SSO"
        self._cope_code: str = MES_DEFAULT_COPE_CODE
        self._remember_password: bool = True
        self._auto_login: bool = True
        self._manual_logged_out: bool = False
        self._last_verified_at: str = ""

        if self._using_default_path:
            self._migrate_legacy_session_if_needed()
        self._load_state()

    # -- Persistence --------------------------------------------------------

    def _migrate_legacy_session_if_needed(self) -> None:
        legacy_path = _legacy_reports_session_path()
        if not legacy_path.is_file():
            return
        try:
            if not self.session_path.is_file():
                migrated = self._read_state_file(legacy_path)
                if migrated:
                    self._save_state()
        finally:
            try:
                legacy_path.unlink()
            except OSError:
                pass

    def _read_state_file(self, path: Path) -> bool:
        if not path.is_file():
            return False
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False
        if not isinstance(raw, dict):
            return False
        had_plaintext = ("token" in raw and bool(raw.get("token"))) or ("cookie" in raw and bool(raw.get("cookie")))
        with self._lock:
            tok_enc = str(raw.get("token_enc") or "")
            ck_enc = str(raw.get("cookie_enc") or "")
            tok = _unprotect_secret(tok_enc) if tok_enc else str(raw.get("token") or "")
            ck = _unprotect_secret(ck_enc) if ck_enc else str(raw.get("cookie") or "")
            self._token = _strip_bearer(tok)
            self._cookie = ck
            if self._token and not self._cookie:
                self._cookie = f"CloudMES-token={self._token}"
            self._uuid = str(raw.get("uuid") or "").strip() or str(uuid.uuid4())
            self._operation_id = str(raw.get("operation_id") or "").strip() or MES_OPERATION_ID
            self._account = str(raw.get("account") or "").strip() or decode_jwt_account(self._token)
            self._username = str(raw.get("username") or "").strip()
            self._saved_password = _unprotect_secret(str(raw.get("saved_password_enc") or ""))
            method = str(raw.get("login_method") or "SSO").strip().upper()
            self._login_method = method if method in ("SSO", "CLOUDMES", "BROWSER") else "SSO"
            self._cope_code = str(raw.get("cope_code") or MES_DEFAULT_COPE_CODE).strip() or MES_DEFAULT_COPE_CODE
            self._remember_password = bool(raw.get("remember_password", True))
            self._auto_login = bool(raw.get("auto_login", True))
            self._manual_logged_out = bool(raw.get("manual_logged_out", False))
            self._last_verified_at = str(raw.get("last_verified_at") or "")
        return had_plaintext

    def _load_state(self) -> None:
        had_plaintext = self._read_state_file(self.session_path)
        if had_plaintext:
            self._save_state()

    def _save_state(self) -> None:
        with self._lock:
            payload = {
                "token_enc": _protect_secret(self._token) if self._token else "",
                "cookie_enc": _protect_secret(self._cookie) if self._cookie else "",
                "uuid": self._uuid,
                "operation_id": self._operation_id,
                "account": self._account,
                "username": self._username,
                "saved_password_enc": _protect_secret(self._saved_password) if (self._remember_password and self._saved_password) else "",
                "login_method": self._login_method,
                "cope_code": self._cope_code,
                "remember_password": self._remember_password,
                "auto_login": self._auto_login,
                "manual_logged_out": self._manual_logged_out,
                "last_verified_at": self._last_verified_at,
            }
        try:
            self.session_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.session_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp_path.replace(self.session_path)
        except Exception:
            pass

    def clear_cache(self) -> None:
        with self._lock:
            self._resolve_cache.clear()

    # -- HTTP transport -----------------------------------------------------

    def _http_json(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = _REQUEST_TIMEOUT_SEC,
    ) -> Tuple[int, Dict[str, Any]]:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"

        if self._http_requester is not None:
            return self._http_requester(
                method=method,
                url=url,
                path=path,
                query=query,
                json_body=json_body,
                headers=headers or {},
                timeout=timeout,
            )

        data_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        req_headers = dict(headers or {})
        if json_body is not None:
            req_headers.setdefault("Content-Type", "application/json;charset=UTF-8")
        req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method.upper())
        ctx = _default_ssl_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                return int(resp.status), parsed if isinstance(parsed, dict) else {"data": parsed}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw.strip() else {}
                if not isinstance(parsed, dict):
                    parsed = {"message": raw}
            except Exception:
                parsed = {"message": raw or str(exc)}
            return int(exc.code), parsed
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(exc.reason):
                raise MesError(
                    "Lỗi xác thực chứng chỉ TLS CloudMES. Nếu nhà máy dùng CA nội bộ, "
                    "hãy đặt biến môi trường JA_MES_CA_BUNDLE=<đường_dẫn_file_CA.pem>."
                ) from exc
            raise MesError(f"Không thể kết nối CloudMES ({exc.reason}).") from exc
        except Exception as exc:
            raise MesError(f"Lỗi kết nối CloudMES: {exc}") from exc

    def _login_headers(self, captcha_key: str = "", captcha_code: str = "") -> Dict[str, str]:
        with self._lock:
            uid = self._uuid
        hdrs = {
            "Accept": "application/json, text/plain, */*",
            "Authorization": MES_BASIC_AUTH,
            "lang": "vi",
            "operation-id": "",
            "timezone": MES_TIMEZONE,
            "uuid": uid,
            "User-Agent": MES_DEFAULT_UA,
        }
        if captcha_key:
            hdrs["Captcha-Key"] = captcha_key.strip()
        if captcha_code:
            hdrs["Captcha-Code"] = captcha_code.strip()
        return hdrs

    def _authed_headers(self) -> Dict[str, str]:
        with self._lock:
            token = self._token
            cookie = self._cookie or (f"CloudMES-token={token}" if token else "")
            uid = self._uuid
            op_id = self._operation_id or MES_OPERATION_ID
        return {
            "Accept": "application/json, text/plain, */*",
            "Authorization": f"bearer {token}" if token else "",
            "factoryid": MES_FACTORY_ID,
            "lang": "vi",
            "operation-id": op_id,
            "org-code": MES_ORG_CODE,
            "timezone": MES_TIMEZONE,
            "uuid": uid,
            "Cookie": cookie,
            "User-Agent": MES_DEFAULT_UA,
        }

    def _can_silent_relogin(self) -> bool:
        with self._lock:
            return (
                self._auto_login
                and self._remember_password
                and not self._manual_logged_out
                and bool(self._username)
                and bool(self._saved_password)
                and self._login_method in ("SSO", "CLOUDMES")
            )

    def _silent_relogin(self) -> bool:
        if not self._can_silent_relogin():
            return False
        with self._relogin_lock:
            with self._lock:
                username = self._username
                password = self._saved_password
                method = self._login_method
                cope_code = self._cope_code
                remember = self._remember_password
                auto = self._auto_login
            if not username or not password:
                return False
            try:
                self.login(
                    username,
                    password,
                    login_method=method,
                    cope_code=cope_code,
                    remember_password=remember,
                    auto_login=auto,
                )
                return True
            except MesError:
                return False

    def _request_authed(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        retry_on_401: bool = True,
    ) -> Tuple[int, Dict[str, Any]]:
        if not self.ensure_authenticated(allow_auto_relogin=retry_on_401):
            raise MesError("Chưa đăng nhập CloudMES.", status_code=401)
        status, payload = self._http_json(
            method,
            path,
            query=query,
            json_body=json_body,
            headers=self._authed_headers(),
        )
        biz_code = payload.get("code")
        is_unauth = status == 401 or biz_code in (401, "401")
        if is_unauth and retry_on_401 and self._silent_relogin():
            status, payload = self._http_json(
                method,
                path,
                query=query,
                json_body=json_body,
                headers=self._authed_headers(),
            )
        return status, payload

    # -- Auth & Status ------------------------------------------------------

    def get_status(self, verify: bool = False) -> Dict[str, Any]:
        if verify:
            self.verify_session()
        with self._lock:
            return {
                "logged_in": bool(self._token),
                "account": self._account or self._username,
                "username": self._username,
                "login_method": self._login_method,
                "cope_code": self._cope_code,
                "remember_password": self._remember_password,
                "auto_login": self._auto_login,
                "has_saved_password": bool(self._saved_password),
                "last_verified_at": self._last_verified_at,
            }

    def fetch_captcha(self) -> Dict[str, str]:
        status, payload = self._http_json(
            "GET",
            "/api/platform-user/platform/captcha",
            headers=self._login_headers(),
        )
        if status >= 400:
            raise MesError(str(payload.get("msg") or payload.get("message") or f"Lỗi tải Captcha (HTTP {status})."), status_code=status)
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        key = str(data.get("key") or data.get("captchaKey") or "").strip()
        image = str(data.get("image") or data.get("captchaImage") or data.get("img") or "").strip()
        if image and not image.startswith("data:image/"):
            image = f"data:image/png;base64,{image}"
        return {"key": key, "image": image}

    def login(
        self,
        username: str,
        password: str,
        *,
        login_method: str = "SSO",
        cope_code: str = MES_DEFAULT_COPE_CODE,
        remember_password: bool = True,
        auto_login: bool = True,
        captcha_key: str = "",
        captcha_code: str = "",
    ) -> Dict[str, Any]:
        user = (username or "").strip()
        pwd = password or ""
        if not user or not pwd:
            raise MesError("Vui lòng nhập đầy đủ tài khoản và mật khẩu CloudMES.")

        method = (login_method or "SSO").strip().upper()
        if method not in ("SSO", "CLOUDMES"):
            method = "SSO"
        cope = (cope_code or MES_DEFAULT_COPE_CODE).strip() or MES_DEFAULT_COPE_CODE

        if method == "SSO":
            path = "/api/platform-user/platform/sso/login"
            body: Dict[str, Any] = {"type": "pwd", "account": user, "password": pwd}
        else:
            path = "/api/platform-user/platform/login"
            body = {"copeCode": cope, "username": user, "password": pwd, "loginType": 1}

        status, payload = self._http_json(
            "POST",
            path,
            json_body=body,
            headers=self._login_headers(captcha_key=captcha_key, captcha_code=captcha_code),
        )
        code = payload.get("code")
        msg = str(payload.get("msg") or payload.get("message") or payload.get("error") or "").strip()
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        access_token = _strip_bearer(str(data.get("accessToken") or data.get("token") or ""))

        if status >= 400 or (code is not None and str(code) not in ("200", "0")) or not access_token:
            err_msg = msg or f"Đăng nhập CloudMES thất bại (HTTP {status})."
            raise MesError(err_msg, status_code=status, requires_captcha=_is_captcha_error(err_msg))

        account = decode_jwt_account(access_token) or user
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            self._token = access_token
            self._cookie = f"CloudMES-token={access_token}"
            self._account = account
            self._username = user
            self._login_method = method
            self._cope_code = cope
            self._remember_password = bool(remember_password)
            self._auto_login = bool(auto_login)
            self._saved_password = pwd if remember_password else ""
            self._manual_logged_out = False
            self._last_verified_at = now_iso
            self._resolve_cache.clear()
        self._save_state()
        return self.get_status(verify=False)

    def import_browser_credentials(
        self,
        token: str,
        *,
        uuid_val: str = "",
        operation_id: str = "",
        cookie: str = "",
        verify: bool = True,
    ) -> Dict[str, Any]:
        clean_tok = _strip_bearer(token)
        if not clean_tok and cookie:
            m = re.search(r"CloudMES-token=([^;\s]+)", cookie)
            if m:
                clean_tok = _strip_bearer(m.group(1))
        if not clean_tok or clean_tok.lower() == "undefined":
            raise MesError("Không tìm thấy token CloudMES hợp lệ từ trình duyệt.")

        prev_state = (self._token, self._cookie, self._uuid, self._operation_id, self._account, self._login_method, self._manual_logged_out)
        with self._lock:
            self._token = clean_tok
            self._cookie = (cookie or "").strip() or f"CloudMES-token={clean_tok}"
            if "CloudMES-token=" not in self._cookie:
                self._cookie = f"{self._cookie}; CloudMES-token={clean_tok}"
            if uuid_val and uuid_val.strip():
                self._uuid = uuid_val.strip()
            if operation_id and operation_id.strip():
                self._operation_id = operation_id.strip()
            self._account = decode_jwt_account(clean_tok) or self._account or "MES_USER"
            self._login_method = "BROWSER"
            self._manual_logged_out = False

        if verify and not self.verify_session(allow_auto_relogin=False):
            with self._lock:
                (self._token, self._cookie, self._uuid, self._operation_id, self._account, self._login_method, self._manual_logged_out) = prev_state
            raise MesError("Token lấy từ trình duyệt không hợp lệ hoặc đã hết hạn.")

        with self._lock:
            self._last_verified_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            self._resolve_cache.clear()
        self._save_state()
        return self.get_status(verify=False)

    def logout(self, clear_saved_password: bool = False) -> Dict[str, Any]:
        with self._lock:
            had_token = bool(self._token)
            hdrs = self._authed_headers()
        if had_token:
            try:
                self._http_json("POST", "/api/platform-user/platform/logout", headers=hdrs, timeout=6.0)
            except Exception:
                pass
        with self._lock:
            self._token = ""
            self._cookie = ""
            self._manual_logged_out = True
            self._last_verified_at = ""
            if clear_saved_password:
                self._saved_password = ""
                self._account = ""
            self._resolve_cache.clear()
        self._save_state()
        return self.get_status(verify=False)

    def ensure_authenticated(self, allow_auto_relogin: bool = True) -> bool:
        with self._lock:
            if self._token:
                return True
        if allow_auto_relogin:
            return self._silent_relogin()
        return False

    def verify_session(self, allow_auto_relogin: bool = True) -> bool:
        if not self.ensure_authenticated(allow_auto_relogin=allow_auto_relogin):
            return False
        try:
            status, payload = self._request_authed(
                "GET",
                "/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists",
                query={
                    "pageIndex": "1",
                    "pageSize": "1",
                    "sn": "TEST_CONNECTION_SN",
                    "orgCode": MES_ORG_CODE,
                },
                retry_on_401=allow_auto_relogin,
            )
            code = payload.get("code")
            ok = status == 200 and (code is None or str(code) in ("200", "0"))
            if ok:
                with self._lock:
                    self._last_verified_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self._save_state()
                return True
            if status == 401 or code in (401, "401"):
                with self._lock:
                    self._token = ""
                    self._cookie = ""
                self._save_state()
            return False
        except MesError:
            return False

    # -- SN -> Test Host -> IP resolution -----------------------------------

    def _resolve_canonical_sn(self, sn: str) -> Tuple[str, str]:
        try:
            status, payload = self._request_authed(
                "POST",
                "/api/cloudmes-mes/snMaster/getSnMasterProcess",
                json_body={"sn": sn, "orgCode": MES_ORG_CODE},
            )
            if status == 200:
                data = payload.get("data")
                if isinstance(data, dict):
                    canon = str(data.get("sn") or "").strip() or sn
                    prod = str(data.get("productNo") or "").strip()
                    return canon, prod
        except MesError as exc:
            if exc.status_code == 401:
                raise
        return sn, ""

    def resolve_sn_test_host(
        self,
        sn: str,
        *,
        prefer_status: Optional[str] = "pass",
        prefer_stages: Optional[List[str]] = None,
        ip_prefix: Optional[str] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        clean_sn = (sn or "").strip()
        if not clean_sn:
            return {
                "sn": "", "canonical_sn": "", "ok": False, "test_host": "", "ip": "",
                "process_code": "", "test_result": "", "test_end_date": "",
                "product_no": "", "zip_file_name": "", "source": "",
                "fallback_note": "", "matched_criteria": "", "latest_other_note": "",
                "candidates": [], "error": "SN trống.",
            }

        want_status = (prefer_status or "pass").strip().lower()
        stage_key = ",".join(sorted(_build_stage_tokens(prefer_stages)))
        cache_key = f"{clean_sn.upper()}|{want_status}|{stage_key}|{ip_prefix or ''}"
        if use_cache:
            with self._lock:
                cached = self._resolve_cache.get(cache_key)
                if cached and (time.monotonic() - cached[0]) < _RESOLVE_CACHE_TTL_SEC:
                    return dict(cached[1])

        base_res: Dict[str, Any] = {
            "sn": clean_sn,
            "canonical_sn": clean_sn,
            "ok": False,
            "test_host": "",
            "ip": "",
            "process_code": "",
            "test_result": "",
            "test_end_date": "",
            "product_no": "",
            "zip_file_name": "",
            "source": "",
            "fallback_note": "",
            "matched_criteria": "",
            "latest_other_note": "",
            "candidates": [],
            "error": "",
        }

        try:
            canonical_sn, product_no = self._resolve_canonical_sn(clean_sn)
            base_res["canonical_sn"] = canonical_sn
            base_res["product_no"] = product_no

            # Step B: Test records
            status, payload = self._request_authed(
                "GET",
                "/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists",
                query={
                    "pageIndex": "1",
                    "pageSize": "100",
                    "productNo": "",
                    "testStartDate": "",
                    "testEndDate": "",
                    "processCode": "",
                    "woNo": "",
                    "sn": canonical_sn,
                    "stationId": "",
                    "testTime": "",
                    "productSeries": "",
                    "orgCode": MES_ORG_CODE,
                },
            )
            if status == 401 or payload.get("code") in (401, "401"):
                base_res["error"] = "Phiên CloudMES đã hết hạn (401). Vui lòng đăng nhập lại."
                return base_res

            records = _extract_record_list(payload)
            best_rec, raw_host, ip, fallback_note, candidates, matched_criteria, latest_other_note = _select_best_test_record(
                records,
                prefer_status=want_status,
                prefer_stages=prefer_stages,
                ip_prefix=ip_prefix,
            )
            if best_rec is not None and ip:
                _, eff_disp = _extract_effective_ts(best_rec)
                base_res.update({
                    "ok": True,
                    "test_host": raw_host,
                    "ip": ip,
                    "process_code": str(best_rec.get("processCode") or best_rec.get("currentProcessCode") or "").strip(),
                    "test_result": str(best_rec.get("testResult") or best_rec.get("result") or "").strip().upper(),
                    "test_end_date": str(best_rec.get("testEndDate") or best_rec.get("testDate") or eff_disp).strip(),
                    "product_no": str(best_rec.get("productNo") or product_no).strip(),
                    "zip_file_name": str(best_rec.get("zipFileName") or "").strip(),
                    "source": "test_record",
                    "fallback_note": fallback_note,
                    "matched_criteria": matched_criteria,
                    "latest_other_note": latest_other_note,
                    "candidates": candidates,
                    "error": "",
                })
                if use_cache:
                    with self._lock:
                        self._resolve_cache[cache_key] = (time.monotonic(), dict(base_res))
                return base_res

            # Step C: Fallback to snProcess/querySnProcessDetailPageList
            p_status, p_payload = self._request_authed(
                "POST",
                "/api/cloudmes-report-mes/snProcess/querySnProcessDetailPageList",
                json_body={"sn": canonical_sn, "orgCode": MES_ORG_CODE},
            )
            if p_status == 200:
                p_records = _extract_record_list(p_payload)
                p_best, p_host, p_ip, p_note, p_cands, p_criteria, p_latest_other = _select_best_test_record(
                    p_records,
                    prefer_status=want_status,
                    prefer_stages=prefer_stages,
                    ip_prefix=ip_prefix,
                )
                if p_best is not None and p_ip:
                    _, p_eff_disp = _extract_effective_ts(p_best)
                    base_res.update({
                        "ok": True,
                        "test_host": p_host,
                        "ip": p_ip,
                        "process_code": str(p_best.get("currentProcessCode") or p_best.get("processCode") or "").strip(),
                        "test_result": str(p_best.get("result") or p_best.get("testResult") or "").strip().upper(),
                        "test_end_date": str(p_best.get("operateDt") or p_best.get("testEndDate") or p_eff_disp).strip(),
                        "source": "sn_process",
                        "fallback_note": p_note or "Lấy từ lịch sử công đoạn (snProcess).",
                        "matched_criteria": p_criteria,
                        "latest_other_note": p_latest_other,
                        "candidates": p_cands,
                        "error": "",
                    })
                    if use_cache:
                        with self._lock:
                            self._resolve_cache[cache_key] = (time.monotonic(), dict(base_res))
                    return base_res

            if records:
                base_res["error"] = f"Tìm thấy {len(records)} bản ghi MES cho '{canonical_sn}' nhưng không suy ra được IP Test Host."
            else:
                base_res["error"] = f"Không tìm thấy bản ghi test trên CloudMES cho SN '{canonical_sn}'."
            return base_res
        except MesError as exc:
            base_res["error"] = str(exc)
            return base_res
        except Exception as exc:
            base_res["error"] = f"Lỗi tra cứu MES: {exc}"
            return base_res

    def resolve_sn_batch(
        self,
        sns: List[str],
        *,
        prefer_status: Optional[str] = "pass",
        prefer_stages: Optional[List[str]] = None,
        ip_prefix: Optional[str] = None,
        max_workers: int = 6,
        on_progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[Dict[str, Any]]:
        clean_list = [str(s).strip() for s in sns if str(s).strip()]
        if not clean_list:
            return []
        total = len(clean_list)
        results: List[Optional[Dict[str, Any]]] = [None] * total
        done_count = 0

        def _work(idx: int, sn_val: str) -> Tuple[int, Dict[str, Any]]:
            if cancel_event is not None and cancel_event.is_set():
                return idx, {
                    "sn": sn_val, "canonical_sn": sn_val, "ok": False,
                    "test_host": "", "ip": "", "process_code": "", "test_result": "",
                    "test_end_date": "", "product_no": "", "zip_file_name": "",
                    "source": "", "fallback_note": "", "matched_criteria": "",
                    "latest_other_note": "", "candidates": [],
                    "error": "Đã hủy tra cứu MES.",
                }
            res = self.resolve_sn_test_host(
                sn_val,
                prefer_status=prefer_status,
                prefer_stages=prefer_stages,
                ip_prefix=ip_prefix,
            )
            return idx, res

        workers = max(1, min(max_workers, total))
        if workers == 1:
            for idx, sn_val in enumerate(clean_list):
                i, item = _work(idx, sn_val)
                results[i] = item
                done_count += 1
                if on_progress is not None:
                    on_progress(done_count, total, item)
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futs = [executor.submit(_work, idx, sn_val) for idx, sn_val in enumerate(clean_list)]
                for fut in as_completed(futs):
                    i, item = fut.result()
                    results[i] = item
                    done_count += 1
                    if on_progress is not None:
                        on_progress(done_count, total, item)

        return [r for r in results if r is not None]
