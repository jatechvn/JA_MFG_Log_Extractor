# -*- coding: utf-8 -*-
"""Pure 2-phase multi-station discovery engine (Web/SSE ready, zero terminal rendering)."""

import math
import re
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Type

import paramiko

from . import config
from .bridge import BridgeSessionPool, BridgeSettings, should_use_bridge
from .exceptions import RemoteCommandError, SshConnectionError
from .ip_utils import (
    BFT_STATION_LINES,
    DEFAULT_STATION_OCTET3,
    STATION_LINES,
    expand_ip,
    get_station_line_info,
)
from .log_finder import (
    RemoteLogEntry,
    apply_smart_log_filter,
    normalize_stage_filter,
    normalize_status_filter,
)
from .remote_fetcher import SshLogService


@dataclass(frozen=True)
class FleetLogHit:
    """One log package located on a specific test station during fleet scan."""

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
    """Aggregated Phase 1 result after parallel discovery across test stations."""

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
    low = (line_label or "").lower()
    if "bft" in low:
        return "BFT"
    if "juno" in low:
        return "JN"
    m = re.search(r"(\d+)", line_label or "")
    return f"L{m.group(1)}" if m else "IP"


def _make_host_badge(ip: str, line_label: str) -> str:
    oct4 = ip.rsplit(".", 1)[-1] if "." in ip else ip
    code = _short_line_code(line_label)
    return f"{code} .{oct4}"


