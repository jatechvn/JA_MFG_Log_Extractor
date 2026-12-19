# -*- coding: utf-8 -*-
"""Zero-dependency Admin authentication, password hashing, and LAN IP discovery for Web UI."""

import hashlib
import hmac
import ipaddress
import secrets
import socket
import threading
import time
from http.cookies import SimpleCookie
from typing import Any, Dict, List, Optional

ADMIN_COOKIE_NAME = "ja_admin_session"
SESSION_TTL_SEC = 12 * 3600
_PBKDF2_ITERATIONS = 120_000
_MAX_LOGIN_FAILURES = 10
_RATE_WINDOW_SEC = 60.0


class UnauthorizedError(Exception):
    """Raised when an admin-only endpoint is accessed without a valid session."""


class TooManyAttemptsError(Exception):
    """Raised when a client exceeds the failed login rate limit."""


def hash_admin_password(plain: str) -> str:
    """Hash a plaintext admin password with PBKDF2-HMAC-SHA256 and a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        plain.encode("utf-8"),
        salt.encode("ascii"),
        _PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_admin_password(candidate: str, stored: str) -> bool:
    """Verify candidate password against PBKDF2 hash or legacy/default plaintext."""
    if not isinstance(candidate, str) or not isinstance(stored, str) or not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        parts = stored.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        actual_hex = hashlib.pbkdf2_hmac(
            "sha256",
            candidate.encode("utf-8"),
            salt.encode("ascii"),
            _PBKDF2_ITERATIONS,
        ).hex()
        return hmac.compare_digest(actual_hex, expected_hex)
    return hmac.compare_digest(candidate, stored)


def is_loopback_ip(client_ip: str) -> bool:
    """Return True if client_ip is a loopback address (IPv4, IPv6, or IPv4-mapped)."""
    raw = (client_ip or "").strip()
    if not raw:
        return False
    if raw.startswith("::ffff:"):
        raw = raw[7:]
    try:
        return ipaddress.ip_address(raw).is_loopback
    except ValueError:
        return raw in ("127.0.0.1", "::1", "localhost")


def detect_lan_ipv4_addresses() -> List[str]:
    """Discover non-loopback, non-link-local IPv4 addresses bound on this host."""
    found: List[str] = []
    seen = set()

    def _add(addr: str) -> None:
        if not addr or addr in seen:
            return
        try:
            obj = ipaddress.ip_address(addr)
        except ValueError:
            return
        if obj.version == 4 and not obj.is_loopback and not obj.is_link_local and not obj.is_unspecified:
            seen.add(addr)
            found.append(addr)

    # Probe primary outbound interface first (no packets actually transmitted over UDP)
    for probe_target in ("172.21.168.241", "8.8.8.8"):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.2)
            sock.connect((probe_target, 80))
            _add(sock.getsockname()[0])
        except OSError:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            _add(info[4][0])
    except OSError:
        pass

    return found


def extract_session_token(headers: Any) -> Optional[str]:
    """Extract admin token from X-Admin-Token, Authorization Bearer, or Cookie header."""
    if headers is None:
        return None
    direct = (headers.get("X-Admin-Token") or "").strip()
    if direct:
        return direct
    auth_hdr = (headers.get("Authorization") or "").strip()
    if auth_hdr.lower().startswith("bearer "):
        tok = auth_hdr[7:].strip()
        if tok:
            return tok
    cookie_hdr = headers.get("Cookie") or ""
    if cookie_hdr:
        jar = SimpleCookie()
        try:
            jar.load(cookie_hdr)
            morsel = jar.get(ADMIN_COOKIE_NAME)
            if morsel and morsel.value:
                return morsel.value.strip()
        except Exception:
            return None
    return None


class AdminSessionManager:
    """Thread-safe in-memory session store with basic per-IP login rate limiting."""

    def __init__(self, ttl_sec: int = SESSION_TTL_SEC) -> None:
        self._ttl_sec = max(60, int(ttl_sec))
        self._lock = threading.Lock()
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._failed_attempts: Dict[str, List[float]] = {}

    def _prune_locked(self, now: float) -> None:
        expired = [tok for tok, info in self._sessions.items() if info["expires_at"] <= now]
        for tok in expired:
            self._sessions.pop(tok, None)

    def authenticate(
        self,
        username: str,
        password: str,
        client_ip: str,
        expected_user: str,
        expected_pass: str,
    ) -> Optional[str]:
        now = time.time()
        ip_key = (client_ip or "unknown").strip()
        with self._lock:
            attempts = [t for t in self._failed_attempts.get(ip_key, []) if now - t < _RATE_WINDOW_SEC]
            self._failed_attempts[ip_key] = attempts
            if len(attempts) >= _MAX_LOGIN_FAILURES:
                raise TooManyAttemptsError("Quá nhiều lần đăng nhập sai. Vui lòng thử lại sau 1 phút.")

        user_ok = hmac.compare_digest(str(username or "").strip(), str(expected_user or "").strip())
        pass_ok = verify_admin_password(str(password or ""), str(expected_pass or ""))

        with self._lock:
            self._prune_locked(now)
            if not (user_ok and pass_ok):
                self._failed_attempts.setdefault(ip_key, []).append(now)
                return None
            self._failed_attempts.pop(ip_key, None)
            token = secrets.token_urlsafe(32)
            self._sessions[token] = {
                "username": str(expected_user).strip(),
                "expires_at": now + self._ttl_sec,
            }
            return token

    def validate_token(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        now = time.time()
        with self._lock:
            info = self._sessions.get(token)
            if info is None:
                return None
            if info["expires_at"] <= now:
                self._sessions.pop(token, None)
                return None
            return {"username": info["username"], "expires_at": info["expires_at"]}

    def revoke_token(self, token: Optional[str]) -> None:
        if not token:
            return
        with self._lock:
            self._sessions.pop(token, None)
