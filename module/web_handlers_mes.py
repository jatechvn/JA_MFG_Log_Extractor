# -*- coding: utf-8 -*-
"""Web API handlers for CloudMES authentication, browser sync, and SN -> Test Host IP lookup."""

from typing import Any, Dict, List

from . import config as m_config
from . import remote_workflow as m_remote_wf
from .log_finder import parse_sn_list
from .mes_browser import capture_mes_credentials_via_browser
from .mes_client import MesError, MesSessionManager


def handle_mes_status(
    mes: MesSessionManager,
    qs: Dict[str, List[str]],
    *,
    can_manage: bool,
) -> Dict[str, Any]:
    verify_raw = (qs.get("verify") or ["0"])[0].strip().lower()
    verify = verify_raw in ("1", "true", "yes")
    st = mes.get_status(verify=verify)
    st["can_manage"] = bool(can_manage)
    return st


def handle_mes_captcha(mes: MesSessionManager) -> Dict[str, Any]:
    try:
        return mes.fetch_captcha()
    except MesError as exc:
        raise ValueError(str(exc)) from exc


def handle_mes_login(mes: MesSessionManager, body: Dict[str, Any]) -> Dict[str, Any]:
    username = str(body.get("username", "") or "").strip()
    password = str(body.get("password", "") or "")
    login_method = str(body.get("login_method", "SSO") or "SSO").strip().upper()
    cope_code = str(body.get("cope_code", "F_VN") or "F_VN").strip() or "F_VN"
    remember_password = bool(body.get("remember_password", True))
    auto_login = bool(body.get("auto_login", True))
    captcha_key = str(body.get("captcha_key", "") or "").strip()
    captcha_code = str(body.get("captcha_code", "") or "").strip()

    try:
        st = mes.login(
            username,
            password,
            login_method=login_method,
            cope_code=cope_code,
            remember_password=remember_password,
            auto_login=auto_login,
            captcha_key=captcha_key,
            captcha_code=captcha_code,
        )
        st["ok"] = True
        st["can_manage"] = True
        return st
    except MesError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "requires_captcha": bool(exc.requires_captcha),
        }


def handle_mes_logout(mes: MesSessionManager, body: Dict[str, Any]) -> Dict[str, Any]:
    clear_saved = bool(body.get("clear_saved_password", False))
    st = mes.logout(clear_saved_password=clear_saved)
    st["ok"] = True
    st["can_manage"] = True
    return st


def handle_mes_browser_sync(mes: MesSessionManager, body: Dict[str, Any]) -> Dict[str, Any]:
    wait_sec = float(body.get("wait_sec") or 20.0)
    wait_sec = max(5.0, min(120.0, wait_sec))
    launch_browser = bool(body.get("launch_browser", True))
    status_lines: List[str] = []

    creds = capture_mes_credentials_via_browser(
        wait_login_sec=wait_sec,
        launch_if_needed=launch_browser,
        on_status=lambda m: status_lines.append(m),
    )
    if not creds or not creds.get("token"):
        last_msg = status_lines[-1] if status_lines else "Không bắt được token CloudMES từ trình duyệt."
        raise ValueError(last_msg)

    try:
        st = mes.import_browser_credentials(
            creds["token"],
            uuid_val=creds.get("uuid", ""),
            operation_id=creds.get("operation_id", ""),
            cookie=creds.get("cookie", ""),
            verify=True,
        )
        st["ok"] = True
        st["can_manage"] = True
        return st
    except MesError as exc:
        raise ValueError(str(exc)) from exc


def handle_mes_resolve(mes: MesSessionManager, body: Dict[str, Any]) -> Dict[str, Any]:
    raw_sns = body.get("sns")
    if isinstance(raw_sns, list):
        sns: List[str] = []
        for entry in raw_sns:
            for tok in parse_sn_list(str(entry or "")):
                if tok not in sns:
                    sns.append(tok)
    else:
        sns = parse_sn_list(str(raw_sns or body.get("sn") or ""))

    if not sns:
        raise ValueError("Vui lòng nhập ít nhất 1 Serial Number để tra IP trên MES.")

    if not mes.ensure_authenticated():
        raise ValueError("Chưa đăng nhập CloudMES. Hãy đăng nhập MES trước khi tra IP tự động.")

    eff_stages, eff_status, _ = m_remote_wf.resolve_remote_filter_config(
        stages=body.get("stages") or None,
        status_filter=body.get("status_filter") or None,
        all_logs=bool(body.get("all_logs", False)),
        diagnose=bool(body.get("diagnose", False)),
        fallback_if_no_match=body.get("fallback_if_no_match"),
    )

    items = mes.resolve_sn_batch(
        sns,
        prefer_status=eff_status or "pass",
        prefer_stages=list(eff_stages) if eff_stages else None,
        ip_prefix=m_config.DEFAULT_IP_PREFIX,
    )
    ok_count = sum(1 for it in items if it.get("ok"))
    return {
        "items": items,
        "ok_count": ok_count,
        "error_count": len(items) - ok_count,
        "applied_stages": list(eff_stages) if eff_stages else [],
        "applied_status": eff_status or "ALL",
    }
