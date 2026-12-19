"""Remote station search and extraction workflow (Web-ready 2-phase API + CLI adapter)."""

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import config as m_config
from . import remote_fetcher as m_remote_fetcher
from .bridge import build_bridge_settings, should_use_bridge
from .console_style import Color
from .ip_utils import expand_ip, get_station_line_info
from .log_finder import (
    apply_smart_log_filter,
    format_entries_table_colored,
    normalize_stage_filter,
    normalize_status_filter,
    parse_selection,
    parse_sn_list,
)
from .log_io import from_long_path, get_default_reports_dir, to_long_path
from .remote_commands import (
    DEFAULT_RECENT_SCAN_LIMIT,
    MAX_RECENT_SCAN_LIMIT,
    RECENT_SN_WILDCARD,
    clamp_recent_limit,
)


def _resolve_downloads_dir() -> str:
    """Resolve downloads dir through extraction_workflows so existing mock patches apply."""
    from . import extraction_workflows as m_wf
    return m_wf.get_default_downloads_dir()
from .reporting import export_cycle_time_summary_csv
from .smart_actions import RecentHistoryManager, export_retry_csv


def resolve_remote_filter_config(
    stages=None,
    status_filter=None,
    all_logs: bool = False,
    diagnose: bool = False,
    fallback_if_no_match=None,
) -> Tuple[Optional[Tuple[str, ...]], Optional[str], bool]:
    """Resolve effective (stages, status, fallback_if_no_match) from args and local config."""
    cfg_filter = m_config.LOCAL_SETTINGS.get("log_filter", {})
    if all_logs:
        return None, None, False
    explicit_filter = (stages is not None) or (status_filter is not None)
    eff_stages = normalize_stage_filter(
        stages if stages is not None else cfg_filter.get("default_stages", ["rbod_fin2", "jbod_cto"])
    )
    if status_filter is not None:
        eff_status = normalize_status_filter(status_filter)
    elif diagnose:
        eff_status = None
    else:
        eff_status = normalize_status_filter(cfg_filter.get("default_status", "PASS"))
    if fallback_if_no_match is not None:
        eff_fallback = bool(fallback_if_no_match)
    elif explicit_filter:
        eff_fallback = False
    else:
        eff_fallback = bool(cfg_filter.get("fallback_if_no_match", True))
    return eff_stages, eff_status, eff_fallback


def _is_wildcard_sn(sn_query: str) -> bool:
    return (sn_query or "").strip().upper() in ("", "*", "RECENT", "ALL")


def resolve_target_sns_for_entry(
    entry_name: str,
    sn_query: str,
    detect_sns_fn: Callable[[str], List[str]],
) -> List[str]:
    """Select target SN(s) to extract from a matched remote package name."""
    detected_sns = detect_sns_fn(entry_name)
    if _is_wildcard_sn(sn_query):
        return list(detected_sns)
    q_up = sn_query.upper()
    target_sns = [d_sn for d_sn in detected_sns if q_up == d_sn.upper() or q_up in d_sn.upper()]
    if not target_sns:
        if detected_sns and len(detected_sns) == 1:
            target_sns = [detected_sns[0]]
        elif detected_sns and not q_up.startswith(("SAF", "SGF", "FVB", "PM")):
            target_sns = list(detected_sns)
        else:
            target_sns = [q_up]
    return target_sns


def search_remote_runs(
    service,
    sn_list: Sequence[str],
    remote_path=None,
    *,
    max_days=None,
    latest_n=None,
    stages=None,
    status_filter=None,
    fallback_if_no_match: bool = True,
    allow_status_fallback: bool = True,
) -> Dict[str, Any]:
    """Phase 1 (pure data, zero interactive input): search and filter runs per SN."""
    per_sn = []
    for sn_query in sn_list:
        entries, found_in_path = service.find_matching_entries(remote_path, sn_query)
        filter_res = apply_smart_log_filter(
            entries,
            max_days=max_days,
            latest_n=latest_n,
            stages=stages,
            status_filter=status_filter,
            fallback_if_no_match=fallback_if_no_match,
            allow_status_fallback=allow_status_fallback,
        )
        per_sn.append({
            "sn": sn_query,
            "found_in_path": found_in_path,
            "filter_result": filter_res,
        })
    return {"items": per_sn}