def _collect_bft_ips(ip_prefix: str) -> List[str]:
    ips: List[str] = []
    for block in BFT_STATION_LINES:
        for pair in block["rows"]:
            for slot in pair:
                if slot is None:
                    continue
                oct4, _style = slot
                ips.append(f"{ip_prefix}.{DEFAULT_STATION_OCTET3}.{oct4}")
    return ips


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
    parts = re.split(r"\s*(?:~|\.\.|-)\s*", token, maxsplit=1)
    if len(parts) != 2:
        raise ValueError(f"Dải IP không hợp lệ: '{token}'")
    left_raw, right_raw = parts[0].strip(), parts[1].strip()
    if not left_raw or not right_raw:
        raise ValueError(f"Dải IP không hợp lệ: '{token}'")

    left_ip = expand_ip(left_raw, ip_prefix=ip_prefix)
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
    """Resolve fleet scan scope into deduplicated IPv4 list and display label."""
    if ip_prefix is None:
        ip_prefix = config.DEFAULT_IP_PREFIX

    cleaned = (raw_scope or "").strip()
    low = cleaned.lower()
    if not cleaned or low in ("all", "lines"):
        ips = (
            _collect_line_ips("Line 3", ip_prefix)
            + _collect_line_ips("Line 2", ip_prefix)
            + _collect_line_ips("Line 1", ip_prefix)
            + _collect_line_ips("JUNO", ip_prefix, include_inactive=True)
        )
        return list(dict.fromkeys(ips)), f"Line 1–3 & JUNO ({len(ips)} trạm active)"

    if low in ("line1-3", "l1-3"):
        ips = (
            _collect_line_ips("Line 3", ip_prefix)
            + _collect_line_ips("Line 2", ip_prefix)
            + _collect_line_ips("Line 1", ip_prefix)
        )
        return list(dict.fromkeys(ips)), f"Line 1–3 ({len(ips)} trạm active)"

    if low in ("all-stations", "all82"):
        ips = (
            _collect_line_ips("Line 4", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 3", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 2", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 1", ip_prefix, include_inactive=True)
            + _collect_line_ips("JUNO", ip_prefix, include_inactive=True)
        )
        return list(dict.fromkeys(ips)), f"Line 1–4 & JUNO tất cả ({len(ips)} trạm)"

    if low == "all60":
        ips = (
            _collect_line_ips("Line 3", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 2", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 1", ip_prefix, include_inactive=True)
        )
        return list(dict.fromkeys(ips)), f"Line 1–3 tất cả ({len(ips)} trạm)"

    if low in ("bft", "bft6", "line6", "l6", "bft-line6"):
        ips = list(dict.fromkeys(_collect_bft_ips(ip_prefix)))
        return ips, f"BFT Line 6 ({len(ips)} trạm)"

    if low in ("line1-4", "l1-4"):
        ips = (
            _collect_line_ips("Line 4", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 3", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 2", ip_prefix, include_inactive=True)
            + _collect_line_ips("Line 1", ip_prefix, include_inactive=True)
        )
        return list(dict.fromkeys(ips)), f"Line 1–4 ({len(ips)} trạm)"

    ips: List[str] = []
    norm_cleaned = re.sub(r"\s*(?:~|\.\.)\s*", "~", cleaned)
    norm_cleaned = re.sub(r"\s*-\s*", "-", norm_cleaned)
    tokens = [t.strip() for t in re.split(r"[,;\r\n]+", norm_cleaned) if t.strip()]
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
        elif tok_low in ("line4", "l4"):
            ips.extend(_collect_line_ips("Line 4", ip_prefix, include_inactive=True))
        elif tok_low == "juno":
            ips.extend(_collect_line_ips("JUNO", ip_prefix, include_inactive=True))
        elif tok_low in ("bft", "bft6", "line6", "l6", "bft-line6"):
            ips.extend(_collect_bft_ips(ip_prefix))
        elif "-" in tok or "~" in tok or ".." in tok:
            ips.extend(_expand_ip_range_token(tok, ip_prefix))
        else:
            ips.append(expand_ip(tok, ip_prefix=ip_prefix))

    unique_ips = list(dict.fromkeys(ips))
    if not unique_ips:
        raise ValueError(f"Không có địa chỉ IP nào khớp phạm vi '{raw_scope}'.")
    return unique_ips, f"{cleaned} ({len(unique_ips)} trạm)"


def is_transient_bridge_error(err_msg: str) -> bool:
    """Detect transient jump-host channel errors eligible for sequential retry."""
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
    """Probe direct/bridge route once on a sample host instead of N x 2s."""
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
    on_progress: Optional[Callable[[Dict], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> FleetScanSummary:
    """Phase 1: Parallel discovery across target stations with optional SSE callback & cancel event."""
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

    def _emit(payload: Dict) -> None:
        if on_progress is not None:
            try:
                on_progress(payload)
            except Exception:
                pass

    def _scan_host(
        ip: str,
        active_pool: Optional[BridgeSessionPool],
        active_timeout: int,
    ) -> Tuple[str, List[FleetLogHit], Optional[str]]:
        if cancel_event is not None and cancel_event.is_set():
            return ip, [], "Cancelled"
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
                if cancel_event is not None and cancel_event.is_set():
                    break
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
    total_hosts = len(unique_ips)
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
                _emit({
                    "phase": "scan",
                    "ip": ip,
                    "scanned": scanned,
                    "total": total_hosts,
                    "matched_hosts": matched_cnt,
                    "hit_count": len(hits),
                    "error": err,
                })
                if show_progress and sys.stdout.isatty():
                    sys.stdout.write(
                        f"\r   -> Đã quét {scanned}/{total_hosts} trạm (tìm thấy trên {matched_cnt} trạm)..."
                    )
                    sys.stdout.flush()
    finally:
        if show_progress and sys.stdout.isatty():
            sys.stdout.write("\n")
            sys.stdout.flush()
        if pool is not None:
            pool.close()

    # Phase 1b: Sequential recovery for transient Jump Host channel errors
    cancelled = cancel_event is not None and cancel_event.is_set()
    retry_ips = (
        [ip for ip in unique_ips if per_host.get(ip, ([], None))[1] is not None and is_transient_bridge_error(per_host[ip][1] or "")]
        if (use_bridge and not cancelled)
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
                if cancel_event is not None and cancel_event.is_set():
                    break
                _, h_res, e_res = _scan_host(ip, recovery_pool, max(eff_timeout, 8))
                per_host[ip] = (h_res, e_res)
                _emit({
                    "phase": "retry",
                    "ip": ip,
                    "scanned": scanned,
                    "total": total_hosts,
                    "hit_count": len(h_res),
                    "error": e_res,
                })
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


def apply_smart_fleet_filter(
    hits: Sequence[FleetLogHit],
    max_days: Optional[float] = None,
    latest_n: Optional[int] = None,
    stages=None,
    status_filter=None,
    fallback_if_no_match: bool = True,
    allow_status_fallback: bool = True,
) -> FilteredFleetResult:
    """Apply Package A smart filtering rules across multi-station hits."""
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
