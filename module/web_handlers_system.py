# -*- coding: utf-8 -*-
"""System, stations, PN catalog, masked config, history, clipboard, and native dialog handlers."""

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import config as m_config
from .ip_utils import (
    BFT_STATION_LINES,
    DEFAULT_STATION_OCTET3,
    STATION_LINES,
    get_bft_station_lookup,
    get_station_lookup,
)
from .local_config import load_local_config
from .log_io import get_default_downloads_dir, get_default_reports_dir
from .parser_registry import SUPPORTED_PN_CATALOG
from .smart_actions import (
    RecentHistoryManager,
    detect_clipboard_ip,
    detect_clipboard_sn,
    get_clipboard_text,
    open_native_path_dialog,
)
from .web_auth import hash_admin_password


def _redact_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """Deep-copy settings and blank out all passwords while exposing boolean has_password flags."""
    safe = deepcopy(settings)
    for section_name in ("bridge", "ssh", "windows_ssh", "web_admin"):
        sec = safe.get(section_name)
        if isinstance(sec, dict) and "password" in sec:
            sec["has_password"] = bool(sec.get("password"))
            sec["password"] = ""
    ssh_sec = safe.get("ssh")
    if isinstance(ssh_sec, dict) and isinstance(ssh_sec.get("fallback_credentials"), list):
        ssh_sec["fallback_credentials"] = [
            [u, ""] for u, _ in ssh_sec["fallback_credentials"]
        ]
    return safe


def handle_health(
    lan_mode: bool,
    app_version: str,
    *,
    public_lan: bool = False,
    lan_urls: Optional[List[str]] = None,
    client_is_local: bool = True,
    admin_user: str = "",
) -> Dict[str, Any]:
    return {
        "ok": True,
        "app": "JA_MFG_Log_Extractor",
        "version": app_version,
        "lan_mode": bool(lan_mode),
        "public_lan": bool(public_lan),
        "client_is_local": bool(client_is_local),
        "lan_urls": list(lan_urls or []),
        "authenticated": bool(admin_user),
        "role": "admin" if admin_user else "viewer",
        "username": admin_user,
        "reports_dir": get_default_reports_dir(),
        "downloads_dir": get_default_downloads_dir(),
    }


def handle_stations() -> Dict[str, Any]:
    lookup = get_station_lookup(ip_prefix=m_config.DEFAULT_IP_PREFIX, octet3=DEFAULT_STATION_OCTET3)
    active_count = sum(1 for item in lookup.values() if item["active"])
    bft_lookup = get_bft_station_lookup(ip_prefix=m_config.DEFAULT_IP_PREFIX, octet3=DEFAULT_STATION_OCTET3)
    bft_active_count = sum(1 for item in bft_lookup.values() if item["active"])
    return {
        "ip_prefix": m_config.DEFAULT_IP_PREFIX,
        "octet3": DEFAULT_STATION_OCTET3,
        "total_stations": len(lookup),
        "active_stations": active_count,
        "lines": STATION_LINES,
        "bft_total_stations": len(bft_lookup),
        "bft_active_stations": bft_active_count,
        "bft_lines": BFT_STATION_LINES,
    }


def handle_catalog() -> Dict[str, Any]:
    items = []
    for entry in SUPPORTED_PN_CATALOG:
        items.append({
            "pn": entry["pn"],
            "aliases": list(entry["aliases"]),
            "unit_type": entry["unit_type"],
            "family": entry["family"],
            "reports": list(entry["reports"]),
            "description": entry["description"],
        })
    return {"count": len(items), "items": items}


def handle_get_config() -> Dict[str, Any]:
    return {
        "config_path": str(m_config.CONFIG_PATH),
        "settings": _redact_settings(m_config.LOCAL_SETTINGS),
    }


