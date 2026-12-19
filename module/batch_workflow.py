"""Batch extraction, CSV parsing/generation, folder scanning, and cycle-time analysis workflows."""

import csv
import os
import queue
import threading
from typing import Callable, Dict, List, Optional

from . import config as m_config
from . import remote_fetcher as m_remote_fetcher
from .bridge import build_bridge_settings
from .console_style import Color
from .ip_utils import expand_ip
from .log_io import (
    find_test_results_dir,
    format_unit_folder_name,
    from_long_path,
    get_default_reports_dir,
    get_script_dir,
    is_archive_path,
    prepare_log_input_source,
    strip_archive_ext,
    to_long_path,
)
from .parser_registry import infer_unit_type_from_context
from .reporting import (
    analyze_test_failures,
    export_cycle_time_summary_csv,
    extract_cycle_time_metadata,
)
from .smart_actions import export_retry_csv


_PRINT_LOCK = threading.Lock()


def is_remote_ip_target(raw_value) -> bool:
    """Check if raw_value is a remote station IP/shorthand rather than a local path."""
    if not raw_value:
        return False
    cleaned = raw_value.strip(' "\' \t\r\n')
    if not cleaned or os.path.exists(to_long_path(cleaned)):
        return False
    if any(ch in cleaned for ch in ("\\", "/", ":")):
        return False
    try:
        expand_ip(cleaned, ip_prefix=m_config.DEFAULT_IP_PREFIX)
        return True
    except Exception:
        return False


