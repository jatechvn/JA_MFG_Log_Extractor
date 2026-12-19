# -*- coding: utf-8 -*-
"""Quét đa trạm 2 pha (Line 1–3) tìm SN không cần nhớ IP, dùng chung BridgeSessionPool & lọc Gói A.

- Pha 1 (Parallel Discovery): Kiểm tra route bridge đúng 1 lần trên máy mẫu, dùng chung
  `BridgeSessionPool` (<= 4 kênh/kết nối SSH) quét song song với `scan_timeout` ngắn (5s).
- Pha 1b (Transient Recovery): Tự động quét bù tuần tự các máy gặp lỗi kênh Jump Host thoáng qua.
- Pha 2 (Unified Filter & Fetch): Gom toàn bộ kết quả tìm được vào 1 bảng 6 cột (có cột Trạm +
  Công đoạn + PASS/FAIL), áp dụng cùng quy tắc lọc mặc định Gói A (`rbod_fin2`/`jbod_cto` + `PASS`
  + mới nhất) và chỉ tải/trích từ trạm được chọn.
"""
import math
import os
import re
import shutil
import socket
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Type

import paramiko

from . import config
from .bridge import BridgeSessionPool, BridgeSettings, build_bridge_settings, should_use_bridge
from .console_style import Color
from .exceptions import RemoteCommandError, SshConnectionError
from .ip_utils import DEFAULT_STATION_OCTET3, STATION_LINES, expand_ip, get_station_line_info
from .log_finder import (
    RemoteLogEntry,
    _TableColor,
    _build_border,
    _build_row,
    _display_width,
    _stage_color,
    _truncate_display,
    _wrap_display,
    apply_smart_log_filter,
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


@dataclass(frozen=True)
class FleetLogHit:
    """Một gói log tìm thấy trên một trạm test cụ thể trong phạm vi quét đa trạm."""

    ip: str
    line_label: str
    host_badge: str
    sn: str
    found_remote_path: str
    entry: RemoteLogEntry

    @property
    def name(self) -> str:
        return self.entry.name

    @property
    def remote_path(self) -> str:
        return self.entry.remote_path

    @property
    def mtime_epoch(self) -> float:
        return self.entry.mtime_epoch

    @property
    def entry_type(self) -> str:
        return self.entry.entry_type

    @property
    def test_result(self) -> str:
        return self.entry.test_result

    @property
    def stage(self) -> str:
        return self.entry.stage

    @property
    def start_time_str(self) -> str:
        return self.entry.start_time_str

    @property
    def end_time_str(self) -> str:
        return self.entry.end_time_str

    @property
    def mtime_str(self) -> str:
        return self.entry.mtime_str


@dataclass
class FleetScanSummary:
    """Tổng hợp kết quả Pha 1 sau khi quét song song tập trạm test."""

    target_ips: List[str]
    sn_list: List[str]
    raw_hits: List[FleetLogHit]
    matched_hosts: List[str]
    empty_hosts: List[str]
    unreachable_hosts: Dict[str, str]
    used_bridge: bool
    elapsed_sec: float


@dataclass(frozen=True)
class FilteredFleetResult:
    hits: List[FleetLogHit]
    all_time_hits: List[FleetLogHit]
    applied_stages: Optional[Tuple[str, ...]]
    applied_status: Optional[str]
    used_fallback: bool = False
    fallback_reason: str = ""


def _short_line_code(line_label: str) -> str:
    m = re.search(r"(\d+)", line_label or "")
    return f"L{m.group(1)}" if m else "IP"


def _make_host_badge(ip: str, line_label: str) -> str:
    oct4 = ip.rsplit(".", 1)[-1] if "." in ip else ip
    code = _short_line_code(line_label)
    return f"{code} .{oct4}"


def _collect_line_ips(line_name: str, ip_prefix: str, include_inactive: bool = False) -> List[str]:
    ips: List[str] = []
    for line_info in STATION_LINES:
        if line_info["name"].lower() != line_name.lower():
            continue
        for pair in line_info["rows"]:
            for oct4, style in pair:
                if include_inactive or style != "dim":
                    ips.append(f"{ip_prefix}.{DEFAULT_STATION_OCTET3}.{oct4}")
    return ips


def _expand_ip_range_token(token: str, ip_prefix: str) -> List[str]:
    left_raw, right_raw = [p.strip() for p in token.split("-", 1)]
    if not left_raw or not right_raw:
        raise ValueError(f"Dải IP không hợp lệ: '{token}'")

    left_ip = expand_ip(left_raw, ip_prefix=ip_prefix)
    # Support shorthand right bound like "116.172-195" or "172.19.116.172-195"
    if right_raw.lstrip(".").isdigit() and len(right_raw.lstrip(".")) <= 3:
        prefix3 = left_ip.rsplit(".", 1)[0]
        right_oct = int(right_raw.lstrip("."))
        if not (1 <= right_oct <= 254):
            raise ValueError(f"Dải IP vượt giới hạn 1..254: '{token}'")
        right_ip = f"{prefix3}.{right_oct}"
    else:
        right_ip = expand_ip(right_raw, ip_prefix=ip_prefix)

    l_parts = [int(p) for p in left_ip.split(".")]
    r_parts = [int(p) for p in right_ip.split(".")]
    if l_parts[:3] != r_parts[:3]:
        raise ValueError(f"Dải IP phải cùng /24 subnet: '{token}'")
    start_o, end_o = l_parts[3], r_parts[3]
    if start_o > end_o:
        start_o, end_o = end_o, start_o
    base = ".".join(str(p) for p in l_parts[:3])
    return [f"{base}.{o}" for o in range(start_o, end_o + 1)]


def resolve_fleet_target_ips(
    raw_scope: Optional[str], ip_prefix: Optional[str] = None
) -> Tuple[List[str], str]:
    """Phân giải phạm vi quét đa trạm thành danh sách IPv4 không trùng lặp + nhãn mô tả."""
    if ip_prefix is None:
        ip_prefix = config.DEFAULT_IP_PREFIX

    cleaned = (raw_scope or "").strip()
    low = cleaned.lower()
    if not cleaned or low in ("all", "lines", "line1-3", "l1-3"):
        ips = (
            _collect_line_ips("Line 3", ip_prefix)
            + _collect_line_ips("Line 2", ip_prefix)
            + _collect_line_ips("Line 1", ip_prefix)
        )
        return list(dict.fromkeys(ips)), f"Line 1–3 ({len(ips)} trạm active)"

    if low in ("all-stations", "all60"):
        ips = (
            _collect_line_ips("Line 3", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 2", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 1", ip_prefix, include_inactive=True)
        )
        return list(dict.fromkeys(ips)), f"Line 1–3 tất cả ({len(ips)} trạm)"

    ips: List[str] = []
    tokens = [t.strip() for t in re.split(r"[,;]+", cleaned) if t.strip()]
    if not tokens:
        raise ValueError("Phạm vi quét đa trạm trống.")

    for tok in tokens:
        tok_low = tok.lower()
        if tok_low in ("line1", "l1"):
            ips.extend(_collect_line_ips("Line 1", ip_prefix))
        elif tok_low in ("line2", "l2"):
            ips.extend(_collect_line_ips("Line 2", ip_prefix))
        elif tok_low in ("line3", "l3"):
            ips.extend(_collect_line_ips("Line 3", ip_prefix))
        elif "-" in tok:
            ips.extend(_expand_ip_range_token(tok, ip_prefix))
        else:
            ips.append(expand_ip(tok, ip_prefix=ip_prefix))

    unique_ips = list(dict.fromkeys(ips))
    if not unique_ips:
        raise ValueError(f"Không có địa chỉ IP nào khớp phạm vi '{raw_scope}'.")
    return unique_ips, f"{cleaned} ({len(unique_ips)} trạm)"


def is_transient_bridge_error(err_msg: str) -> bool:
    """Nhận diện lỗi kênh Jump Host thoáng qua để tự động quét bù tuần tự."""
    msg = (err_msg or "").strip().lower()
    if not msg:
        return True
    non_transient = (
        "sai tài khoản",
        "connect failed",
        "connection refused",
        "no route to host",
        "host unreachable",
        "timeout opening channel",
        "host powered off",
    )
    if any(m in msg for m in non_transient):
        return False
    transient = (
        "eoferror",
        "eof",
        "error reading ssh protocol banner",
        "administratively prohibited",
        "ssh session not active",
        "no existing session",
        "socket is closed",
        "10054",
        "reset by peer",
        "connection reset",
        "broken pipe",
        "exit=-1",
        "bridgesessionpool",
    )
    if any(m in msg for m in transient):
        return True
    return "timed out" in msg and "banner" in msg


def _resolve_fleet_bridge_mode(
    target_ips: Sequence[str],
    port: int,
    bridge_settings: Optional[BridgeSettings],
) -> bool:
    """Kiểm tra route trực tiếp/bridge đúng 1 lần trên máy mẫu thay vì N x 2s."""
    if bridge_settings is None or not target_ips:
        return False
    if bridge_settings.mode == "bridge":
        return True
    if bridge_settings.mode == "direct":
        return False
    sample_ip = target_ips[0]
    for cand in target_ips:
        info = get_station_line_info(cand, ip_prefix=config.DEFAULT_IP_PREFIX)
        if info and info.get("line") in ("Line 1", "Line 2", "Line 3"):
            sample_ip = cand
            break
    return should_use_bridge(sample_ip, port, bridge_settings)


def scan_fleet_for_sns(
    target_ips: Sequence[str],
    sn_list: Sequence[str],
    *,
    bridge_settings: Optional[BridgeSettings] = None,
    ssh_user: Optional[str] = None,
    ssh_password: Optional[str] = None,
    ssh_port: Optional[int] = None,
    remote_path: Optional[str] = None,
    scan_timeout: Optional[int] = None,
    max_workers: Optional[int] = None,
    ssh_service_cls: Type[SshLogService] = SshLogService,
    show_progress: bool = True,
) -> FleetScanSummary:
    """Pha 1: Quét song song tập trạm test để tìm mọi gói log khớp `sn_list`."""
    start_ts = time.time()
    unique_ips = list(dict.fromkeys(expand_ip(ip, ip_prefix=config.DEFAULT_IP_PREFIX) for ip in target_ips if ip))
    port = int(ssh_port) if ssh_port else config.DEFAULT_SSH_PORT
    eff_timeout = int(scan_timeout) if scan_timeout else config.SSH_SCAN_TIMEOUT_SEC
    use_bridge = _resolve_fleet_bridge_mode(unique_ips, port, bridge_settings)

    if max_workers and int(max_workers) > 0:
        eff_workers = min(int(max_workers), max(1, len(unique_ips)))
    else:
        default_w = config.DEFAULT_BRIDGE_FLEET_WORKERS if use_bridge else config.DEFAULT_FLEET_WORKERS
        eff_workers = min(default_w, max(1, len(unique_ips)))

    pool: Optional[BridgeSessionPool] = None
    worker_bridge_settings = bridge_settings
    if use_bridge and bridge_settings is not None:
        bridge_settings.resolve_password()
        max_conns = max(1, min(3, math.ceil(eff_workers / config.MAX_BRIDGE_CHANNELS_PER_CONN)))
        pool = BridgeSessionPool(
            bridge_settings,
            max_channels_per_conn=config.MAX_BRIDGE_CHANNELS_PER_CONN,
            max_conns=max_conns,
        )
    elif bridge_settings is not None:
        worker_bridge_settings = replace(bridge_settings, mode="direct")

    def _scan_host(
        ip: str,
        active_pool: Optional[BridgeSessionPool],
        active_timeout: int,
    ) -> Tuple[str, List[FleetLogHit], Optional[str]]:
        svc_kwargs = dict(
            host=ip,
            username=ssh_user,
            password=ssh_password,
            port=port,
            timeout=active_timeout,
            bridge_settings=worker_bridge_settings,
            show_progress=False,
        )
        if active_pool is not None:
            svc_kwargs["bridge_pool"] = active_pool
        svc = ssh_service_cls(**svc_kwargs)
        try:
            svc.connect()
        except SshConnectionError as exc:
            return ip, [], str(exc)

        hits: List[FleetLogHit] = []
        info = get_station_line_info(ip, ip_prefix=config.DEFAULT_IP_PREFIX)
        line_lbl = info["line"] if info else "-"
        badge = _make_host_badge(ip, line_lbl)
        try:
            for sn in sn_list:
                try:
                    entries, found_path = svc.find_matching_entries(remote_path, sn)
                except RemoteCommandError as exc:
                    if "exit=-1" in str(exc).lower():
                        return ip, [], f"Mất kết nối khi quét log (exit=-1): {exc}"
                    continue
                except (paramiko.SSHException, socket.timeout, socket.error, OSError, EOFError) as exc:
                    return ip, [], f"Mất kết nối khi quét log: {str(exc).strip() or type(exc).__name__}"
                for entry in entries:
                    hits.append(
                        FleetLogHit(
                            ip=ip,
                            line_label=line_lbl,
                            host_badge=badge,
                            sn=sn,
                            found_remote_path=found_path,
                            entry=entry,
                        )
                    )
            return ip, hits, None
        finally:
            svc.disconnect()

    per_host: Dict[str, Tuple[List[FleetLogHit], Optional[str]]] = {}
    scanned = 0
    matched_cnt = 0
    try:
        with ThreadPoolExecutor(max_workers=eff_workers) as executor:
            fut_map = {executor.submit(_scan_host, ip, pool, eff_timeout): ip for ip in unique_ips}
            for fut in as_completed(fut_map):
                ip = fut_map[fut]
                try:
                    _, hits, err = fut.result()
                except Exception as exc:
                    hits, err = [], str(exc)
                per_host[ip] = (hits, err)
                scanned += 1
                if err is None and hits:
                    matched_cnt += 1
                if show_progress and sys.stdout.isatty():
                    sys.stdout.write(
                        f"\r   -> Đã quét {scanned}/{len(unique_ips)} trạm (tìm thấy trên {matched_cnt} trạm)..."
                    )
                    sys.stdout.flush()
    finally:
        if show_progress and sys.stdout.isatty():
            sys.stdout.write("\n")
            sys.stdout.flush()
        if pool is not None:
            pool.close()

    # Pha 1b: Tự động quét bù tuần tự các máy lỗi kênh Jump Host thoáng qua
    retry_ips = (
        [ip for ip in unique_ips if per_host.get(ip, ([], None))[1] is not None and is_transient_bridge_error(per_host[ip][1] or "")]
        if use_bridge
        else []
    )
    if retry_ips:
        recovery_pool = (
            BridgeSessionPool(bridge_settings, max_channels_per_conn=1, max_conns=1)
            if bridge_settings is not None
            else None
        )
        try:
            for ip in retry_ips:
                _, h_res, e_res = _scan_host(ip, recovery_pool, max(eff_timeout, 8))
                per_host[ip] = (h_res, e_res)
        finally:
            if recovery_pool is not None:
                recovery_pool.close()

    raw_hits: List[FleetLogHit] = []
    matched_hosts: List[str] = []
    empty_hosts: List[str] = []
    unreachable_hosts: Dict[str, str] = {}
    for ip in unique_ips:
        hits, err = per_host.get(ip, ([], "Chưa quét"))
        if err is not None:
            unreachable_hosts[ip] = err
        elif hits:
            matched_hosts.append(ip)
            raw_hits.extend(hits)
        else:
            empty_hosts.append(ip)

    return FleetScanSummary(
        target_ips=unique_ips,
        sn_list=list(sn_list),
        raw_hits=raw_hits,
        matched_hosts=matched_hosts,
        empty_hosts=empty_hosts,
        unreachable_hosts=unreachable_hosts,
        used_bridge=use_bridge,
        elapsed_sec=max(0.01, time.time() - start_ts),
    )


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
    # 6 columns => 2 spaces padding * 6 + 7 vertical borders = 19 extra cells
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


def apply_smart_fleet_filter(
    hits: Sequence[FleetLogHit],
    max_days: Optional[float] = None,
    latest_n: Optional[int] = None,
    stages=None,
    status_filter=None,
    fallback_if_no_match: bool = True,
    allow_status_fallback: bool = True,
) -> FilteredFleetResult:
    """Áp dụng quy tắc lọc Gói A lên tập kết quả quét từ nhiều trạm."""
    if not hits:
        return FilteredFleetResult([], [], normalize_stage_filter(stages), normalize_status_filter(status_filter), False, "")

    token_map: Dict[str, FleetLogHit] = {}
    proxy_entries: List[RemoteLogEntry] = []
    for idx, h in enumerate(hits):
        key = f"__fleet_{idx}__"
        token_map[key] = h
        proxy_entries.append(
            RemoteLogEntry(
                name=h.entry.name,
                remote_path=key,
                mtime_epoch=h.entry.mtime_epoch,
                entry_type=h.entry.entry_type,
                test_result=h.entry.test_result,
                start_time_epoch=h.entry.start_time_epoch,
            )
        )

    res = apply_smart_log_filter(
        proxy_entries,
        max_days=max_days,
        latest_n=latest_n,
        stages=stages,
        status_filter=status_filter,
        fallback_if_no_match=fallback_if_no_match,
        allow_status_fallback=allow_status_fallback,
    )
    return FilteredFleetResult(
        hits=[token_map[e.remote_path] for e in res.entries],
        all_time_hits=[token_map[e.remote_path] for e in res.all_time_entries],
        applied_stages=res.applied_stages,
        applied_status=res.applied_status,
        used_fallback=res.used_fallback,
        fallback_reason=res.fallback_reason,
    )


def _select_fleet_hits_via_prompt(raw_sel: str, active_hits: List[FleetLogHit]) -> List[FleetLogHit]:
    proxy_entries = [
        RemoteLogEntry(h.name, str(i), h.mtime_epoch, h.entry_type, h.test_result, h.entry.start_time_epoch)
        for i, h in enumerate(active_hits)
    ]
    picked = parse_selection(raw_sel, proxy_entries)
    return [active_hits[int(p.remote_path)] for p in picked]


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
    from .extraction_workflows import detect_sns_from_folder, process_single_extraction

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
    # Reuse SSH service per station host during Phase 2
    active_services: Dict[str, SshLogService] = {}
    port = int(ssh_port) if ssh_port else config.DEFAULT_SSH_PORT

    def _get_service(host_ip: str) -> SshLogService:
        svc = active_services.get(host_ip)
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
            active_services[host_ip] = svc
        return svc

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

            for hit_i, hit in enumerate(selected_hits):
                try:
                    svc = _get_service(hit.ip)
                except Exception as exc:
                    print(f"   {Color.RED}✖ Không kết nối được trạm {hit.ip}: {exc}{Color.RESET}")
                    all_results.append({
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
                        all_results.append({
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
                        all_results.append({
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
                            all_results.append(res)
                        except Exception as exc:
                            print(f"   {Color.RED}✖ Lỗi trích xuất '{hit.name}' (SN {t_sn}): {exc}{Color.RESET}")
                            all_results.append({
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
                    import shutil as _shutil
                    _shutil.rmtree(to_long_path(tmp_dir), ignore_errors=True)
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
            used_ips = list(dict.fromkeys(r["source_target"] for r in all_results if r.get("source_target") and r["source_target"] != scope_desc))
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
