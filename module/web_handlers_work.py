# -*- coding: utf-8 -*-
"""Work handlers for Local, Batch, Cycle-Time, Remote SSH/Bridge, and Fleet Scan web APIs."""

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import batch_workflow as m_batch
from . import config as m_config
from . import extraction_workflows as m_wf
from . import fleet_engine as m_fleet_engine
from . import fleet_scanner as m_fleet_scanner
from . import remote_fetcher as m_remote_fetcher
from . import remote_workflow as m_remote_wf
from .bridge import BridgeSessionPool, build_bridge_settings, should_use_bridge
from .ip_utils import expand_ip, expand_ip_list, get_station_line_info
from .log_finder import RemoteLogEntry, parse_sn_list
from .log_io import get_default_downloads_dir, get_default_reports_dir
from .mes_client import MesSessionManager
from .remote_commands import (
    DEFAULT_RECENT_SCAN_LIMIT,
    MAX_IP_ONLY_HOSTS,
    RECENT_SN_WILDCARD,
    clamp_recent_limit,
)
from .reporting import compare_with_golden_sample_structured, export_cycle_time_summary_csv
from .smart_actions import RecentHistoryManager, export_retry_csv
from .web_jobs import JobManager


def _serialize_entry(entry: RemoteLogEntry) -> Dict[str, Any]:
    return {
        "name": entry.name,
        "remote_path": entry.remote_path,
        "mtime_epoch": entry.mtime_epoch,
        "entry_type": entry.entry_type,
        "test_result": entry.test_result,
        "stage": entry.stage,
        "start_time_epoch": entry.start_time_epoch,
        "start_time_str": entry.start_time_str,
        "end_time_str": entry.end_time_str,
        "mtime_str": entry.mtime_str,
    }


def _deserialize_entry(d: Dict[str, Any]) -> RemoteLogEntry:
    return RemoteLogEntry(
        name=str(d["name"]),
        remote_path=str(d["remote_path"]),
        mtime_epoch=float(d.get("mtime_epoch", 0.0)),
        entry_type=str(d.get("entry_type", "dir")),
        test_result=str(d.get("test_result", "-")),
        start_time_epoch=d.get("start_time_epoch"),
    )


def _serialize_fleet_hit(hit: m_fleet_engine.FleetLogHit) -> Dict[str, Any]:
    return {
        "ip": hit.ip,
        "line_label": hit.line_label,
        "host_badge": hit.host_badge,
        "sn": hit.sn,
        "found_remote_path": hit.found_remote_path,
        "entry": _serialize_entry(hit.entry),
    }


def _deserialize_fleet_hit(d: Dict[str, Any]) -> m_fleet_engine.FleetLogHit:
    return m_fleet_engine.FleetLogHit(
        ip=str(d["ip"]),
        line_label=str(d.get("line_label", "-")),
        host_badge=str(d.get("host_badge", d["ip"])),
        sn=str(d.get("sn", "")),
        found_remote_path=str(d.get("found_remote_path", "")),
        entry=_deserialize_entry(d["entry"]),
    )