def search_remote_recent_runs(
    service,
    remote_path=None,
    *,
    recent_limit: int = DEFAULT_RECENT_SCAN_LIMIT,
    max_days=None,
    stages=None,
    status_filter=None,
    fallback_if_no_match: bool = True,
    allow_status_fallback: bool = True,
) -> Dict[str, Any]:
    """Phase 1 (IP-only, Bridge-safe): scan only the N newest log packages on the station."""
    safe_limit = clamp_recent_limit(recent_limit)
    fetch_limit = min(safe_limit * 2, MAX_RECENT_SCAN_LIMIT) if status_filter else safe_limit
    entries, found_in_path = service.find_recent_entries(
        remote_path,
        limit=fetch_limit,
        stages=stages,
        fallback_unfiltered=fallback_if_no_match,
    )
    filter_res = apply_smart_log_filter(
        entries,
        max_days=max_days,
        latest_n=safe_limit,
        stages=stages,
        status_filter=status_filter,
        fallback_if_no_match=fallback_if_no_match,
        allow_status_fallback=allow_status_fallback,
    )
    return {
        "items": [{
            "sn": RECENT_SN_WILDCARD,
            "found_in_path": found_in_path,
            "filter_result": filter_res,
        }]
    }


def execute_remote_entries(
    service,
    host: str,
    sn_query: str,
    selected_entries: Sequence,
    *,
    output_base: str,
    dl_dir: Path,
    keep_raw_zip: bool = False,
    diagnose: bool = False,
    download_only: bool = False,
    single_extract_fn: Optional[Callable] = None,
    detect_sns_fn: Optional[Callable[[str], List[str]]] = None,
    on_progress: Optional[Callable[[Dict], None]] = None,
) -> List[Dict]:
    """Phase 2 (pure, zero interactive input): download or extract selected remote entries."""
    from . import extraction_workflows as m_wf

    extract_fn = single_extract_fn or m_wf.process_single_extraction
    detect_fn = detect_sns_fn or m_wf.detect_sns_from_folder
    results: List[Dict] = []

    def _emit(payload: Dict) -> None:
        if on_progress is not None:
            try:
                on_progress(payload)
            except Exception:
                pass

    if download_only:
        for idx, entry in enumerate(selected_entries, 1):
            _emit({"phase": "download", "index": idx, "total": len(selected_entries), "name": entry.name, "host": host})
            print(f"\n   {Color.BRIGHT_CYAN}⬇ Đang tải full log '{entry.name}' [--download-only]...{Color.RESET}")
            try:
                saved_path = service.download_entry(entry, dl_dir, selective=False)
                print(f"   {Color.GREEN}💾 Đã tải về tại: {saved_path}{Color.RESET}")
                disp_sn = sn_query.upper()
                if _is_wildcard_sn(sn_query):
                    det = detect_fn(entry.name)
                    disp_sn = det[0] if det else entry.name
                results.append({
                    "sn": disp_sn,
                    "source_target": host,
                    "output_base": str(dl_dir),
                    "unit_type": "DOWNLOAD-ONLY",
                    "controller": entry.stage.upper(),
                    "status": "SUCCESS",
                    "error": "",
                    "out_dir": str(saved_path),
                    "cycle_time": entry.end_time_str,
                    "metadata": {"test_result": entry.test_result, "stage": entry.stage},
                    "warnings": [],
                })
            except Exception as exc:
                print(f"   {Color.RED}✖ Lỗi khi tải '{entry.name}': {exc}{Color.RESET}")
                disp_sn = sn_query.upper()
                if _is_wildcard_sn(sn_query):
                    det = detect_fn(entry.name)
                    disp_sn = det[0] if det else entry.name
                results.append({
                    "sn": disp_sn,
                    "source_target": host,
                    "output_base": str(dl_dir),
                    "unit_type": "DOWNLOAD-ONLY",
                    "controller": entry.stage.upper(),
                    "status": "FAIL",
                    "error": str(exc),
                    "out_dir": "-",
                    "cycle_time": "N/A",
                    "metadata": {"test_result": entry.test_result, "stage": entry.stage},
                    "warnings": [],
                })
        return results

    keep_dir = (Path(_resolve_downloads_dir()) / host) if keep_raw_zip else None
    for entry_i, entry in enumerate(selected_entries):
        _emit({"phase": "fetch", "index": entry_i + 1, "total": len(selected_entries), "name": entry.name, "host": host})
        fetch_mode_str = "Full Archive (--keep-raw-zip)" if keep_raw_zip else "Selective Fast Fetch (chỉ tải file phân tích)"
        print(f"\n   {Color.BRIGHT_CYAN}⬇ Đang tải log '{entry.name}' [{fetch_mode_str}]...{Color.RESET}")
        tmp_dir = tempfile.mkdtemp(prefix="ja_mfg_remote_")
        try:
            local_log_path, saved_raw_path = service.fetch_selective_log_to_temp(
                entry,
                Path(tmp_dir),
                keep_raw_zip_dir=keep_dir,
                diagnose=diagnose,
            )
            if saved_raw_path is not None:
                print(f"   {Color.GREEN}💾 Đã lưu bản .zip gốc tại: {saved_raw_path}{Color.RESET}")

            target_sns_to_run = resolve_target_sns_for_entry(entry.name, sn_query, detect_fn)
            if not target_sns_to_run:
                target_sns_to_run = detect_fn(str(local_log_path)) or [Path(entry.name).stem or entry.name]
            ts_match = re.search(r"(\d{8}-\d{6})", entry.name)
            ts_suffix = f"_{ts_match.group(1)}" if (len(selected_entries) > 1 and entry_i > 0 and ts_match) else (
                f"_run{entry_i + 1}" if (len(selected_entries) > 1 and entry_i > 0) else ""
            )

            for t_sn in target_sns_to_run:
                eff_out_base = os.path.join(output_base, f"{t_sn}{ts_suffix}") if ts_suffix else output_base
                try:
                    res = extract_fn(str(local_log_path), t_sn, eff_out_base, quiet=False, diagnose=diagnose)
                    res["source_target"] = host
                    res["output_base"] = output_base
                    results.append(res)
                except Exception as exc:
                    print(f"   {Color.RED}✖ Lỗi khi trích xuất '{entry.name}' (SN {t_sn}): {exc}{Color.RESET}")
                    results.append({
                        "sn": t_sn,
                        "source_target": host,
                        "output_base": output_base,
                        "unit_type": "-",
                        "controller": "-",
                        "status": "FAIL",
                        "error": str(exc),
                        "out_dir": "-",
                        "cycle_time": "N/A",
                        "metadata": {},
                        "warnings": [],
                    })
        finally:
            shutil.rmtree(to_long_path(tmp_dir), ignore_errors=True)

    return results


