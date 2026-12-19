# -*- coding: utf-8 -*-
"""CLI presentation & Phase 2 workflow wrapper over pure module.fleet_engine (re-exports engine APIs)."""

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Type

from . import config
from .bridge import build_bridge_settings
from .console_style import Color
from .fleet_engine import (
    FilteredFleetResult,
    FleetLogHit,
    FleetScanSummary,
    _collect_line_ips,
    _expand_ip_range_token,
    _make_host_badge,
    _resolve_fleet_bridge_mode,
    _short_line_code,
    apply_smart_fleet_filter,
    is_transient_bridge_error,
    resolve_fleet_target_ips,
    scan_fleet_for_sns,
)
from .log_finder import (
    RemoteLogEntry,
    _TableColor,
    _build_border,
    _build_row,
    _display_width,
    _stage_color,
    _truncate_display,
    _wrap_display,
    format_stage_label,
    normalize_stage_filter,
    normalize_status_filter,
    parse_selection,
    parse_sn_list,
)
from .log_io import from_long_path, get_default_downloads_dir, get_default_reports_dir, to_long_path
from .remote_fetcher import SshLogService
from .reporting import export_cycle_time_summary_csv
from .smart_actions import RecentHistoryManager, export_retry_csv

_FLEET_COLUMNS = [
    ("STT", 3),
    ("Trạm", 8),
    ("Công đoạn", 9),
    ("Kết quả", 7),
    ("Kết thúc (Đẩy MES)", 19),
    ("Tên gói log", 64),
]


def format_fleet_hits_table_colored(hits: Sequence[FleetLogHit]) -> str:
    """Bảng box-drawing 6 cột gom kết quả đa trạm (STT | Trạm | Công đoạn | Kết quả | MES | Tên)."""
    if not hits:
        return f"{_TableColor.BRIGHT_YELLOW}(Không tìm thấy mục nào khớp điều kiện){_TableColor.RESET}"

    min_name_col = _display_width(_FLEET_COLUMNS[5][0])
    max_entry_name = max((_display_width(h.name) for h in hits), default=min_name_col)
    name_col_width = max(min_name_col, min(max_entry_name, 76))

    fixed_columns = list(_FLEET_COLUMNS[:5])
    fixed_columns[0] = ("STT", max(3, len(str(len(hits)))))
    fixed_columns[1] = ("Trạm", max(8, max(_display_width(h.host_badge) for h in hits)))
    fixed_cols_width = sum(w for _, w in fixed_columns) + 19
    name_title = _FLEET_COLUMNS[5][0]

    if sys.stdout.isatty():
        term_cols = shutil.get_terminal_size((140, 30)).columns
        available_width = max(2, term_cols - 1)
        avail_for_name = available_width - fixed_cols_width
        if avail_for_name < min_name_col:
            lines: List[str] = []
            for idx, h in enumerate(hits, start=1):
                st_lbl = format_stage_label(h.stage)
                for text in (
                    f"{idx}. [{h.host_badge} | {st_lbl} | {h.test_result or '-'}] {h.name}",
                    f"Kết thúc: {h.end_time_str}",
                ):
                    lines.extend(_wrap_display(text, available_width))
                lines.append("")
            return "\n".join(lines).rstrip()
        name_col_width = min(name_col_width, avail_for_name)

    columns = fixed_columns + [(name_title, name_col_width)]
    widths = [w for _, w in columns]
    lines = [
        _build_border(widths, "┌", "┬", "┐"),
        _build_row([(t, w) for t, w in columns], colors=[_TableColor.BOLD] * len(columns)),
        _build_border(widths, "├", "┼", "┤"),
    ]

    for idx, h in enumerate(hits, start=1):
        st_raw = format_stage_label(h.stage)
        st_col = _stage_color(h.stage)
        res_upper = (h.test_result or "-").strip().upper()
        if res_upper == "PASS":
            res_raw, res_col = " PASS", f"{_TableColor.BOLD}{_TableColor.BRIGHT_GREEN}"
        elif res_upper == "FAIL":
            res_raw, res_col = " FAIL", f"{_TableColor.BOLD}{_TableColor.BRIGHT_RED}"
        elif res_upper == "RUN":
            res_raw, res_col = " RUN", f"{_TableColor.BOLD}{_TableColor.BRIGHT_YELLOW}"
        else:
            res_raw, res_col = "  -", _TableColor.GRAY
        name_col = f"{_TableColor.BOLD}{_TableColor.BRIGHT_CYAN}" if h.entry_type == "dir" else f"{_TableColor.BOLD}{_TableColor.WHITE}"
        name_raw = _truncate_display(h.name, name_col_width, keep_tail=True)

        lines.append(
            _build_row(
                [
                    (str(idx), widths[0]),
                    (h.host_badge, widths[1]),
                    (st_raw, widths[2]),
                    (res_raw, widths[3]),
                    (h.end_time_str, widths[4]),
                    (name_raw, widths[5]),
                ],
                colors=[None, _TableColor.BRIGHT_CYAN, st_col, res_col, _TableColor.BRIGHT_YELLOW, name_col],
            )
        )

    lines.append(_build_border(widths, "└", "┴", "┘"))
    return "\n".join(lines)