def handle_update_config(body: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and persist config updates, preserving existing passwords when left blank."""
    supplied = body.get("settings")
    if not isinstance(supplied, dict):
        raise ValueError("Trường 'settings' phải là JSON object.")

    cfg_path: Path = Path(m_config.CONFIG_PATH)
    raw: Dict[str, Any] = {}
    if cfg_path.exists():
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    else:
        raw = deepcopy(m_config.LOCAL_SETTINGS)

    allowed_sections = ("network", "bridge", "ssh", "windows_ssh", "ui", "log_filter", "web_admin")
    for section in allowed_sections:
        incoming = supplied.get(section)
        if not isinstance(incoming, dict):
            continue
        target = raw.setdefault(section, {})
        if not isinstance(target, dict):
            target = {}
            raw[section] = target
        for key, val in incoming.items():
            if key == "has_password":
                continue
            if key == "password":
                # Empty password means keep existing saved credential
                if isinstance(val, str) and val != "":
                    target[key] = hash_admin_password(val) if section == "web_admin" else val
                continue
            if key == "fallback_credentials":
                continue
            target[key] = val

    # Validate via temp file before touching live config.json
    tmp_fd, tmp_name = tempfile.mkstemp(prefix="ja_cfg_validate_", suffix=".json")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        validated = load_local_config(tmp_path)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass

    cfg_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Reload active runtime settings in module.config
    m_config.LOCAL_SETTINGS = validated
    m_config.DEFAULT_IP_PREFIX = validated["network"]["ip_prefix"]
    m_config.DEFAULT_TARGET_NETWORK = validated["network"]["target_network"]
    m_config.DEFAULT_CLIENT_NETWORK = validated["network"]["client_network"]
    m_config.DEFAULT_SSH_USER = validated["ssh"]["username"]
    m_config.DEFAULT_SSH_PASSWORD = validated["ssh"]["password"]
    m_config.DEFAULT_SSH_PORT = validated["ssh"]["port"]
    m_config.DEFAULT_WIN_SSH_USER = validated["windows_ssh"]["username"]
    m_config.DEFAULT_WIN_SSH_PASSWORD = validated["windows_ssh"]["password"]
    m_config.DEFAULT_BRIDGE_HOST = validated["bridge"]["host"]
    m_config.DEFAULT_BRIDGE_USER = validated["bridge"]["username"]
    m_config.DEFAULT_BRIDGE_PASSWORD = validated["bridge"]["password"]
    m_config.DEFAULT_BRIDGE_CONNECTION = validated["bridge"]["connection"]
    m_config.DEFAULT_BRIDGE_TRANSPORT = validated["bridge"]["transport"]
    m_config.DEFAULT_BRIDGE_SSH_PORT = validated["bridge"]["ssh_port"]
    m_config.DEFAULT_BRIDGE_WINRM_HTTPS = validated["bridge"]["winrm_https"]
    m_config.CONFIG_ERROR_MSG = ""

    return {
        "ok": True,
        "settings": _redact_settings(validated),
    }


def handle_history() -> Dict[str, Any]:
    max_hist = int(m_config.LOCAL_SETTINGS.get("ui", {}).get("max_recent_history", 5))
    mgr = RecentHistoryManager(m_config.HISTORY_FILE, max_items=max_hist)
    return {"history": mgr.load()}


def handle_pick_path(body: Dict[str, Any], lan_mode: bool) -> Dict[str, Any]:
    if lan_mode:
        raise PermissionError("Hộp thoại chọn đường dẫn Windows bị tắt trong chế độ --lan.")
    mode = str(body.get("mode", "folder") or "folder").strip().lower()
    if mode not in ("folder", "file", "csv"):
        mode = "folder"
    title = str(body.get("title", "Chọn đường dẫn") or "Chọn đường dẫn")[:120]
    selected = open_native_path_dialog(mode=mode, title=title)
    return {"path": selected or ""}


def handle_clipboard_read(lan_mode: bool) -> Dict[str, Any]:
    if lan_mode:
        raise PermissionError("Đọc clipboard máy chủ bị tắt trong chế độ --lan.")
    text = get_clipboard_text()
    return {
        "text": text,
        "detected_ip": detect_clipboard_ip(text, default_prefix=m_config.DEFAULT_IP_PREFIX),
        "detected_sn": detect_clipboard_sn(text, default_prefix=m_config.DEFAULT_IP_PREFIX),
    }