def generate_sample_csv(output_csv_path="mau_danh_sach_log.csv") -> str:
    """Generate a template CSV file for batch log processing."""
    if not os.path.isabs(output_csv_path):
        abs_csv = os.path.join(get_script_dir(), output_csv_path)
    else:
        abs_csv = os.path.abspath(output_csv_path)

    sample_content = [
        ["LogPath_Or_IP", "TargetSN", "OutputBaseDir (De trong = Mac dinh <App_Dir>/reports)"],
        ["116.172", "PMV1104546G0017", ""],
        ["116.174", "SGFVN2633836284", ""],
        [r"D:\JA_TESTER\LOGS_ANL\5U_Dell\jbod_cto_test_uut0_W47DG_SGFVN26418364D7_20261008-124933", "SGFVN26418364D7", ""],
        [r"D:\JA_TESTER\LOGS_ANL\5U_PSU\jbod_cto_test_uut0_0R4C4_PMV1104546G0016_PMV1104546G0017_20261005-134529", "PMV1104546G0016", ""],
        [r"D:\JA_TESTER\LOGS_ANL\2U_PSU\jbod_cto_test_uut0_DYJW5_PMV1104029G007D_PMV1104029G007K_20261003-142309", "PMV1104029G007D", ""],
        [r"D:\JA_TESTER\LOGS_ANL\4U_Juno\FVBTL0000E_RAW\juno_fin2_test_uut0_J024X1-995_FVBTL0000E_20260912-154742", "FVBTL0000E", ""],
        [r"D:\JA_TESTER\LOGS_ANL\2U24\jbod_cto_test_uut0_NP0W0_SGFVN2632836201_20260808-164852", "SGFVN2632836201", ""],
        [r"D:\JA_TESTER\LOGS_ANL\IO\rbod_fin2_test_uut0_TD214_SAFVN2628836122_SAFVN262883610F_20260717-053125", "SAFVN262883610F", ""],
    ]
    with open(abs_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(sample_content)
    print(f"\n{Color.BRIGHT_GREEN}✔ Đã tạo thành công file CSV mẫu tại:{Color.RESET}\n  {Color.BOLD}{Color.WHITE}➜ {abs_csv}{Color.RESET}\n")
    return abs_csv


def parse_csv_file(csv_path):
    """Parse CSV or TXT file into list of batch items: (log_path_or_ip, target_sn, output_base_dir)."""
    abs_path = os.path.abspath(csv_path.strip(' "\' \t\r\n'))
    if not os.path.exists(to_long_path(abs_path)):
        raise FileNotFoundError(f"File CSV không tồn tại: {from_long_path(abs_path)}")

    batch_items = []
    with open(to_long_path(abs_path), 'r', encoding='utf-8-sig', errors='ignore') as f:
        first_line = f.readline()
        f.seek(0)
        delimiter = ';' if ';' in first_line and ',' not in first_line else ','
        reader = csv.reader(f, delimiter=delimiter)
        header = None
        for row in reader:
            if not row or not any(field.strip() for field in row):
                continue
            first_col_low = row[0].strip().lower()
            if first_col_low.startswith("#"):
                continue
            if header is None and any(k in first_col_low for k in ("logpath", "link", "path", "ip", "host", "machine")):
                header = row
                continue
            log_path = row[0].strip(' "\' \t\r\n') if len(row) > 0 else ""
            target_sn = row[1].strip(' "\' \t\r\n') if len(row) > 1 else ""
            output_base = row[2].strip(' "\' \t\r\n') if len(row) > 2 else ""
            if log_path:
                batch_items.append((log_path, target_sn, output_base))

    return batch_items


def scan_parent_folder_for_logs(
    parent_folder,
    default_output_base=None,
    stages=None,
    status_filter=None,
    all_logs=False,
    dedup_latest=True,
):
    """Scan parent folder for subdirectories or standalone archives containing raw test logs."""
    from .extraction_workflows import detect_sns_from_folder

    abs_parent = os.path.abspath(parent_folder.strip(' "\' \t\r\n'))
    if not os.path.exists(to_long_path(abs_parent)):
        raise FileNotFoundError(f"Thư mục hoặc file không tồn tại: {from_long_path(abs_parent)}")

    found_items = []
    if is_archive_path(abs_parent):
        target_dirs = [abs_parent]
    else:
        def _is_direct_log_unit(path):
            abs_p = os.path.abspath(path)
            long_p = to_long_path(abs_p)
            if os.path.basename(abs_p) == 'test-results' and os.path.isdir(long_p):
                return True
            if os.path.isdir(os.path.join(long_p, 'test-results')):
                return True
            if os.path.isdir(os.path.join(long_p, 'latest', 'test-results')):
                return True
            try:
                for item in os.listdir(long_p):
                    if item.startswith('job-') and os.path.isdir(os.path.join(long_p, item, 'test-results')):
                        return True
            except Exception:
                pass
            return False

        if _is_direct_log_unit(abs_parent):
            target_dirs = [abs_parent]
        else:
            target_dirs = []
            archive_candidates = []
            for root, dirs, files in os.walk(to_long_path(abs_parent)):
                if 'test-results' in dirs:
                    parent_of_tr = from_long_path(root)
                    if os.path.basename(parent_of_tr) in ['latest'] or os.path.basename(parent_of_tr).startswith('job-'):
                        unit_dir = os.path.dirname(parent_of_tr)
                    else:
                        unit_dir = parent_of_tr
                    if unit_dir not in target_dirs:
                        target_dirs.append(unit_dir)
                for fname in files:
                    full_f = os.path.join(from_long_path(root), fname)
                    if is_archive_path(full_f) and detect_sns_from_folder(full_f):
                        archive_candidates.append(full_f)

            unpacked_basenames = {os.path.basename(d.rstrip('\\/')).lower() for d in target_dirs}
            for arch in archive_candidates:
                stem_bname = os.path.basename(strip_archive_ext(arch)).lower()
                if stem_bname not in unpacked_basenames and arch not in target_dirs:
                    target_dirs.append(arch)

    default_base = default_output_base if default_output_base else get_default_reports_dir()
    for log_dir in target_dirs:
        detected_sns = detect_sns_from_folder(log_dir)
        if not detected_sns:
            continue
        if len(detected_sns) == 2 and not (detected_sns[0].startswith("SGF") or detected_sns[0].startswith("FVB")):
            found_items.append((log_dir, detected_sns[0], default_base))
            found_items.append((log_dir, detected_sns[1], default_base))
        else:
            for sn in detected_sns:
                found_items.append((log_dir, sn, default_base))

    if dedup_latest and not all_logs and found_items:
        from .log_finder import (
            normalize_stage_filter,
            normalize_status_filter,
            select_best_local_batch_items,
        )

        cfg_filter = m_config.LOCAL_SETTINGS.get("log_filter", {})
        explicit_filter = (stages is not None) or (status_filter is not None)
        eff_stages = normalize_stage_filter(
            stages if stages is not None else cfg_filter.get("default_stages", ["rbod_fin2", "jbod_cto"])
        )
        eff_status = normalize_status_filter(
            status_filter if status_filter is not None else cfg_filter.get("default_status", "PASS")
        )
        eff_fallback = False if explicit_filter else bool(cfg_filter.get("fallback_if_no_match", True))

        selected, skipped = select_best_local_batch_items(
            found_items,
            stages=eff_stages,
            status_filter=eff_status,
            all_logs=all_logs,
            fallback_if_no_match=eff_fallback,
        )
        if skipped:
            print(
                f"{Color.GRAY}ℹ [Batch Filter] Đã chọn {len(selected)} mục tối ưu; "
                f"bỏ qua {len(skipped)} gói cũ/FAIL/khác công đoạn (dùng --all-logs để xử lý toàn bộ).{Color.RESET}"
            )
            for sk in skipped[:5]:
                print(
                    f"{Color.GRAY}   └─ Bỏ qua {sk['sn']} │ {sk['stage']} │ {sk['status']} │ "
                    f"{os.path.basename(str(sk['path']))} ({sk['reason']}){Color.RESET}"
                )
            if len(skipped) > 5:
                print(f"{Color.GRAY}   └─ ... và {len(skipped) - 5} mục khác.{Color.RESET}")
        return selected

    return found_items


def run_cycle_time_analysis(batch_items, output_csv_path=None, diagnose=False, *, show_summary=None):
    """Fast Cycle Time & Test Metadata analysis across one or more log folders/archives."""
    from .extraction_workflows import detect_sns_from_folder

    results = []
    seen_units = set()
    reports_root = get_default_reports_dir()
    print(f"\n{Color.BRIGHT_YELLOW}⏱  Đang phân tích Cycle Time & Test Metadata...{Color.RESET}")
    print(f"{Color.GRAY}─────────────────────────────────────────────────────────────────────────────{Color.RESET}")

    for log_path, target_sn, output_base in batch_items:
        unit_key = os.path.abspath(log_path)
        if unit_key in seen_units:
            continue
        seen_units.add(unit_key)

        try:
            with prepare_log_input_source(log_path) as (working_dir, logical_root, logical_name):
                try:
                    tr_dir = find_test_results_dir(working_dir)
                except Exception:
                    tr_dir = None
                meta = extract_cycle_time_metadata(working_dir, tr_dir, folder_name=logical_name)
                sns = detect_sns_from_folder(logical_root)
                sn_disp = ", ".join(sns) if sns else (target_sn or logical_name)
                first_sn = sns[0] if sns else (target_sn or "")
                unit_type = infer_unit_type_from_context(
                    folder_name=logical_name,
                    target_sn=first_sn,
                    part_number=meta.get("part_number", ""),
                    test_results_dir=tr_dir,
                    log_path=logical_root,
                )
                print(f"\n  {Color.BRIGHT_CYAN}● Log Unit:{Color.RESET} {Color.WHITE}{logical_name}{Color.RESET}")
                print(f"    ├─ {Color.GRAY}SN / Part Number :{Color.RESET} {Color.BOLD}{sn_disp}{Color.RESET} (PN: {meta['part_number']})")
                print(f"    ├─ {Color.GRAY}Station / User   :{Color.RESET} {meta['station_id']} / {meta['employee_id']} ({meta['script_name']})")
                print(f"    ├─ {Color.GRAY}Start -> End     :{Color.RESET} {meta['local_start_time']}  ➜  {meta['local_end_time']}")
                print(f"    ├─ {Color.GRAY}Total Cycle Time :{Color.RESET} {Color.BRIGHT_GREEN}{meta['cycle_time_short']}{Color.RESET} ({meta['test_duration_raw']} | {meta['cycle_time_seconds']}s)")
                print(f"    ├─ {Color.GRAY}Avocado Active   :{Color.RESET} {Color.BRIGHT_CYAN}{meta['avocado_short']}{Color.RESET} ({meta['avocado_seconds']}s)")
                status_color = Color.BRIGHT_GREEN if meta['test_status'] == "PASS" else Color.BRIGHT_RED
                print(f"    └─ {Color.GRAY}Test Steps       :{Color.RESET} {status_color}{meta['test_status']}{Color.RESET} (Total: {meta['total_steps']} | Pass: {meta['pass_steps']} | Fail: {meta['fail_steps']} | Skip: {meta['skip_steps']})")

                diag_folder = format_unit_folder_name(meta.get("part_number", ""), first_sn) if first_sn else logical_name
                diag_target_dir = os.path.join(output_base if output_base else reports_root, diag_folder)
                if diagnose or meta["test_status"] == "FAIL":
                    diag_lines = analyze_test_failures(working_dir, tr_dir, out_dir=diag_target_dir, warnings=[], force_write=diagnose)
                    if diag_lines:
                        print(f"    {Color.BRIGHT_RED}🔍 Đã tạo báo cáo chẩn đoán lỗi:{Color.RESET} {Color.WHITE}{os.path.join(diag_target_dir, 'ERROR_SUMMARY.txt')}{Color.RESET}")

                results.append({
                    "sn": sn_disp,
                    "unit_type": unit_type,
                    "controller": meta["test_status"],
                    "status": "SUCCESS" if meta["cycle_time_seconds"] > 0 or meta["avocado_seconds"] > 0 else "FAIL",
                    "out_dir": diag_target_dir if os.path.exists(to_long_path(diag_target_dir)) else reports_root,
                    "cycle_time": meta["cycle_time_short"],
                    "metadata": meta,
                    "warnings": [],
                })
        except Exception as e:
            print(f"  {Color.RED}✖ Lỗi phân tích Cycle Time cho {log_path}: {e}{Color.RESET}")

    if results:
        if show_summary is not None:
            show_summary(results)
        if not output_csv_path:
            output_csv_path = os.path.join(reports_root, "Cycle_Time_Summary.csv")
        export_cycle_time_summary_csv(results, output_csv_path)
    return results


def run_batch_extraction(
    batch_items,
    max_workers=4,
    export_csv=True,
    diagnose=False,
    stages=None,
    status_filter=None,
    all_logs=False,
    download_only=False,
    keep_raw_zip=False,
    on_progress: Optional[Callable[[Dict], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    *,
    extract_remote,
    show_summary,
):
    """Run extraction over batch items (Remote IP+SN and Local Folder/Archive) with SSH reuse."""
    from . import extraction_workflows as m_wf

    total = len(batch_items)
    if total == 0:
        print(f"\n{Color.YELLOW}⚠ Danh sách trích xuất trống.{Color.RESET}")
        return []

    effective_workers = min(max(1, int(max_workers or 1)), total)
    mode_tag = f"Đa luồng ({effective_workers} workers)" if effective_workers > 1 else "Tuần tự (1 worker)"
    print(f"\n{Color.BRIGHT_YELLOW}🚀 Bắt đầu trích xuất hàng loạt ({total} mục - {mode_tag})...{Color.RESET}")
    print(f"{Color.GRAY}─────────────────────────────────────────────────────────────────────────────{Color.RESET}")

    indexed_results = [None] * total
    host_locks: Dict[str, threading.Lock] = {}
    host_services: Dict[str, object] = {}
    failed_hosts: Dict[str, str] = {}
    host_cache_lock = threading.Lock()
    done_count = 0
    done_lock = threading.Lock()

    def _get_host_lock(host_ip):
        with host_cache_lock:
            if host_ip not in host_locks:
                host_locks[host_ip] = threading.Lock()
            return host_locks[host_ip]

    def _emit_done(idx, res):
        nonlocal done_count
        with done_lock:
            done_count += 1
            cur = done_count
        if on_progress is not None:
            try:
                on_progress({"phase": "batch_item", "index": idx, "completed": cur, "total": total, "result": res})
            except Exception:
                pass

    def _fail_result(sn, source_target, output_base, err_msg, unit_type="-"):
        return {
            "sn": sn,
            "source_target": source_target,
            "output_base": output_base,
            "unit_type": unit_type,
            "controller": "-",
            "status": "FAIL",
            "error": err_msg,
            "out_dir": "-",
            "cycle_time": "N/A",
            "metadata": {},
            "warnings": [],
        }

    def _worker_task(idx, item):
        log_path, target_sn, item_output_base = item
        output_base = item_output_base if item_output_base else get_default_reports_dir()

        if cancel_event is not None and cancel_event.is_set():
            return idx, _fail_result(target_sn or "N/A", log_path, output_base, "Cancelled")

        if is_remote_ip_target(log_path):
            if not target_sn:
                with _PRINT_LOCK:
                    print(f"\n{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}✖ Thiếu Serial Number cho trạm test IP: {log_path}{Color.RESET}")
                return idx, _fail_result("N/A", log_path, output_base, "Missing Target SN for remote IP")
            try:
                host_ip = expand_ip(log_path, ip_prefix=m_config.DEFAULT_IP_PREFIX)
            except Exception as exc:
                return idx, _fail_result(target_sn, log_path, output_base, str(exc))

            with _get_host_lock(host_ip):
                if host_ip in failed_hosts:
                    err_msg = f"Fail-Fast (máy {host_ip} không phản hồi): {failed_hosts[host_ip]}"
                    with _PRINT_LOCK:
                        print(f"{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}⚡ Bỏ qua nhanh ({host_ip} - {target_sn}): {err_msg}{Color.RESET}")
                    return idx, _fail_result(target_sn, host_ip, output_base, err_msg)

                svc = host_services.get(host_ip)
                if svc is None or not getattr(svc, "is_connected", False):
                    bridge_settings = build_bridge_settings()
                    svc = m_remote_fetcher.SshLogService(
                        host=host_ip,
                        port=m_config.DEFAULT_SSH_PORT,
                        timeout=m_config.SSH_CONNECT_TIMEOUT_SEC,
                        bridge_settings=bridge_settings,
                        show_progress=False,
                    )
                    try:
                        svc.connect()
                        host_services[host_ip] = svc
                    except Exception as conn_exc:
                        failed_hosts[host_ip] = str(conn_exc)
                        with _PRINT_LOCK:
                            print(f"{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}✖ Không thể kết nối máy {host_ip} ({target_sn}): {conn_exc}{Color.RESET}")
                        return idx, _fail_result(target_sn, host_ip, output_base, str(conn_exc))

                try:
                    remote_out_base = (item_output_base or None) if download_only else output_base
                    rem_results = extract_remote(
                        raw_ip=host_ip,
                        raw_sn=target_sn,
                        output_base_raw=remote_out_base,
                        latest_n=1,
                        keep_raw_zip=keep_raw_zip,
                        diagnose=diagnose,
                        interactive=False,
                        export_csv=False,
                        ssh_service=svc,
                        stages=stages,
                        status_filter=status_filter,
                        all_logs=all_logs,
                        download_only=download_only,
                    )
                    res_item = rem_results[0] if rem_results else _fail_result(target_sn, host_ip, output_base, "No result returned")
                    return idx, res_item
                except Exception as e:
                    with _PRINT_LOCK:
                        print(f"{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}✖ Lỗi kết nối/trích xuất từ xa ({host_ip} - {target_sn}): {e}{Color.RESET}")
                    return idx, _fail_result(target_sn, host_ip, output_base, str(e))

        if not target_sn:
            sns = m_wf.detect_sns_from_folder(log_path)
            target_sn = sns[0] if sns else ""
        if not target_sn:
            with _PRINT_LOCK:
                print(f"\n{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}✖ Không thể nhận diện Target SN cho: {log_path}{Color.RESET}")
            return idx, _fail_result("N/A", log_path, output_base, "Missing Target SN")

        try:
            res = m_wf.process_single_extraction(log_path, target_sn, output_base, quiet=(effective_workers > 1), diagnose=diagnose)
            res["source_target"] = log_path
            res["output_base"] = output_base
            with _PRINT_LOCK:
                print(f"{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.BRIGHT_GREEN}✔ Hoàn tất SN {res['sn']}{Color.RESET} ({res['unit_type']} - {res['controller']}) │ Cycle Time: {Color.BRIGHT_CYAN}{res.get('cycle_time', 'N/A')}{Color.RESET} ➜ {Color.GRAY}{res['out_dir']}{Color.RESET}")
                for w in res.get("warnings", []):
                    print(f"      {Color.YELLOW}⚠ Cảnh báo: {w}{Color.RESET}")
            return idx, res
        except Exception as e:
            with _PRINT_LOCK:
                print(f"{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} {Color.RED}✖ Lỗi khi trích xuất SN {target_sn}: {e}{Color.RESET}")
            unit_type = infer_unit_type_from_context(target_sn=target_sn, log_path=log_path)
            return idx, _fail_result(target_sn, log_path, output_base, str(e), unit_type=unit_type)

    try:
        if effective_workers == 1:
            for idx, item in enumerate(batch_items, 1):
                print(f"\n{Color.BRIGHT_CYAN}[{idx}/{total}]{Color.RESET} Đang xử lý: {Color.GRAY}{item[0]}{Color.RESET}")
                _, res = _worker_task(idx, item)
                indexed_results[idx - 1] = res
                _emit_done(idx, res)
        else:
            work_q: queue.Queue = queue.Queue()
            for idx, item in enumerate(batch_items, 1):
                work_q.put((idx, item))

            def _thread_runner():
                while True:
                    try:
                        idx, item = work_q.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        r_idx, res = _worker_task(idx, item)
                        indexed_results[r_idx - 1] = res
                        _emit_done(r_idx, res)
                    finally:
                        work_q.task_done()

            threads = [threading.Thread(target=_thread_runner, daemon=True) for _ in range(effective_workers)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
    finally:
        for svc in host_services.values():
            try:
                svc.disconnect()
            except Exception:
                pass

    results = [r for r in indexed_results if r is not None]
    show_summary(results)

    if export_csv and results:
        first_out = next((r.get("out_dir") for r in results if r.get("out_dir") and r.get("out_dir") != "-"), None)
        csv_dir = os.path.dirname(first_out.rstrip("\\/")) if first_out else get_default_reports_dir()
        export_cycle_time_summary_csv(results, os.path.join(csv_dir, "Cycle_Time_Summary.csv"))
        retry_path = export_retry_csv(results, csv_dir)
        if retry_path:
            print(f"   {Color.YELLOW}📋 Đã xuất danh sách lỗi để chạy lại tại: {from_long_path(str(retry_path))}{Color.RESET}")

    return results