def process_remote_extraction(
    raw_ip,
    raw_sn,
    output_base_raw=None,
    latest_n=None,
    max_days=None,
    remote_path=None,
    ssh_user=None,
    ssh_password=None,
    ssh_port=None,
    connection_mode=None,
    bridge_host=None,
    bridge_user=None,
    bridge_password=None,
    bridge_transport=None,
    keep_raw_zip=False,
    diagnose=False,
    interactive=False,
    export_csv=True,
    custom_csv_path=None,
    list_only=False,
    ssh_service=None,
    stages=None,
    status_filter=None,
    all_logs=False,
    download_only=False,
    fallback_if_no_match=None,
    recent_limit=None,
    *,
    read_input,
    show_summary,
):
    """Connect directly or via Indirect Bridge, search/filter matching runs, fetch & extract."""
    host = expand_ip(raw_ip, ip_prefix=m_config.DEFAULT_IP_PREFIX)
    station_info = get_station_line_info(host, ip_prefix=m_config.DEFAULT_IP_PREFIX)
    station_tag = f" [{station_info['line']} • .{station_info['octet']}]" if station_info else ""
    is_recent_mode = (recent_limit is not None) and (not str(raw_sn or "").strip())
    eff_recent_limit = clamp_recent_limit(recent_limit) if recent_limit is not None else DEFAULT_RECENT_SCAN_LIMIT
    if is_recent_mode:
        sn_list = [RECENT_SN_WILDCARD]
    else:
        sn_list = parse_sn_list(raw_sn)
        if not sn_list:
            raise ValueError("Danh sách Serial Number (SN) trống.")

    eff_stages, eff_status, eff_fallback = resolve_remote_filter_config(
        stages=stages,
        status_filter=status_filter,
        all_logs=all_logs,
        diagnose=diagnose,
        fallback_if_no_match=fallback_if_no_match,
    )
    stage_label = ", ".join(eff_stages) if eff_stages else "ALL"
    status_label = eff_status or "ALL"
    output_base = (
        output_base_raw
        if output_base_raw
        else (os.path.join(_resolve_downloads_dir(), host) if download_only else get_default_reports_dir())
    )
    dl_dir = Path(output_base_raw) if output_base_raw else (Path(_resolve_downloads_dir()) / host)
    port = int(ssh_port) if ssh_port else m_config.DEFAULT_SSH_PORT

    bridge_settings = build_bridge_settings(
        mode=connection_mode,
        transport=bridge_transport,
        host=bridge_host,
        username=bridge_user,
        password=bridge_password,
    )
    will_use_bridge = should_use_bridge(host, port, bridge_settings)
    route_desc = (
        f"Gián tiếp qua Bridge {bridge_settings.host} ({bridge_settings.transport})"
        if will_use_bridge
        else "Trực tiếp (Direct)"
    )

    print(f"\n{Color.BRIGHT_CYAN}🌐 [KẾT NỐI TRẠM TEST TỪ XA]{Color.RESET}")
    print(f"   ├─ {Color.GRAY}Máy đích (Target IP) :{Color.RESET} {Color.BOLD}{Color.WHITE}{host}:{port}{Color.RESET}{Color.BRIGHT_GREEN}{station_tag}{Color.RESET} (nhập: {raw_ip})")
    print(f"   ├─ {Color.GRAY}Phương thức kết nối  :{Color.RESET} {Color.BRIGHT_YELLOW}{route_desc}{Color.RESET}")
    print(f"   ├─ {Color.GRAY}Serial Number cần tìm:{Color.RESET} {Color.BOLD}{Color.CYAN}{', '.join(sn_list)}{Color.RESET}")
    print(f"   ├─ {Color.GRAY}Bộ lọc mặc định      :{Color.RESET} {Color.WHITE}Stage [{stage_label}] │ Trạng thái [{status_label}]{Color.RESET}")
    out_label = "Thư mục lưu file nén " if download_only else "Thư mục lưu báo cáo  "
    print(f"   └─ {Color.GRAY}{out_label}:{Color.RESET} {Color.WHITE}{str(dl_dir) if download_only else output_base}{Color.RESET}")

    owns_service = ssh_service is None
    service = ssh_service or m_remote_fetcher.SshLogService(
        host=host,
        username=ssh_user,
        password=ssh_password,
        port=port,
        timeout=m_config.SSH_CONNECT_TIMEOUT_SEC,
        bridge_settings=bridge_settings,
        show_progress=bool(sys.stdout.isatty()),
    )

    all_results: List[Dict] = []
    try:
        if owns_service or not getattr(service, "is_connected", False):
            print(f"\n   {Color.YELLOW}⏳ Đang thiết lập phiên SSH tới {host}...{Color.RESET}")
            service.connect()
            print(
                f"   {Color.BRIGHT_GREEN}✔ Đã kết nối thành công!{Color.RESET} "
                f"(OS: {Color.BOLD}{service.remote_os.upper()}{Color.RESET} │ User: {Color.CYAN}{service.username}{Color.RESET})"
            )
        else:
            print(
                f"\n   {Color.BRIGHT_GREEN}⚡ Tái sử dụng phiên SSH đang mở tới {host}!{Color.RESET} "
                f"(OS: {Color.BOLD}{service.remote_os.upper()}{Color.RESET} │ User: {Color.CYAN}{service.username}{Color.RESET})"
            )

        for sn_idx, sn_query in enumerate(sn_list, 1):
            if is_recent_mode:
                print(f"\n{Color.BRIGHT_CYAN}🔎 Đang quét {eff_recent_limit} log mới nhất trên {host}...{Color.RESET}")
                search_data = search_remote_recent_runs(
                    service,
                    remote_path,
                    recent_limit=eff_recent_limit,
                    max_days=max_days,
                    stages=eff_stages,
                    status_filter=eff_status,
                    fallback_if_no_match=eff_fallback,
                    allow_status_fallback=bool(interactive or list_only),
                )
            else:
                print(f"\n{Color.BRIGHT_CYAN}🔎 [{sn_idx}/{len(sn_list)}] Đang tìm log cho SN '{sn_query}' trên {host}...{Color.RESET}")
                search_data = search_remote_runs(
                    service,
                    [sn_query],
                    remote_path,
                    max_days=max_days,
                    latest_n=latest_n,
                    stages=eff_stages,
                    status_filter=eff_status,
                    fallback_if_no_match=eff_fallback,
                    allow_status_fallback=bool(interactive or list_only),
                )
            item = search_data["items"][0]
            found_in_path = item["found_in_path"]
            filter_res = item["filter_result"]
            filtered = filter_res.entries

            if not filtered:
                if filter_res.all_time_entries:
                    msg = (
                        f"Tìm thấy {len(filter_res.all_time_entries)} gói log cho '{sn_query}' trên {host} "
                        f"nhưng không có gói khớp bộ lọc (stage={stage_label}, status={status_label}). "
                        f"Dùng --all-logs hoặc --status all để xem/tải."
                    )
                else:
                    msg = f"Không tìm thấy log nào khớp với '{sn_query}' trên {host} (đã quét {found_in_path})"
                print(f"   {Color.RED}✖ {msg}{Color.RESET}")
                all_results.append({
                    "sn": sn_query,
                    "source_target": host,
                    "output_base": str(dl_dir) if download_only else output_base,
                    "unit_type": "-",
                    "controller": "-",
                    "status": "FAIL",
                    "error": msg,
                    "out_dir": "-",
                    "cycle_time": "N/A",
                    "metadata": {},
                    "warnings": [],
                })
                continue

            if filter_res.used_fallback and filter_res.fallback_reason:
                print(f"   {Color.BRIGHT_YELLOW}⚠ {filter_res.fallback_reason}{Color.RESET}")

            print(f"   {Color.GREEN}✔ Tìm thấy {len(filtered)} bộ log tại {found_in_path}:{Color.RESET}")
            for line in format_entries_table_colored(filtered).splitlines():
                print(f"   {line}")

            hidden_count = max(0, len(filter_res.all_time_entries) - len(filtered))
            if hidden_count > 0 and not filter_res.used_fallback:
                print(f"   {Color.GRAY}(Đã lọc ẩn {hidden_count} gói cũ/FAIL/khác công đoạn; gõ 'S' khi chọn hoặc dùng --all-logs để xem tất cả){Color.RESET}")

            if list_only:
                all_results.append({
                    "sn": sn_query,
                    "source_target": host,
                    "output_base": output_base,
                    "unit_type": "LIST-ONLY",
                    "controller": f"{len(filtered)} gói",
                    "status": "SUCCESS",
                    "error": "",
                    "out_dir": found_in_path,
                    "cycle_time": filtered[0].end_time_str,
                    "metadata": {"test_result": filtered[0].test_result},
                    "warnings": [],
                })
                continue

            auto_select = (
                (latest_n is not None)
                or (not interactive)
                or (not sys.stdin.isatty())
                or (len(filtered) == 1 and hidden_count == 0)
            )
            if auto_select:
                selected_entries = filtered if latest_n is not None else [filtered[0]]
                if len(filtered) > 1 and latest_n is None:
                    print(f"   {Color.BRIGHT_YELLOW}⚡ Tự động chọn bộ log mới nhất: {selected_entries[0].name}{Color.RESET}")
            else:
                active_entries = list(filtered)
                showing_all = hidden_count == 0
                while True:
                    show_hint = (
                        f", 'S' (xem tất cả {len(filter_res.all_time_entries)} gói)"
                        if not showing_all
                        else ""
                    )
                    sel_prompt = (
                        f"\n   {Color.CYAN}👉 Chọn STT cần trích xuất (VD: 1, 1-3), 'P' (chỉ PASS), 'F' (chỉ FAIL), "
                        f"'L' (mới nhất), 'A' (tất cả){show_hint}; Enter = [1] mới nhất: {Color.RESET}"
                    )
                    raw_sel = read_input(sel_prompt, default="1") or "1"
                    if raw_sel.strip().lower() in ("s", "show", "showall") and not showing_all:
                        active_entries = list(filter_res.all_time_entries)
                        showing_all = True
                        print(f"\n   {Color.BRIGHT_CYAN}📋 Hiển thị đầy đủ {len(active_entries)} gói log tìm được:{Color.RESET}")
                        for line in format_entries_table_colored(active_entries).splitlines():
                            print(f"   {line}")
                        continue
                    selected_entries = parse_selection(raw_sel, active_entries)
                    if selected_entries:
                        break
                    print(f"   {Color.YELLOW}⚠ Không có gói log nào khớp lựa chọn '{raw_sel.strip()}'. Vui lòng chọn lại.{Color.RESET}")

            all_results.extend(
                execute_remote_entries(
                    service,
                    host,
                    sn_query,
                    selected_entries,
                    output_base=output_base,
                    dl_dir=dl_dir,
                    keep_raw_zip=keep_raw_zip,
                    diagnose=diagnose,
                    download_only=download_only,
                )
            )
    finally:
        if owns_service:
            service.disconnect()

    if not list_only:
        try:
            max_hist = int(m_config.LOCAL_SETTINGS.get("ui", {}).get("max_recent_history", 5))
            hist_mgr = RecentHistoryManager(m_config.HISTORY_FILE, max_items=max_hist)
            default_hist_target = str(dl_dir) if download_only else output_base
            first_valid_out = (
                str(dl_dir)
                if download_only
                else next((r.get("out_dir") for r in all_results if r.get("out_dir") and r.get("out_dir") != "-"), default_hist_target)
            )
            hist_mgr.record_session([host], sn_list, last_target_path=first_valid_out)
        except Exception:
            pass

    if export_csv and all_results and not list_only:
        show_summary(all_results)
        if download_only:
            retry_path = export_retry_csv(all_results, dl_dir)
        else:
            csv_target = custom_csv_path if custom_csv_path else os.path.join(output_base, "Cycle_Time_Summary.csv")
            export_cycle_time_summary_csv(all_results, csv_target)
            retry_path = export_retry_csv(all_results, output_base)
        if retry_path:
            print(f"   {Color.YELLOW}📋 Đã xuất danh sách lỗi để chạy lại tại: {from_long_path(str(retry_path))}{Color.RESET}")

    return all_results