def _clean_result_dict(res: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure result dict is cleanly JSON-serializable."""
    return {
        "sn": res.get("sn", ""),
        "source_target": res.get("source_target", ""),
        "unit_type": res.get("unit_type", "-"),
        "controller": res.get("controller", "-"),
        "status": res.get("status", "FAIL"),
        "error": res.get("error") or "",
        "warnings": list(res.get("warnings") or []),
        "out_dir": str(res.get("out_dir") or "-"),
        "paths": [str(p) for p in (res.get("paths") or [])],
        "cycle_time": res.get("cycle_time", "N/A"),
        "metadata": dict(res.get("metadata") or {}),
    }


def _make_bridge_from_body(body: Dict[str, Any]):
    return build_bridge_settings(
        mode=body.get("connection_mode") or None,
        transport=body.get("bridge_transport") or None,
        host=body.get("bridge_host") or None,
        username=body.get("bridge_user") or None,
        password=body.get("bridge_password") or None,
    )


def handle_local_extract(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    input_dir = str(body.get("input_dir", "") or "").strip()
    if not input_dir:
        raise ValueError("Vui lòng nhập đường dẫn thư mục hoặc file nén log.")
    raw_sn = str(body.get("target_sn", "") or "").strip()
    output_dir = str(body.get("output_dir", "") or "").strip() or None
    diagnose = bool(body.get("diagnose", False))
    verify_sample = str(body.get("verify_sample", "") or "").strip() or None

    def _run(emit, _cancel):
        sn = raw_sn
        if not sn:
            detected = m_wf.detect_sns_from_folder(input_dir)
            if not detected:
                raise ValueError(f"Không thể tự nhận diện SN từ '{input_dir}'. Vui lòng nhập Target SN.")
            sn = detected[0]
        emit("progress", {"phase": "extract", "message": f"Đang trích xuất SN {sn}..."})
        res = m_wf.process_single_extraction(input_dir, sn, output_dir, quiet=True, diagnose=diagnose)
        out = {"result": _clean_result_dict(res), "verification": None}
        if verify_sample:
            emit("progress", {"phase": "verify", "message": "Đang đối chiếu mẫu chuẩn..."})
            out["verification"] = compare_with_golden_sample_structured(res["out_dir"], verify_sample)
        return out

    job_id = jobs.start_job("local_extract", _run, meta={"input_dir": input_dir, "target_sn": raw_sn})
    return {"job_id": job_id}


def handle_batch_scan(body: Dict[str, Any]) -> Dict[str, Any]:
    mode = str(body.get("mode", "folder") or "folder").strip().lower()
    source = str(body.get("source", "") or "").strip()
    if not source:
        raise ValueError("Vui lòng nhập đường dẫn thư mục batch hoặc file CSV.")
    output_dir = str(body.get("output_dir", "") or "").strip() or None
    all_logs = bool(body.get("all_logs", False))
    stages = body.get("stages") or None
    status_filter = body.get("status_filter") or None
    dedup_latest = bool(body.get("dedup_latest", True))

    if mode == "csv":
        raw_items = m_batch.parse_csv_file(source)
        if output_dir:
            raw_items = [(lp, tsn, ob or output_dir) for lp, tsn, ob in raw_items]
    else:
        raw_items = m_batch.scan_parent_folder_for_logs(
            source,
            default_output_base=output_dir,
            stages=stages,
            status_filter=status_filter,
            all_logs=all_logs,
            dedup_latest=dedup_latest,
        )

    preview = [
        {
            "source": lp,
            "sn": tsn,
            "output_base": ob or get_default_reports_dir(),
            "is_remote": m_batch.is_remote_ip_target(lp),
        }
        for lp, tsn, ob in raw_items
    ]
    return {"count": len(preview), "items": preview}


def handle_batch_run(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    raw_items = body.get("items") or []
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("Danh sách batch trống.")
    batch_items = [
        (str(it.get("source", "")).strip(), str(it.get("sn", "")).strip(), str(it.get("output_base", "")).strip())
        for it in raw_items
        if str(it.get("source", "")).strip()
    ]
    if not batch_items:
        raise ValueError("Không có mục batch hợp lệ.")

    max_workers = max(1, min(8, int(body.get("max_workers", 4) or 4)))
    diagnose = bool(body.get("diagnose", False))
    download_only = bool(body.get("download_only", False))
    keep_raw_zip = bool(body.get("keep_raw_zip", False))
    all_logs = bool(body.get("all_logs", False))
    stages = body.get("stages") or None
    status_filter = body.get("status_filter") or None

    def _run(emit, cancel_event):
        def _remote_adapter(**kw):
            return m_wf.process_remote_extraction(
                read_input=lambda _p, default="1": default,
                show_summary=lambda _r: None,
                **kw,
            )

        def _on_prog(payload: Dict[str, Any]):
            cleaned = dict(payload)
            if "result" in cleaned and isinstance(cleaned["result"], dict):
                cleaned["result"] = _clean_result_dict(cleaned["result"])
            emit("progress", cleaned)

        results = m_batch.run_batch_extraction(
            batch_items,
            max_workers=max_workers,
            export_csv=True,
            diagnose=diagnose,
            stages=stages,
            status_filter=status_filter,
            all_logs=all_logs,
            download_only=download_only,
            keep_raw_zip=keep_raw_zip,
            on_progress=_on_prog,
            cancel_event=cancel_event,
            extract_remote=_remote_adapter,
            show_summary=lambda _r: None,
        )
        return {"results": [_clean_result_dict(r) for r in results]}

    job_id = jobs.start_job("batch_run", _run, meta={"count": len(batch_items), "max_workers": max_workers})
    return {"job_id": job_id}


def handle_cycle_time_run(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    target = str(body.get("target", "") or "").strip()
    if not target:
        raise ValueError("Vui lòng nhập đường dẫn thư mục hoặc file nén cần phân tích Cycle Time.")
    output_dir = str(body.get("output_dir", "") or "").strip() or None
    diagnose = bool(body.get("diagnose", False))
    stages = body.get("stages") or None
    status_filter = body.get("status_filter") or None
    all_logs = bool(body.get("all_logs", False)) or (stages is None and status_filter is None)

    def _run(emit, _cancel):
        emit("progress", {"phase": "scan", "message": "Đang quét gói log..."})
        items = m_batch.scan_parent_folder_for_logs(
            target,
            default_output_base=output_dir,
            stages=stages,
            status_filter=status_filter,
            all_logs=all_logs,
            dedup_latest=not all_logs,
        )
        if not items:
            items = [(target, str(body.get("target_sn", "") or "").strip(), output_dir or get_default_reports_dir())]
        csv_path = os.path.join(output_dir or get_default_reports_dir(), "Cycle_Time_Summary.csv")
        emit("progress", {"phase": "analyze", "message": f"Đang phân tích {len(items)} gói..."})
        results = m_batch.run_cycle_time_analysis(items, output_csv_path=csv_path, diagnose=diagnose, show_summary=None)
        return {"csv_path": csv_path, "results": [_clean_result_dict(r) for r in results]}

    job_id = jobs.start_job("cycle_time", _run, meta={"target": target})
    return {"job_id": job_id}


def _serialize_search_items(search_res: Dict[str, Any]) -> List[Dict[str, Any]]:
    items_out = []
    for item in search_res["items"]:
        fres = item["filter_result"]
        hidden = max(0, len(fres.all_time_entries) - len(fres.entries))
        items_out.append({
            "sn": item["sn"],
            "found_in_path": item["found_in_path"],
            "entries": [_serialize_entry(e) for e in fres.entries],
            "all_time_entries": [_serialize_entry(e) for e in fres.all_time_entries],
            "hidden_count": hidden,
            "used_fallback": fres.used_fallback,
            "fallback_reason": fres.fallback_reason,
        })
    return items_out


def handle_remote_search(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_ip = str(body.get("ip", "") or "").strip()
    raw_sn = str(body.get("sn", "") or "").strip()
    if not raw_ip:
        raise ValueError("Vui lòng chọn hoặc nhập IP trạm test.")
    recent_limit = clamp_recent_limit(body.get("recent_limit"), default=DEFAULT_RECENT_SCAN_LIMIT)
    is_recent_only = not raw_sn
    sn_list = [RECENT_SN_WILDCARD] if is_recent_only else parse_sn_list(raw_sn)
    if not sn_list:
        raise ValueError("Vui lòng nhập ít nhất 1 Serial Number (SN).")

    host = expand_ip(raw_ip, ip_prefix=m_config.DEFAULT_IP_PREFIX)
    station_info = get_station_line_info(host, ip_prefix=m_config.DEFAULT_IP_PREFIX)
    port = int(body.get("ssh_port") or m_config.DEFAULT_SSH_PORT)
    bridge_settings = _make_bridge_from_body(body)
    eff_stages, eff_status, eff_fallback = m_remote_wf.resolve_remote_filter_config(
        stages=body.get("stages") or None,
        status_filter=body.get("status_filter") or None,
        all_logs=bool(body.get("all_logs", False)),
        diagnose=bool(body.get("diagnose", False)),
        fallback_if_no_match=body.get("fallback_if_no_match"),
    )
    will_bridge = should_use_bridge(host, port, bridge_settings)
    svc = m_remote_fetcher.SshLogService(
        host=host,
        username=body.get("ssh_user") or None,
        password=body.get("ssh_password") or None,
        port=port,
        timeout=m_config.SSH_CONNECT_TIMEOUT_SEC,
        bridge_settings=bridge_settings,
        show_progress=False,
    )
    svc.connect()
    try:
        if is_recent_only:
            search_res = m_remote_wf.search_remote_recent_runs(
                svc,
                body.get("remote_path") or None,
                recent_limit=recent_limit,
                max_days=body.get("max_days"),
                stages=eff_stages,
                status_filter=eff_status,
                fallback_if_no_match=eff_fallback,
                allow_status_fallback=True,
            )
        else:
            search_res = m_remote_wf.search_remote_runs(
                svc,
                sn_list,
                body.get("remote_path") or None,
                max_days=body.get("max_days"),
                latest_n=body.get("latest_n"),
                stages=eff_stages,
                status_filter=eff_status,
                fallback_if_no_match=eff_fallback,
                allow_status_fallback=True,
            )
        remote_os = svc.remote_os
    finally:
        svc.disconnect()

    return {
        "host": host,
        "port": port,
        "remote_os": remote_os,
        "used_bridge": will_bridge,
        "station": station_info,
        "applied_stages": list(eff_stages) if eff_stages else [],
        "applied_status": eff_status or "ALL",
        "recent_limit": recent_limit,
        "items": _serialize_search_items(search_res),
    }


def handle_remote_batch_search(
    body: Dict[str, Any],
    jobs: JobManager,
    mes_manager: Optional[MesSessionManager] = None,
) -> Dict[str, Any]:
    raw_targets = body.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        raw_targets = [{"row_id": "row-1", "ip": body.get("ip", ""), "sn": body.get("sn", "")}]

    recent_limit = clamp_recent_limit(body.get("recent_limit"), default=DEFAULT_RECENT_SCAN_LIMIT)
    host_plan: Dict[str, Dict[str, Any]] = {}
    ip_only_hosts = set()
    mes_pending_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_targets, start=1):
        if not isinstance(row, dict):
            continue
        row_id = str(row.get("row_id") or f"row-{idx}")
        raw_ip = str(row.get("ip", "") or "").strip()
        raw_sn = str(row.get("sn", "") or "").strip()
        if not raw_ip and not raw_sn:
            continue
        if raw_ip and not raw_sn:
            ips = expand_ip_list(raw_ip, ip_prefix=m_config.DEFAULT_IP_PREFIX)
            for host in ips:
                ip_only_hosts.add(host)
                bucket = host_plan.setdefault(host, {"sns": [], "row_ids": [], "recent_only": False})
                bucket["recent_only"] = True
                if row_id not in bucket["row_ids"]:
                    bucket["row_ids"].append(row_id)
            continue
        sns = parse_sn_list(raw_sn)
        if not sns:
            raise ValueError(f"Hàng #{idx}: không có Serial Number hợp lệ.")
        if not raw_ip:
            mes_pending_rows.append({"row_id": row_id, "sns": sns})
            continue
        ips = expand_ip_list(raw_ip, ip_prefix=m_config.DEFAULT_IP_PREFIX)
        for host in ips:
            bucket = host_plan.setdefault(host, {"sns": [], "row_ids": [], "recent_only": False})
            if row_id not in bucket["row_ids"]:
                bucket["row_ids"].append(row_id)
            for sn_tok in sns:
                if sn_tok not in bucket["sns"]:
                    bucket["sns"].append(sn_tok)

    if len(ip_only_hosts) > MAX_IP_ONLY_HOSTS:
        raise ValueError(
            f"Chế độ chỉ nhập IP (trống SN) giới hạn tối đa {MAX_IP_ONLY_HOSTS} trạm/lượt để tránh tràn Bridge. "
            f"Hãy thu hẹp dải IP hoặc nhập SN."
        )

    if not host_plan and not mes_pending_rows:
        raise ValueError("Vui lòng nhập ít nhất 1 IP (quét log mới nhất) hoặc cặp IP – Serial Number.")

    if mes_pending_rows:
        if mes_manager is None or not mes_manager.ensure_authenticated():
            raise ValueError("Hàng trống IP cần đăng nhập MES trước (hoặc nhập trực tiếp IP trạm test).")

    port = int(body.get("ssh_port") or m_config.DEFAULT_SSH_PORT)
    bridge_settings = _make_bridge_from_body(body)
    eff_stages, eff_status, eff_fallback = m_remote_wf.resolve_remote_filter_config(
        stages=body.get("stages") or None,
        status_filter=body.get("status_filter") or None,
        all_logs=bool(body.get("all_logs", False)),
        diagnose=bool(body.get("diagnose", False)),
        fallback_if_no_match=body.get("fallback_if_no_match"),
    )

    def _run(emit, cancel_event):
        mes_info_by_host: Dict[str, Dict[str, Dict[str, Any]]] = {}
        mes_errors: List[Dict[str, Any]] = []

        if mes_pending_rows and mes_manager is not None:
            sn_to_row_ids: Dict[str, List[str]] = {}
            unique_pending_sns: List[str] = []
            for p_row in mes_pending_rows:
                rid = p_row["row_id"]
                for sn_tok in p_row["sns"]:
                    if sn_tok not in sn_to_row_ids:
                        sn_to_row_ids[sn_tok] = []
                        unique_pending_sns.append(sn_tok)
                    if rid not in sn_to_row_ids[sn_tok]:
                        sn_to_row_ids[sn_tok].append(rid)

            def _on_mes_progress(done: int, total: int, item: Dict[str, Any]) -> None:
                sn_lbl = item.get("sn") or ""
                ip_lbl = item.get("ip") or "N/A"
                emit("progress", {
                    "phase": "mes_resolve",
                    "scanned": done,
                    "total": total,
                    "sn": sn_lbl,
                    "ip": item.get("ip") or "",
                    "message": f"Đang tra MES {done}/{total}: {sn_lbl} → {ip_lbl}",
                })

            resolved_items = mes_manager.resolve_sn_batch(
                unique_pending_sns,
                prefer_status=eff_status or "pass",
                prefer_stages=list(eff_stages) if eff_stages else None,
                ip_prefix=m_config.DEFAULT_IP_PREFIX,
                on_progress=_on_mes_progress,
                cancel_event=cancel_event,
            )
            for item in resolved_items:
                sn_tok = str(item.get("sn") or "").strip()
                rids = sn_to_row_ids.get(sn_tok, [])
                if item.get("ok") and item.get("ip"):
                    resolved_ip = str(item["ip"]).strip()
                    bucket = host_plan.setdefault(resolved_ip, {"sns": [], "row_ids": [], "recent_only": False})
                    for rid in rids:
                        if rid not in bucket["row_ids"]:
                            bucket["row_ids"].append(rid)
                    if sn_tok not in bucket["sns"]:
                        bucket["sns"].append(sn_tok)
                    mes_info_by_host.setdefault(resolved_ip, {})[sn_tok] = item
                else:
                    mes_errors.append({
                        "sn": sn_tok,
                        "row_ids": rids,
                        "error": str(item.get("error") or "Không tìm thấy Test Host / IP trên MES."),
                        "test_host": str(item.get("test_host") or ""),
                        "process_code": str(item.get("process_code") or ""),
                        "test_result": str(item.get("test_result") or ""),
                    })

        host_list = list(host_plan.keys())
        if not host_list:
            return {
                "total_hosts": 0,
                "ok_hosts": 0,
                "failed_hosts": 0,
                "applied_stages": list(eff_stages) if eff_stages else [],
                "applied_status": eff_status or "ALL",
                "hosts": [],
                "mes_errors": mes_errors,
            }

        use_bridge = m_fleet_engine._resolve_fleet_bridge_mode(host_list, port, bridge_settings)
        pool = BridgeSessionPool(bridge_settings) if (use_bridge and bridge_settings is not None) else None
        results_by_host: Dict[str, Dict[str, Any]] = {}
        matched_count = 0
        scanned_count = 0

        def _search_one(host: str) -> Dict[str, Any]:
            plan = host_plan[host]
            station_info = get_station_line_info(host, ip_prefix=m_config.DEFAULT_IP_PREFIX)
            mes_info = mes_info_by_host.get(host, {})
            if cancel_event.is_set():
                return {
                    "host": host, "port": port, "row_ids": plan["row_ids"],
                    "remote_os": "-", "used_bridge": use_bridge, "station": station_info,
                    "mes_info": mes_info, "error": "Đã hủy tìm kiếm.", "items": [],
                }
            svc = m_remote_fetcher.SshLogService(
                host=host,
                username=body.get("ssh_user") or None,
                password=body.get("ssh_password") or None,
                port=port,
                timeout=m_config.SSH_CONNECT_TIMEOUT_SEC,
                bridge_settings=bridge_settings,
                bridge_pool=pool,
                show_progress=False,
            )
            try:
                svc.connect()
                merged_items: List[Dict[str, Any]] = []
                if plan["sns"]:
                    search_res = m_remote_wf.search_remote_runs(
                        svc, plan["sns"], body.get("remote_path") or None,
                        max_days=body.get("max_days"), latest_n=body.get("latest_n"),
                        stages=eff_stages, status_filter=eff_status,
                        fallback_if_no_match=eff_fallback, allow_status_fallback=True,
                    )
                    merged_items.extend(_serialize_search_items(search_res))
                if plan.get("recent_only"):
                    recent_res = m_remote_wf.search_remote_recent_runs(
                        svc, body.get("remote_path") or None,
                        recent_limit=recent_limit, max_days=body.get("max_days"),
                        stages=eff_stages, status_filter=eff_status,
                        fallback_if_no_match=eff_fallback, allow_status_fallback=True,
                    )
                    merged_items.extend(_serialize_search_items(recent_res))
                return {
                    "host": host, "port": port, "row_ids": plan["row_ids"],
                    "remote_os": svc.remote_os, "used_bridge": use_bridge,
                    "station": station_info, "mes_info": mes_info, "error": "",
                    "items": merged_items,
                }
            except Exception as exc:
                return {
                    "host": host, "port": port, "row_ids": plan["row_ids"],
                    "remote_os": "-", "used_bridge": use_bridge,
                    "station": station_info, "mes_info": mes_info,
                    "error": str(exc) or type(exc).__name__, "items": [],
                }
            finally:
                try:
                    svc.disconnect()
                except Exception:
                    pass

        try:
            # Cap parallel SSH channels at 4 when tunneling through Jump-Host Bridge
            max_cap = 4 if use_bridge else 8
            max_workers = max(1, min(max_cap, len(host_list)))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {executor.submit(_search_one, h): h for h in host_list}
                for fut in as_completed(future_map):
                    host = future_map[fut]
                    block = fut.result()
                    results_by_host[host] = block
                    scanned_count += 1
                    if not block["error"] and any(it.get("entries") or it.get("all_time_entries") for it in block["items"]):
                        matched_count += 1
                    emit("progress", {
                        "phase": "search",
                        "scanned": scanned_count,
                        "total": len(host_list),
                        "host": host,
                        "matched_hosts": matched_count,
                        "message": f"Đang tìm {scanned_count}/{len(host_list)}: {host}",
                    })
        finally:
            if pool is not None:
                try:
                    pool.close()
                except Exception:
                    pass

        ordered = [results_by_host[h] for h in host_list if h in results_by_host]
        ok_hosts = sum(1 for b in ordered if not b["error"])
        return {
            "total_hosts": len(ordered),
            "ok_hosts": ok_hosts,
            "failed_hosts": len(ordered) - ok_hosts,
            "applied_stages": list(eff_stages) if eff_stages else [],
            "applied_status": eff_status or "ALL",
            "recent_limit": recent_limit,
            "hosts": ordered,
            "mes_errors": mes_errors,
        }

    job_id = jobs.start_job(
        "remote_batch_search",
        _run,
        meta={"host_count": len(host_plan), "mes_pending": len(mes_pending_rows)},
    )
    return {"job_id": job_id}


def handle_remote_extract(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    raw_host_sels = body.get("host_selections")
    normalized_targets: List[Dict[str, Any]] = []
    if isinstance(raw_host_sels, list) and raw_host_sels:
        for hs in raw_host_sels:
            if not isinstance(hs, dict):
                continue
            hip = str(hs.get("ip", "") or "").strip()
            sels = hs.get("selections") or []
            if hip and sels:
                normalized_targets.append({
                    "host": expand_ip(hip, ip_prefix=m_config.DEFAULT_IP_PREFIX),
                    "selections": sels,
                })
    else:
        raw_ip = str(body.get("ip", "") or "").strip()
        selections = body.get("selections") or []
        if raw_ip and selections:
            normalized_targets.append({
                "host": expand_ip(raw_ip, ip_prefix=m_config.DEFAULT_IP_PREFIX),
                "selections": selections,
            })

    if not normalized_targets:
        raise ValueError("Thiếu IP trạm test hoặc danh sách gói log đã chọn.")

    port = int(body.get("ssh_port") or m_config.DEFAULT_SSH_PORT)
    bridge_settings = _make_bridge_from_body(body)
    download_only = bool(body.get("download_only", False))
    keep_raw_zip = bool(body.get("keep_raw_zip", False))
    diagnose = bool(body.get("diagnose", False))
    output_base_raw = str(body.get("output_dir", "") or "").strip() or None
    first_host = normalized_targets[0]["host"]
    default_dl_root = Path(output_base_raw) if output_base_raw else (Path(get_default_downloads_dir()) / first_host)
    output_base = output_base_raw or (str(default_dl_root) if (download_only and len(normalized_targets) == 1) else (get_default_downloads_dir() if download_only else get_default_reports_dir()))

    def _run(emit, cancel_event):
        host_list = [t["host"] for t in normalized_targets]
        use_bridge = (
            m_fleet_engine._resolve_fleet_bridge_mode(host_list, port, bridge_settings)
            if len(host_list) > 1
            else should_use_bridge(host_list[0], port, bridge_settings)
        )
        pool = BridgeSessionPool(bridge_settings) if (use_bridge and len(host_list) > 1 and bridge_settings is not None) else None
        all_results: List[Dict[str, Any]] = []
        hosts_seen: List[str] = []
        sn_seen: List[str] = []

        try:
            for t_idx, target in enumerate(normalized_targets, start=1):
                if cancel_event.is_set():
                    break
                host = target["host"]
                if host not in hosts_seen:
                    hosts_seen.append(host)
                dl_dir = Path(output_base_raw) if output_base_raw else (Path(get_default_downloads_dir()) / host)
                host_out_base = output_base_raw or (str(dl_dir) if download_only else get_default_reports_dir())

                def _make_xfer_cb(cur_host: str):
                    def _xfer_cb(label: str, transferred: int, total: int):
                        emit("transfer", {"host": cur_host, "label": label, "transferred": transferred, "total": total})
                    return _xfer_cb

                svc = m_remote_fetcher.SshLogService(
                    host=host,
                    username=body.get("ssh_user") or None,
                    password=body.get("ssh_password") or None,
                    port=port,
                    timeout=m_config.SSH_CONNECT_TIMEOUT_SEC,
                    bridge_settings=bridge_settings,
                    bridge_pool=pool,
                    show_progress=False,
                    on_progress=_make_xfer_cb(host),
                )
                emit("progress", {"phase": "connect", "host": host, "message": f"[{t_idx}/{len(normalized_targets)}] Đang kết nối {host}..."})
                svc.connect()
                try:
                    for sel in target["selections"]:
                        sn_q = str(sel.get("sn", "") or "").strip()
                        if sn_q and sn_q not in sn_seen:
                            sn_seen.append(sn_q)
                        entries = [_deserialize_entry(e) for e in (sel.get("entries") or [])]
                        if not entries:
                            continue
                        res_list = m_remote_wf.execute_remote_entries(
                            svc, host, sn_q, entries,
                            output_base=host_out_base, dl_dir=dl_dir,
                            keep_raw_zip=keep_raw_zip, diagnose=diagnose,
                            download_only=download_only,
                            on_progress=lambda p, h=host: emit("progress", {**p, "host": h}),
                        )
                        all_results.extend(res_list)
                finally:
                    try:
                        svc.disconnect()
                    except Exception:
                        pass
        finally:
            if pool is not None:
                try:
                    pool.close()
                except Exception:
                    pass

        if all_results:
            try:
                max_hist = int(m_config.LOCAL_SETTINGS.get("ui", {}).get("max_recent_history", 5))
                hist_mgr = RecentHistoryManager(m_config.HISTORY_FILE, max_items=max_hist)
                first_out = output_base if download_only else next((r.get("out_dir") for r in all_results if r.get("out_dir") and r.get("out_dir") != "-"), output_base)
                hist_mgr.record_session(hosts_seen, sn_seen, last_target_path=first_out)
            except Exception:
                pass
            if download_only:
                export_retry_csv(all_results, output_base)
            else:
                export_cycle_time_summary_csv(all_results, os.path.join(output_base, "Cycle_Time_Summary.csv"))
                export_retry_csv(all_results, output_base)

        return {"results": [_clean_result_dict(r) for r in all_results]}

    job_id = jobs.start_job("remote_extract", _run, meta={"host": first_host, "host_count": len(normalized_targets), "download_only": download_only})
    return {"job_id": job_id}


def handle_fleet_scan(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    raw_scope = str(body.get("scope", "all") or "all").strip()
    raw_sn = str(body.get("sn", "") or "").strip()
    sn_list = parse_sn_list(raw_sn)
    if not sn_list:
        raise ValueError("Vui lòng nhập ít nhất 1 Serial Number (SN) cần quét đa trạm.")

    target_ips, scope_desc = m_fleet_engine.resolve_fleet_target_ips(raw_scope, ip_prefix=m_config.DEFAULT_IP_PREFIX)
    bridge_settings = _make_bridge_from_body(body)
    eff_stages, eff_status, eff_fallback = m_remote_wf.resolve_remote_filter_config(
        stages=body.get("stages") or None,
        status_filter=body.get("status_filter") or None,
        all_logs=bool(body.get("all_logs", False)),
        diagnose=bool(body.get("diagnose", False)),
    )
    scan_timeout = body.get("scan_timeout")
    max_workers = body.get("max_workers")

    def _run(emit, cancel_event):
        summary = m_fleet_engine.scan_fleet_for_sns(
            target_ips,
            sn_list,
            bridge_settings=bridge_settings,
            ssh_user=body.get("ssh_user") or None,
            ssh_password=body.get("ssh_password") or None,
            ssh_port=body.get("ssh_port") or None,
            remote_path=body.get("remote_path") or None,
            scan_timeout=scan_timeout,
            max_workers=max_workers,
            ssh_service_cls=m_remote_fetcher.SshLogService,
            show_progress=False,
            on_progress=lambda p: emit("progress", p),
            cancel_event=cancel_event,
        )
        items_out = []
        for sn_q in sn_list:
            sn_hits = [h for h in summary.raw_hits if h.sn.upper() == sn_q.upper()]
            fres = m_fleet_engine.apply_smart_fleet_filter(
                sn_hits,
                stages=eff_stages,
                status_filter=eff_status,
                fallback_if_no_match=eff_fallback,
                allow_status_fallback=True,
            )
            items_out.append({
                "sn": sn_q,
                "hits": [_serialize_fleet_hit(h) for h in fres.hits],
                "all_time_hits": [_serialize_fleet_hit(h) for h in fres.all_time_hits],
                "hidden_count": max(0, len(fres.all_time_hits) - len(fres.hits)),
                "used_fallback": fres.used_fallback,
                "fallback_reason": fres.fallback_reason,
            })
        return {
            "scope_desc": scope_desc,
            "total_hosts": len(summary.target_ips),
            "matched_hosts": summary.matched_hosts,
            "empty_hosts": summary.empty_hosts,
            "unreachable_hosts": summary.unreachable_hosts,
            "used_bridge": summary.used_bridge,
            "elapsed_sec": round(summary.elapsed_sec, 2),
            "items": items_out,
        }

    job_id = jobs.start_job("fleet_scan", _run, meta={"scope": scope_desc, "sn_list": sn_list})
    return {"job_id": job_id}


def handle_fleet_extract(body: Dict[str, Any], jobs: JobManager) -> Dict[str, Any]:
    raw_hits = body.get("hits") or []
    if not isinstance(raw_hits, list) or not raw_hits:
        raise ValueError("Vui lòng chọn ít nhất 1 gói log từ kết quả quét đa trạm.")

    hits = [_deserialize_fleet_hit(h) for h in raw_hits]
    bridge_settings = _make_bridge_from_body(body)
    download_only = bool(body.get("download_only", False))
    keep_raw_zip = bool(body.get("keep_raw_zip", False))
    diagnose = bool(body.get("diagnose", False))
    output_base_raw = str(body.get("output_dir", "") or "").strip() or None
    output_base = output_base_raw or get_default_reports_dir()

    def _run(emit, _cancel):
        by_sn: Dict[str, List[m_fleet_engine.FleetLogHit]] = {}
        for h in hits:
            by_sn.setdefault(h.sn, []).append(h)

        all_results: List[Dict[str, Any]] = []
        active_services: Dict[str, Any] = {}
        try:
            for sn_q, sn_hits in by_sn.items():
                res_list = m_fleet_scanner.execute_fleet_hits(
                    sn_hits,
                    sn_q,
                    output_base_raw=output_base_raw,
                    bridge_settings=bridge_settings,
                    ssh_user=body.get("ssh_user") or None,
                    ssh_password=body.get("ssh_password") or None,
                    ssh_port=body.get("ssh_port") or None,
                    keep_raw_zip=keep_raw_zip,
                    diagnose=diagnose,
                    download_only=download_only,
                    ssh_service_cls=m_remote_fetcher.SshLogService,
                    active_services=active_services,
                    on_progress=lambda p: emit("progress", p),
                )
                all_results.extend(res_list)
        finally:
            for svc in active_services.values():
                try:
                    svc.disconnect()
                except Exception:
                    pass

        if all_results:
            if not download_only:
                export_cycle_time_summary_csv(all_results, os.path.join(output_base, "Cycle_Time_Summary.csv"))
            export_retry_csv(all_results, output_base_raw or (get_default_downloads_dir() if download_only else output_base))

        return {"results": [_clean_result_dict(r) for r in all_results]}

    job_id = jobs.start_job("fleet_extract", _run, meta={"count": len(hits), "download_only": download_only})
    return {"job_id": job_id}