def _select_fleet_hits_via_prompt(raw_sel: str, active_hits: List[FleetLogHit]) -> List[FleetLogHit]:
    proxy_entries = [
        RemoteLogEntry(h.name, str(i), h.mtime_epoch, h.entry_type, h.test_result, h.entry.start_time_epoch)
        for i, h in enumerate(active_hits)
    ]
    picked = parse_selection(raw_sel, proxy_entries)
    return [active_hits[int(p.remote_path)] for p in picked]


def execute_fleet_hits(
    selected_hits: Sequence[FleetLogHit],
    sn_query: str,
    *,
    output_base_raw=None,
    bridge_settings=None,
    ssh_user=None,
    ssh_password=None,
    ssh_port=None,
    keep_raw_zip: bool = False,
    diagnose: bool = False,
    download_only: bool = False,
    ssh_service_cls: Type[SshLogService] = SshLogService,
    active_services: Optional[Dict[str, SshLogService]] = None,
    on_progress: Optional[Callable[[Dict], None]] = None,
) -> List[Dict]:
    """Phase 2 (pure, no interactive prompts): download/extract selected fleet hits."""
    from .extraction_workflows import detect_sns_from_folder, process_single_extraction

    output_base = output_base_raw if output_base_raw else get_default_reports_dir()
    port = int(ssh_port) if ssh_port else config.DEFAULT_SSH_PORT
    owns_services = active_services is None
    services = active_services if active_services is not None else {}
    results: List[Dict] = []

    def _get_service(host_ip: str) -> SshLogService:
        svc = services.get(host_ip)
        if svc is None or not getattr(svc, "is_connected", False):
            svc = ssh_service_cls(
                host=host_ip,
                username=ssh_user,
                password=ssh_password,
                port=port,
                timeout=config.SSH_CONNECT_TIMEOUT_SEC,
                bridge_settings=bridge_settings,
                show_progress=bool(sys.stdout.isatty()),
            )
            svc.connect()
            services[host_ip] = svc
        return svc

    try:
        for hit_i, hit in enumerate(selected_hits):
            if on_progress is not None:
                try:
                    on_progress({"phase": "fetch", "index": hit_i + 1, "total": len(selected_hits), "ip": hit.ip, "name": hit.name})
                except Exception:
                    pass
            try:
                svc = _get_service(hit.ip)
            except Exception as exc:
                print(f"   {Color.RED}✖ Không kết nối được trạm {hit.ip}: {exc}{Color.RESET}")
                results.append({
                    "sn": sn_query,
                    "source_target": hit.ip,
                    "output_base": output_base,
                    "unit_type": "DOWNLOAD-ONLY" if download_only else "-",
                    "controller": hit.stage.upper(),
                    "status": "FAIL",
                    "error": str(exc),
                    "out_dir": "-",
                    "cycle_time": "N/A",
                    "metadata": {},
                    "warnings": [],
                })
                continue

            if download_only:
                dl_dir = Path(output_base_raw) if output_base_raw else (Path(get_default_downloads_dir()) / hit.ip)
                print(f"\n   {Color.BRIGHT_CYAN}⬇ [{hit.host_badge}] Đang tải full log '{hit.name}'...{Color.RESET}")
                try:
                    saved = svc.download_entry(hit.entry, dl_dir, selective=False)
                    print(f"   {Color.GREEN}💾 Đã tải về tại: {saved}{Color.RESET}")
                    results.append({
                        "sn": sn_query.upper(),
                        "source_target": hit.ip,
                        "output_base": str(dl_dir),
                        "unit_type": "DOWNLOAD-ONLY",
                        "controller": hit.stage.upper(),
                        "status": "SUCCESS",
                        "error": "",
                        "out_dir": str(saved),
                        "cycle_time": hit.end_time_str,
                        "metadata": {"test_result": hit.test_result, "stage": hit.stage},
                        "warnings": [],
                    })
                except Exception as exc:
                    print(f"   {Color.RED}✖ Lỗi tải '{hit.name}': {exc}{Color.RESET}")
                    results.append({
                        "sn": sn_query.upper(),
                        "source_target": hit.ip,
                        "output_base": str(dl_dir),
                        "unit_type": "DOWNLOAD-ONLY",
                        "controller": hit.stage.upper(),
                        "status": "FAIL",
                        "error": str(exc),
                        "out_dir": "-",
                        "cycle_time": "N/A",
                        "metadata": {},
                        "warnings": [],
                    })
                continue

            keep_dir = (Path(get_default_downloads_dir()) / hit.ip) if keep_raw_zip else None
            tmp_dir = tempfile.mkdtemp(prefix="ja_mfg_fleet_")
            try:
                print(f"\n   {Color.BRIGHT_CYAN}⬇ [{hit.host_badge}] Đang tải log '{hit.name}'...{Color.RESET}")
                local_path, saved_raw = svc.fetch_selective_log_to_temp(
                    hit.entry, Path(tmp_dir), keep_raw_zip_dir=keep_dir, diagnose=diagnose
                )
                if saved_raw is not None:
                    print(f"   {Color.GREEN}💾 Đã lưu bản .zip gốc tại: {saved_raw}{Color.RESET}")

                detected_sns = detect_sns_from_folder(hit.name)
                q_up = sn_query.upper()
                target_sns = [s for s in detected_sns if q_up == s.upper() or q_up in s.upper()]
                if not target_sns:
                    target_sns = [detected_sns[0]] if len(detected_sns) == 1 else (
                        list(detected_sns) if detected_sns and not q_up.startswith(("SAF", "SGF", "FVB", "PM")) else [q_up]
                    )

                ts_match = re.search(r"(\d{8}-\d{6})", hit.name)
                ts_suffix = f"_{ts_match.group(1)}" if (len(selected_hits) > 1 and hit_i > 0 and ts_match) else (
                    f"_run{hit_i + 1}" if (len(selected_hits) > 1 and hit_i > 0) else ""
                )
                for t_sn in target_sns:
                    eff_out = os.path.join(output_base, f"{t_sn}{ts_suffix}") if ts_suffix else output_base
                    try:
                        res = process_single_extraction(str(local_path), t_sn, eff_out, quiet=False, diagnose=diagnose)
                        res["source_target"] = hit.ip
                        res["output_base"] = output_base
                        results.append(res)
                    except Exception as exc:
                        print(f"   {Color.RED}✖ Lỗi trích xuất '{hit.name}' (SN {t_sn}): {exc}{Color.RESET}")
                        results.append({
                            "sn": t_sn,
                            "source_target": hit.ip,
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
    finally:
        if owns_services:
            for svc in services.values():
                try:
                    svc.disconnect()
                except Exception:
                    pass

    return results


def process_fleet_extraction(
    raw_scope: Optional[str],
    raw_sn: str,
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
    stages=None,
    status_filter=None,
    all_logs=False,
    download_only=False,
    scan_timeout=None,
    max_workers=None,
    ssh_service_cls: Type[SshLogService] = SshLogService,
    *,
    read_input,
    show_summary,
) -> List[Dict]:
    """Điều phối Pha 1 quét đa trạm tìm SN & Pha 2 tải chọn lọc / trích báo cáo."""
    target_ips, scope_desc = resolve_fleet_target_ips(raw_scope, ip_prefix=config.DEFAULT_IP_PREFIX)
    sn_list = parse_sn_list(raw_sn)
    if not sn_list:
        raise ValueError("Danh sách Serial Number (SN) trống.")

    cfg_filter = config.LOCAL_SETTINGS.get("log_filter", {})
    if all_logs:
        eff_stages, eff_status, eff_fallback = None, None, False
    else:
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
        eff_fallback = False if explicit_filter else bool(cfg_filter.get("fallback_if_no_match", True))

    stage_label = ", ".join(eff_stages) if eff_stages else "ALL"
    status_label = eff_status or "ALL"
    output_base = output_base_raw if output_base_raw else get_default_reports_dir()

    bridge_settings = build_bridge_settings(
        mode=connection_mode,
        transport=bridge_transport,
        host=bridge_host,
        username=bridge_user,
        password=bridge_password,
    )

    print(f"\n{Color.BRIGHT_CYAN}🛰 [QUÉT ĐA TRẠM TÌM LOG KHÔNG CẦN NHỚ IP]{Color.RESET}")
    print(f"   ├─ {Color.GRAY}Phạm vi quét    :{Color.RESET} {Color.WHITE}{scope_desc}{Color.RESET}")
    print(f"   ├─ {Color.GRAY}Serial Number   :{Color.RESET} {Color.BOLD}{Color.CYAN}{', '.join(sn_list)}{Color.RESET}")
    print(f"   └─ {Color.GRAY}Bộ lọc mặc định :{Color.RESET} {Color.WHITE}Stage [{stage_label}] │ Trạng thái [{status_label}]{Color.RESET}")

    summary = scan_fleet_for_sns(
        target_ips,
        sn_list,
        bridge_settings=bridge_settings,
        ssh_user=ssh_user,
        ssh_password=ssh_password,
        ssh_port=ssh_port,
        remote_path=remote_path,
        scan_timeout=scan_timeout,
        max_workers=max_workers,
        ssh_service_cls=ssh_service_cls,
    )
    print(
        f"   {Color.GREEN}✔ Hoàn tất quét {len(summary.target_ips)} trạm trong {summary.elapsed_sec:.1f}s{Color.RESET} "
        f"(khớp: {len(summary.matched_hosts)} │ trống: {len(summary.empty_hosts)} │ không phản hồi: {len(summary.unreachable_hosts)})"
    )

    all_results: List[Dict] = []
    active_services: Dict[str, SshLogService] = {}
    try:
        for sn_query in sn_list:
            sn_hits = [h for h in summary.raw_hits if h.sn.upper() == sn_query.upper()]
            f_res = apply_smart_fleet_filter(
                sn_hits,
                max_days=max_days,
                latest_n=latest_n,
                stages=eff_stages,
                status_filter=eff_status,
                fallback_if_no_match=eff_fallback,
                allow_status_fallback=bool(interactive or list_only),
            )
            filtered = f_res.hits
            if not filtered:
                if f_res.all_time_hits:
                    msg = (
                        f"Tìm thấy {len(f_res.all_time_hits)} gói cho '{sn_query}' nhưng không có gói khớp "
                        f"(stage={stage_label}, status={status_label}). Dùng --all-logs hoặc --status all."
                    )
                else:
                    msg = f"Không tìm thấy log cho '{sn_query}' trên {len(summary.target_ips)} trạm đã quét."
                print(f"\n   {Color.RED}✖ {msg}{Color.RESET}")
                all_results.append({
                    "sn": sn_query,
                    "source_target": scope_desc,
                    "output_base": output_base,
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

            print(f"\n{Color.BRIGHT_CYAN}🔎 Kết quả đa trạm cho SN '{sn_query}' ({len(filtered)} gói):{Color.RESET}")
            if f_res.used_fallback and f_res.fallback_reason:
                print(f"   {Color.BRIGHT_YELLOW}⚠ {f_res.fallback_reason}{Color.RESET}")
            for line in format_fleet_hits_table_colored(filtered).splitlines():
                print(f"   {line}")

            hidden_cnt = max(0, len(f_res.all_time_hits) - len(filtered))
            if hidden_cnt > 0 and not f_res.used_fallback:
                print(f"   {Color.GRAY}(Đã lọc ẩn {hidden_cnt} gói cũ/FAIL/khác công đoạn; gõ 'S' khi chọn hoặc dùng --all-logs){Color.RESET}")

            if list_only:
                top = filtered[0]
                all_results.append({
                    "sn": sn_query,
                    "source_target": top.ip,
                    "output_base": output_base,
                    "unit_type": "LIST-ONLY",
                    "controller": f"{len(filtered)} gói",
                    "status": "SUCCESS",
                    "error": "",
                    "out_dir": f"{top.host_badge}: {top.found_remote_path}",
                    "cycle_time": top.end_time_str,
                    "metadata": {"test_result": top.test_result, "stage": top.stage},
                    "warnings": [],
                })
                continue

            auto_select = (
                (latest_n is not None)
                or (not interactive)
                or (not sys.stdin.isatty())
                or (len(filtered) == 1 and hidden_cnt == 0)
            )
            if auto_select:
                selected_hits = filtered if latest_n is not None else [filtered[0]]
                if len(filtered) > 1 and latest_n is None:
                    print(f"   {Color.BRIGHT_YELLOW}⚡ Tự động chọn gói mới nhất: [{selected_hits[0].host_badge}] {selected_hits[0].name}{Color.RESET}")
            else:
                active_hits = list(filtered)
                showing_all = hidden_cnt == 0
                while True:
                    show_hint = f", 'S' (xem tất cả {len(f_res.all_time_hits)} gói)" if not showing_all else ""
                    prompt = (
                        f"\n   {Color.CYAN}👉 Chọn STT cần xử lý (VD: 1, 1-3), 'P' (PASS), 'F' (FAIL), "
                        f"'L' (mới nhất), 'A' (tất cả){show_hint}; Enter = [1]: {Color.RESET}"
                    )
                    raw_sel = read_input(prompt, default="1") or "1"
                    if raw_sel.strip().lower() in ("s", "show", "showall") and not showing_all:
                        active_hits = list(f_res.all_time_hits)
                        showing_all = True
                        print(f"\n   {Color.BRIGHT_CYAN}📋 Hiển thị đầy đủ {len(active_hits)} gói log tìm được:{Color.RESET}")
                        for line in format_fleet_hits_table_colored(active_hits).splitlines():
                            print(f"   {line}")
                        continue
                    selected_hits = _select_fleet_hits_via_prompt(raw_sel, active_hits)
                    if selected_hits:
                        break
                    print(f"   {Color.YELLOW}⚠ Không có gói log nào khớp '{raw_sel.strip()}'. Vui lòng chọn lại.{Color.RESET}")

            all_results.extend(
                execute_fleet_hits(
                    selected_hits,
                    sn_query,
                    output_base_raw=output_base_raw,
                    bridge_settings=bridge_settings,
                    ssh_user=ssh_user,
                    ssh_password=ssh_password,
                    ssh_port=ssh_port,
                    keep_raw_zip=keep_raw_zip,
                    diagnose=diagnose,
                    download_only=download_only,
                    ssh_service_cls=ssh_service_cls,
                    active_services=active_services,
                )
            )
    finally:
        for svc in active_services.values():
            try:
                svc.disconnect()
            except Exception:
                pass

    if not list_only and all_results:
        try:
            max_hist = int(config.LOCAL_SETTINGS.get("ui", {}).get("max_recent_history", 5))
            hist_mgr = RecentHistoryManager(config.HISTORY_FILE, max_items=max_hist)
            used_ips = list(dict.fromkeys(r["source_target"] for r in all_results if r.get("source_target") and r.get("source_target") != scope_desc))
            hist_target = next((r.get("out_dir") for r in all_results if r.get("out_dir") and r.get("out_dir") != "-"), output_base)
            hist_mgr.record_session(used_ips or [], sn_list, last_target_path=hist_target)
        except Exception:
            pass

    if export_csv and all_results and not list_only:
        show_summary(all_results)
        export_base = (output_base_raw or get_default_downloads_dir()) if download_only else output_base
        if not download_only:
            csv_target = custom_csv_path if custom_csv_path else os.path.join(output_base, "Cycle_Time_Summary.csv")
            export_cycle_time_summary_csv(all_results, csv_target)
        retry_path = export_retry_csv(all_results, export_base)
        if retry_path:
            print(f"   {Color.YELLOW}📋 Đã xuất danh sách lỗi để chạy lại tại: {from_long_path(str(retry_path))}{Color.RESET}")

    return all_results
