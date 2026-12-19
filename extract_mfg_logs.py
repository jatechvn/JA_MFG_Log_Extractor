import os
import sys
import csv
import json
import argparse

# Preserve the original entrypoint imports for existing callers.
from module.cli_ui import (
    print_header as _print_header,
    print_batch_summary_table,
    open_native_path_dialog,
    get_clipboard_text,
    get_sn_from_clipboard,
    safe_input,
    prompt_path_with_browse,
    get_single_key_choice,
    prompt_post_extraction_actions,
    _format_station_cell,
    render_station_ip_map_lines,
    prompt_ip_with_station_map,
    run_remote_interactive_mode as _run_remote_interactive_mode,
    run_fleet_interactive_mode as _run_fleet_interactive_mode,
    run_interactive_menu_once as _run_interactive_menu_once,
)
from module.fleet_scanner import process_fleet_extraction as _process_fleet_extraction
from module.console_style import Color
from module.extract_basic import extract_chassis_vpd, extract_fw, extract_vpd
from module.extract_chassis_2u12 import (
    CHASSIS_2U12_PART_NUMBERS,
    CHASSIS_2U24_PART_NUMBERS,
    CHASSIS_2U12_REPORT_NAME,
    check_is_chassis_2u12,
    check_is_chassis_2u24,
    detect_chassis_2u12_pn,
    detect_chassis_2u24_pn,
    extract_chassis_2u12_vpd,
    extract_chassis_2u12_logs,
    extract_chassis_2u24_vpd,
    extract_chassis_2u24_logs,
)
from module.extract_chassis_5u import (
    check_is_chassis_5u_dell,
    detect_chassis_5u_pn,
    find_chassis_5u_fw_step_dir,
    extract_chassis_5u_midplane_validation,
    strip_5u_log_code,
    extract_7pntn_fan_fw,
    extract_7pntn_wwn,
    extract_7pntn_fan_vpd,
    extract_7pntn_customer_validation,
    extract_chassis_5u_dell_logs,
)
from module.extract_fan_5u import (
    FAN_5U_11JVX_PART_NUMBER,
    FAN_5U_REPORT_NAME,
    check_is_fan_5u_11jvx,
    extract_fan_5u_11jvx_logs,
)
from module.extract_iom_6ghwj import (
    IOM_6GHWJ_PART_NUMBER,
    IOM_XR0PC_PART_NUMBER,
    IOM_ME5_EBOD_PART_NUMBERS,
    IOM_6GHWJ_REPORT_NAME,
    check_is_iom_6ghwj,
    check_is_iom_xr0pc,
    detect_iom_me5_pn,
    detect_iom_6ghwj_controller_from_vpd,
    extract_iom_6ghwj_vpd49,
    extract_iom_6ghwj_logs,
    extract_iom_xr0pc_logs,
)
from module.extract_juno import extract_chassis_4u_logs
from module.extract_p61070 import (
    P61070_PART_NUMBER,
    P61070_CLI_REPORT_NAME,
    P61070_RAW_REPORT_NAME,
    check_is_p61070,
    detect_p61070_controller,
    extract_p61070_logs,
    render_p61070_cli_report,
    render_p61070_raw_report,
)
from module.extract_p61071 import (
    P61071_PART_NUMBER,
    P61071_CLI_REPORT_NAME,
    P61071_RAW_REPORT_NAME,
    P61071_UNIT_TYPE,
    check_is_p61071,
    detect_p61071_controller,
    extract_p61071_logs,
    render_p61071_cli_report,
    render_p61071_raw_report,
)
from module.extract_p61073 import (
    P61073_PART_NUMBER,
    P61073_CLI_REPORT_NAME,
    P61073_RAW_REPORT_NAME,
    P61073_UNIT_TYPE,
    check_is_p61073,
    detect_p61073_controller,
    extract_p61073_logs,
    render_p61073_cli_report,
    render_p61073_raw_report,
)
from module.extract_p71558 import (
    P71558_PART_NUMBER,
    P71558_CLI_REPORT_NAME,
    P71558_RAW_REPORT_NAME,
    P71558_UNIT_TYPE,
    check_is_p71558,
    detect_p71558_controller,
    extract_p71558_logs,
    render_p71558_cli_report,
    render_p71558_raw_report,
)
from module.extract_s1h41 import (
    S1H41_PART_NUMBER,
    S1H41_CLI_REPORT_NAME,
    S1H41_RAW_REPORT_NAME,
    check_is_s1h41,
    validate_s1h41_target_sn,
    extract_s1h41_logs,
    render_s1h41_cli_report,
    render_s1h41_raw_report,
)
from module.extract_s1h42 import (
    S1H42_PART_NUMBER,
    S1H42_CLI_REPORT_NAME,
    S1H42_RAW_REPORT_NAME,
    check_is_s1h42,
    validate_s1h42_target_sn,
    extract_s1h42_logs,
    render_s1h42_cli_report,
    render_s1h42_raw_report,
)
from module.extract_s1h44 import (
    S1H44_PART_NUMBER,
    S1H44_CLI_REPORT_NAME,
    S1H44_RAW_REPORT_NAME,
    check_is_s1h44,
    validate_s1h44_target_sn,
    extract_s1h44_logs,
    render_s1h44_cli_report,
    render_s1h44_raw_report,
)
from module.extract_s1h47 import (
    S1H47_PART_NUMBER,
    S1H47_CLI_REPORT_NAME,
    S1H47_RAW_REPORT_NAME,
    check_is_s1h47,
    validate_s1h47_target_sn,
    extract_s1h47_logs,
    render_s1h47_cli_report,
    render_s1h47_raw_report,
)
from module.extract_s1h48 import (
    S1H48_PART_NUMBER,
    S1H48_CLI_REPORT_NAME,
    S1H48_RAW_REPORT_NAME,
    check_is_s1h48,
    validate_s1h48_target_sn,
    extract_s1h48_logs,
    render_s1h48_cli_report,
    render_s1h48_raw_report,
)
from module.extract_s1h54 import (
    S1H54_PART_NUMBER,
    S1H54_UNIT_TYPE,
    S1H55_PART_NUMBER,
    S1H55_UNIT_TYPE,
    check_is_s1h54,
    check_is_s1h55,
    detect_s1h54_family_pn,
    extract_s1h54_fw_summary,
    extract_s1h54_step06_blocks,
    extract_s1h54_step07_blocks,
    validate_s1h54_target_sn,
    extract_s1h54_logs,
    extract_s1h55_logs,
)
from module.extract_s3t80 import (
    S3T80_PART_NUMBER,
    S3T80_CLI_REPORT_NAME,
    S3T80_RAW_REPORT_NAME,
    check_is_s3t80,
    validate_s3t80_target_sn,
    extract_s3t80_logs,
    render_s3t80_cli_report,
    render_s3t80_raw_report,
)
from module.extract_psu import (
    check_is_psu,
    check_is_psu_dyjw5,
    detect_psu_model_info,
    detect_psu_unit_id,
    extract_psu_dyjw5,
    extract_psu_logs,
)
from module.extract_rpc73 import (
    _RPC73_REVISION_HEADER,
    check_is_iom_rpc73,
    find_rpc73_fw_step_dir,
    extract_rpc73_revision_vpd,
    detect_rpc73_controller_from_vpd,
    extract_iom_rpc73,
)
from module.extraction_workflows import (
    _PRINT_LOCK,
    detect_sns_from_folder,
    determine_controller,
    is_remote_ip_target,
    process_remote_extraction as _process_remote_extraction,
    process_single_extraction,
    run_batch_extraction as _run_batch_extraction,
)
from module.log_io import (
    to_long_path,
    from_long_path,
    get_script_dir,
    get_log_package_pn,
    get_default_reports_dir,
    get_default_downloads_dir,
    find_step_dir,
    clean_log_lines,
    write_extracted_file,
    resolve_output_paths,
    format_report_filename,
    format_unit_folder_name,
    is_archive_path,
    strip_archive_ext,
    find_test_results_dir,
    get_log_unit_root,
    _should_extract_archive_member,
    prepare_log_input_source,
)
from module.reporting import (
    format_seconds_short,
    parse_duration_string,
    extract_cycle_time_metadata,
    validate_extracted_reports,
    analyze_test_failures,
    compare_with_golden_sample,
    export_cycle_time_summary_csv,
)


APP_NAME = "JA_MFG_Log_Extractor"
APP_TITLE = "CÔNG CỤ TRÍCH XUẤT LOG TỰ ĐỘNG (IO, CHASSIS & PSU UNITS)"
APP_VERSION = "1.8.8"
APP_BUILD = "0"

# Enable ANSI escape sequences on Windows console
if sys.platform == 'win32':
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
            sys.stdin.reconfigure(encoding='utf-8')
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # ENABLE_PROCESSED_OUTPUT (1) | ENABLE_WRAP_AT_EOL_OUTPUT (2) | ENABLE_VIRTUAL_TERMINAL_PROCESSING (4)
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

def print_header():
    """Display the CLI banner with the current app metadata."""
    return _print_header(APP_TITLE, APP_VERSION)

def generate_sample_csv(output_csv_path="mau_danh_sach_log.csv"):
    """
    Generate a template CSV file for batch log processing in the script's directory.
    Supports both Remote IP (via Bridge 172.21.168.241) and Local Folder/Archive paths.
    """
    if not os.path.isabs(output_csv_path):
        script_dir = get_script_dir()
        abs_csv = os.path.join(script_dir, output_csv_path)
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
        [r"D:\JA_TESTER\LOGS_ANL\IO\rbod_fin2_test_uut0_TD214_SAFVN2628836122_SAFVN262883610F_20260717-053125", "SAFVN262883610F", ""]
    ]
    with open(abs_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(sample_content)
    print(f"\n{Color.BRIGHT_GREEN}✔ Đã tạo thành công file CSV mẫu tại:{Color.RESET}\n  {Color.BOLD}{Color.WHITE}➜ {abs_csv}{Color.RESET}\n")
    return abs_csv

def parse_csv_file(csv_path):
    """
    Parse CSV or TXT file into list of batch items: (log_path_or_ip, target_sn, output_base_dir)
    """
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
    """
    Scan parent folder for subdirectories or standalone archives containing raw test logs.
    Returns list of items: (log_path, target_sn, output_base)
    By default, output_base points to <App_Dir>/reports and applies smart dedup/filtering
    per SN (rbod_fin2/jbod_cto + PASS + latest, preserving unknown-metadata local fixtures).
    """
    abs_parent = os.path.abspath(parent_folder.strip(' "\' \t\r\n'))
    if not os.path.exists(to_long_path(abs_parent)):
        raise FileNotFoundError(f"Thư mục hoặc file không tồn tại: {from_long_path(abs_parent)}")

    found_items = []

    if is_archive_path(abs_parent):
        target_dirs = [abs_parent]
    else:
        def check_is_direct_log_unit(path):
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

        if check_is_direct_log_unit(abs_parent):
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

        # For IO/PSU units with 2 SNs, process both units automatically!
        if len(detected_sns) == 2 and not (detected_sns[0].startswith("SGF") or detected_sns[0].startswith("FVB")):
            found_items.append((log_dir, detected_sns[0], default_base))
            found_items.append((log_dir, detected_sns[1], default_base))
        else:
            for sn in detected_sns:
                found_items.append((log_dir, sn, default_base))

    if dedup_latest and not all_logs and found_items:
        from module import config as m_config
        from module.log_finder import (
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


def run_cycle_time_analysis(batch_items, output_csv_path=None, diagnose=False):
    """
    Fast Cycle Time & Test Metadata analysis across one or more log folders/archives
    without extracting full FW/VPD reports.
    Saves Cycle_Time_Summary.csv into <App_Dir>/reports/Cycle_Time_Summary.csv by default.
    """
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
                unit_type = (
                    "Chassis 4U" if first_sn.startswith("FVB") else
                    ("Fan 5U" if check_is_fan_5u_11jvx(tr_dir, logical_name, meta.get("part_number", "")) else
                     ("Chassis 5U" if ("W47DG" in logical_root or "5U_Dell" in logical_root or "5U84" in logical_root or "F8JVR" in logical_root or str(meta.get("part_number", "")).strip().upper() in ("W47DG", "7PNTN", "F8JVR")) else
                     ("Chas 2U12" if check_is_chassis_2u12(tr_dir, logical_name, meta.get("part_number", "")) else
                     ("Chas 2U24" if check_is_chassis_2u24(tr_dir, logical_name, meta.get("part_number", "")) else
                     ("Chas S1H55" if check_is_s1h55(logical_name, meta.get("part_number", ""), test_results_dir=tr_dir) else
                     ("Chas S1H54" if check_is_s1h54(logical_name, meta.get("part_number", ""), test_results_dir=tr_dir) else
                     ("Chassis" if first_sn.startswith("SGF") else
                      ("PSU" if first_sn.startswith("PM") else
                       ("Chas S1H41" if check_is_s1h41(logical_name, meta.get("part_number", "")) else
                        ("Chas S1H42" if check_is_s1h42(logical_name, meta.get("part_number", "")) else
                         ("Chas S1H44" if check_is_s1h44(logical_name, meta.get("part_number", "")) else
                          ("Chas S1H47" if check_is_s1h47(logical_name, meta.get("part_number", "")) else
                           ("Chas S1H48" if check_is_s1h48(logical_name, meta.get("part_number", "")) else
                            ("Chas S3T80" if check_is_s3t80(logical_name, meta.get("part_number", "")) else
                             ("IO P61070" if check_is_p61070(logical_name, meta.get("part_number", "")) else
                              ("IO P61071" if check_is_p61071(logical_name, meta.get("part_number", "")) else
                               ("IO P61073" if check_is_p61073(logical_name, meta.get("part_number", "")) else
                                ("IO P71558" if check_is_p71558(logical_name, meta.get("part_number", "")) else
                                 ("IOM 6GHWJ" if check_is_iom_6ghwj(tr_dir, logical_name, meta.get("part_number", "")) else
                                  ("IOM XR0PC" if check_is_iom_xr0pc(tr_dir, logical_name, meta.get("part_number", "")) else "IO"))))))))))))))))))))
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
                    "warnings": []
                })
        except Exception as e:
            print(f"  {Color.RED}✖ Lỗi phân tích Cycle Time cho {log_path}: {e}{Color.RESET}")

    if results:
        print_batch_summary_table(results)
        if not output_csv_path:
            output_csv_path = os.path.join(reports_root, "Cycle_Time_Summary.csv")
        export_cycle_time_summary_csv(results, output_csv_path)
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
):
    """Run remote extraction with the CLI's input and summary functions."""
    return _process_remote_extraction(
        raw_ip=raw_ip,
        raw_sn=raw_sn,
        output_base_raw=output_base_raw,
        latest_n=latest_n,
        max_days=max_days,
        remote_path=remote_path,
        ssh_user=ssh_user,
        ssh_password=ssh_password,
        ssh_port=ssh_port,
        connection_mode=connection_mode,
        bridge_host=bridge_host,
        bridge_user=bridge_user,
        bridge_password=bridge_password,
        bridge_transport=bridge_transport,
        keep_raw_zip=keep_raw_zip,
        diagnose=diagnose,
        interactive=interactive,
        export_csv=export_csv,
        custom_csv_path=custom_csv_path,
        list_only=list_only,
        ssh_service=ssh_service,
        stages=stages,
        status_filter=status_filter,
        all_logs=all_logs,
        download_only=download_only,
        fallback_if_no_match=fallback_if_no_match,
        read_input=safe_input,
        show_summary=print_batch_summary_table,
    )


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
):
    """Run the batch workflow through the CLI's remote handler and summary."""
    return _run_batch_extraction(
        batch_items,
        max_workers=max_workers,
        export_csv=export_csv,
        diagnose=diagnose,
        stages=stages,
        status_filter=status_filter,
        all_logs=all_logs,
        download_only=download_only,
        keep_raw_zip=keep_raw_zip,
        extract_remote=process_remote_extraction,
        show_summary=print_batch_summary_table,
    )


def run_remote_interactive_mode():
    """Run the remote menu with the CLI's extraction adapter."""
    return _run_remote_interactive_mode(extract_remote=process_remote_extraction)


def process_fleet_extraction(
    raw_scope,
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
    stages=None,
    status_filter=None,
    all_logs=False,
    download_only=False,
    scan_timeout=None,
    max_workers=None,
    ssh_service_cls=None,
):
    """Run multi-station fleet scan & extraction with CLI input/summary adapters."""
    kwargs = dict(
        raw_scope=raw_scope,
        raw_sn=raw_sn,
        output_base_raw=output_base_raw,
        latest_n=latest_n,
        max_days=max_days,
        remote_path=remote_path,
        ssh_user=ssh_user,
        ssh_password=ssh_password,
        ssh_port=ssh_port,
        connection_mode=connection_mode,
        bridge_host=bridge_host,
        bridge_user=bridge_user,
        bridge_password=bridge_password,
        bridge_transport=bridge_transport,
        keep_raw_zip=keep_raw_zip,
        diagnose=diagnose,
        interactive=interactive,
        export_csv=export_csv,
        custom_csv_path=custom_csv_path,
        list_only=list_only,
        stages=stages,
        status_filter=status_filter,
        all_logs=all_logs,
        download_only=download_only,
        scan_timeout=scan_timeout,
        max_workers=max_workers,
        read_input=safe_input,
        show_summary=print_batch_summary_table,
    )
    if ssh_service_cls is not None:
        kwargs["ssh_service_cls"] = ssh_service_cls
    return _process_fleet_extraction(**kwargs)


def run_fleet_interactive_mode():
    """Run the fleet scan menu with the CLI's extraction adapter."""
    return _run_fleet_interactive_mode(extract_fleet=process_fleet_extraction)


def run_interactive_menu_once():
    """Connect one interactive menu pass to the CLI actions."""
    return _run_interactive_menu_once(
        show_header=print_header,
        run_remote=run_remote_interactive_mode,
        run_batch_extraction=run_batch_extraction,
        generate_sample_csv=generate_sample_csv,
        parse_csv_file=parse_csv_file,
        scan_parent_folder_for_logs=scan_parent_folder_for_logs,
        run_cycle_time_analysis=run_cycle_time_analysis,
        run_fleet=run_fleet_interactive_mode,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Trích xuất log sản xuất tự động cho IO (FW.txt, VPD.txt), PSU, và Chassis (<SN>.txt) qua Indirect Bridge (172.21.168.241 -> 172.19.*.*) hoặc Local kèm phân tích Cycle Time."
    )
    parser.add_argument("--ip", required=False, default=None, help="Remote test station IP or 2-octet shorthand (e.g. 116.174, 116182, 172.19.116.174, 172.21.168.241).")
    parser.add_argument("--sn", required=False, default=None, help="Serial number(s) to search on remote test station (comma-separated, e.g. SN1,SN2).")
    parser.add_argument("--latest", type=int, required=False, default=None, help="Automatically pick the N newest matching logs on remote host (e.g. --latest 1).")
    parser.add_argument("--days", type=float, required=False, default=None, help="Filter remote logs modified within the last N days.")
    parser.add_argument("--remote-path", required=False, default=None, help="Remote base path to scan (default auto-detects /CTP/logs/test/ or D:/).")
    parser.add_argument("--ssh-user", required=False, default=None, help="Override SSH username.")
    parser.add_argument("--ssh-password", required=False, default=None, help="Override SSH password.")
    parser.add_argument("--ssh-port", type=int, required=False, default=None, help="Override SSH port (default: 22).")
    parser.add_argument("--connection", choices=["auto", "direct", "bridge"], required=False, default=None, help="Connection mode: auto, direct, or bridge.")
    parser.add_argument("--bridge-host", required=False, default=None, help="Override jump-host bridge IP (default from config.json: 172.21.168.241).")
    parser.add_argument("--bridge-user", required=False, default=None, help="Override bridge username.")
    parser.add_argument("--bridge-password", required=False, default=None, help="Override bridge password.")
    parser.add_argument("--bridge-transport", choices=["auto", "ssh", "winrm"], required=False, default=None, help="Bridge transport protocol: auto, ssh, or winrm.")
    parser.add_argument("--keep-raw-zip", action="store_true", help="Also retain the full raw .zip log archive in <App_Dir>/downloads/<IP>/.")
    parser.add_argument("--list-only", action="store_true", help="Only list matching remote log packages with PASS/FAIL & MES end time without downloading/extracting.")
    parser.add_argument("--stage", required=False, default=None, help="Filter remote logs by stage(s), comma-separated (default from config.json: rbod_fin2,jbod_cto; use 'all' for any stage).")
    parser.add_argument("--status", type=str.lower, choices=["pass", "fail", "run", "all"], required=False, default=None, help="Filter remote logs by test result status (default from config.json: pass; --diagnose relaxes default to all).")
    parser.add_argument("--all-logs", action="store_true", help="Disable default stage/PASS filters and show/fetch all matching logs.")
    parser.add_argument("--download-only", action="store_true", help="Download matching full remote log archive(s) to <App_Dir>/downloads/<IP>/ (or --output-dir) without extracting reports.")
    parser.add_argument("--fleet-scan", nargs="?", const="all", default=None, help="Scan multiple stations to auto-locate SN(s) without remembering IP (e.g. --fleet-scan, --fleet-scan line3, --fleet-scan 172-195).")
    parser.add_argument("--scan-timeout", type=int, required=False, default=None, help="Per-station connect/scan timeout in seconds for --fleet-scan (default: 5).")
    parser.add_argument("--input-dir", required=False, default=None, help="Path to local raw test log directory or archive (.zip/.tar.gz/.tar.xz).")
    parser.add_argument("--target-sn", required=False, default=None, help="Target serial number (e.g. SAFVN..., SGFVN..., FVB..., PM...).")
    parser.add_argument("--output-dir", required=False, default=None, help="Path to output base directory (default: <App_Dir>/reports).")
    parser.add_argument("--batch-dir", required=False, default=None, help="Path to parent folder containing multiple raw log subfolders/archives.")
    parser.add_argument("--csv-file", required=False, default=None, help="Path to CSV/TXT file containing list of logs (supports both Remote IP and Local Path).")
    parser.add_argument("--generate-csv-template", action="store_true", help="Generate sample CSV input file.")
    parser.add_argument("--cycle-time", action="store_true", help="Analyze and export Cycle Time & Test Metadata only.")
    parser.add_argument("--diagnose", action="store_true", help="Force root-cause failure diagnosis (ERROR_SUMMARY.txt) when FAIL steps exist.")
    parser.add_argument("--verify-sample", required=False, default=None, help="Compare extracted output folder against a Golden Sample folder byte-for-byte.")
    parser.add_argument("--workers", type=int, default=4, help="Number of worker threads for batch extraction (default: 4).")
    parser.add_argument("--export-summary-csv", required=False, default=None, help="Custom path to export Cycle_Time_Summary.csv.")
    parser.add_argument("--in-terminal", action="store_true", help=argparse.SUPPRESS)

    args = parser.parse_args()

    if args.generate_csv_template:
        generate_sample_csv("mau_danh_sach_log.csv")
        return

    # Standalone Golden Sample verification without extraction
    if args.verify_sample and args.output_dir and not args.input_dir and not args.ip:
        all_ok, _ = compare_with_golden_sample(args.output_dir, args.verify_sample)
        if not all_ok:
            sys.exit(1)
        return

    # Remote IP + SN Extraction Mode (Direct or via Indirect Bridge 172.21.168.241 -> 172.19.*.*)
    if args.ip:
        raw_sn = args.sn or args.target_sn
        if not raw_sn:
            print(f"{Color.RED}✖ Vui lòng truyền --sn (hoặc --target-sn) khi kết nối tới trạm test --ip {args.ip}.{Color.RESET}")
            sys.exit(1)
        try:
            results = process_remote_extraction(
                raw_ip=args.ip,
                raw_sn=raw_sn,
                output_base_raw=args.output_dir,
                latest_n=args.latest,
                max_days=args.days,
                remote_path=args.remote_path,
                ssh_user=args.ssh_user,
                ssh_password=args.ssh_password,
                ssh_port=args.ssh_port,
                connection_mode=args.connection,
                bridge_host=args.bridge_host,
                bridge_user=args.bridge_user,
                bridge_password=args.bridge_password,
                bridge_transport=args.bridge_transport,
                keep_raw_zip=args.keep_raw_zip,
                diagnose=args.diagnose,
                interactive=(args.latest is None and not args.list_only and sys.stdin.isatty()),
                export_csv=not args.list_only,
                custom_csv_path=args.export_summary_csv,
                list_only=args.list_only,
                stages=args.stage,
                status_filter=args.status,
                all_logs=args.all_logs,
                download_only=args.download_only,
            )
        except Exception as exc:
            print(f"{Color.RED}✖ Lỗi kết nối/trích xuất từ xa: {exc}{Color.RESET}")
            sys.exit(1)

        if not results or any(r.get("status") != "SUCCESS" for r in results):
            sys.exit(1)
        if args.verify_sample and results and not args.download_only:
            all_ok, _ = compare_with_golden_sample(results[0]["out_dir"], args.verify_sample)
            if not all_ok:
                sys.exit(1)
        return

    # Multi-station Fleet Scan Mode (no IP needed)
    if args.fleet_scan:
        raw_sn = args.sn or args.target_sn
        if not raw_sn:
            print(f"{Color.RED}✖ Vui lòng truyền --sn (hoặc --target-sn) khi chạy --fleet-scan.{Color.RESET}")
            sys.exit(1)
        try:
            results = process_fleet_extraction(
                raw_scope=args.fleet_scan,
                raw_sn=raw_sn,
                output_base_raw=args.output_dir,
                latest_n=args.latest,
                max_days=args.days,
                remote_path=args.remote_path,
                ssh_user=args.ssh_user,
                ssh_password=args.ssh_password,
                ssh_port=args.ssh_port,
                connection_mode=args.connection,
                bridge_host=args.bridge_host,
                bridge_user=args.bridge_user,
                bridge_password=args.bridge_password,
                bridge_transport=args.bridge_transport,
                keep_raw_zip=args.keep_raw_zip,
                diagnose=args.diagnose,
                interactive=(args.latest is None and not args.list_only and sys.stdin.isatty()),
                export_csv=not args.list_only,
                custom_csv_path=args.export_summary_csv,
                list_only=args.list_only,
                stages=args.stage,
                status_filter=args.status,
                all_logs=args.all_logs,
                download_only=args.download_only,
                scan_timeout=args.scan_timeout,
                max_workers=args.workers,
            )
        except Exception as exc:
            print(f"{Color.RED}✖ Lỗi quét đa trạm: {exc}{Color.RESET}")
            sys.exit(1)

        if not results or any(r.get("status") != "SUCCESS" for r in results):
            sys.exit(1)
        if args.verify_sample and results and not args.download_only:
            all_ok, _ = compare_with_golden_sample(results[0]["out_dir"], args.verify_sample)
            if not all_ok:
                sys.exit(1)
        return

    # Fast Cycle Time analysis mode
    if args.cycle_time:
        target = args.batch_dir or args.input_dir
        if not target:
            print(f"{Color.RED}✖ Vui lòng truyền --input-dir hoặc --batch-dir khi dùng --cycle-time.{Color.RESET}")
            sys.exit(1)
        ct_all_logs = args.all_logs or (args.stage is None and args.status is None)
        items = scan_parent_folder_for_logs(
            target,
            default_output_base=args.output_dir,
            stages=args.stage,
            status_filter=args.status,
            all_logs=ct_all_logs,
            dedup_latest=not ct_all_logs,
        )
        if not items:
            items = [(target, args.target_sn or args.sn or "", args.output_dir or get_default_reports_dir())]
        run_cycle_time_analysis(items, output_csv_path=args.export_summary_csv, diagnose=args.diagnose)
        return

    # Non-interactive CLI flags for batch execution
    if args.csv_file:
        batch_items = parse_csv_file(args.csv_file)
        if args.output_dir:
            batch_items = [(lp, tsn, ob or args.output_dir) for lp, tsn, ob in batch_items]
        results = run_batch_extraction(
            batch_items,
            max_workers=args.workers,
            export_csv=(not args.export_summary_csv),
            diagnose=args.diagnose,
            stages=args.stage,
            status_filter=args.status,
            all_logs=args.all_logs,
            download_only=args.download_only,
            keep_raw_zip=args.keep_raw_zip,
        )
        if args.export_summary_csv:
            export_cycle_time_summary_csv(results, args.export_summary_csv)
        return

    if args.batch_dir:
        eff_batch_status = "all" if (args.diagnose and args.status is None) else args.status
        batch_items = scan_parent_folder_for_logs(
            args.batch_dir,
            default_output_base=args.output_dir,
            stages=args.stage,
            status_filter=eff_batch_status,
            all_logs=args.all_logs,
        )
        results = run_batch_extraction(batch_items, max_workers=args.workers, export_csv=(not args.export_summary_csv), diagnose=args.diagnose)
        if args.export_summary_csv:
            export_cycle_time_summary_csv(results, args.export_summary_csv)
        return

    # Non-interactive single unit mode (supports auto-detecting target_sn if omitted)
    if args.input_dir:
        target_sn = args.target_sn or args.sn
        if not target_sn:
            sns = detect_sns_from_folder(args.input_dir)
            if sns:
                target_sn = sns[0]
        if not target_sn:
            print(f"{Color.RED}✖ Không thể tự động nhận diện Target SN từ '{args.input_dir}'. Vui lòng truyền --target-sn.{Color.RESET}")
            sys.exit(1)
        res = process_single_extraction(args.input_dir, target_sn, args.output_dir, diagnose=args.diagnose)
        print_batch_summary_table([res])
        if args.export_summary_csv:
            export_cycle_time_summary_csv([res], args.export_summary_csv)
        if args.verify_sample:
            all_ok, _ = compare_with_golden_sample(res["out_dir"], args.verify_sample)
            if not all_ok:
                sys.exit(1)
        return

    # Interactive Menu Loop
    while True:
        last_out_dir = run_interactive_menu_once()
        if not prompt_post_extraction_actions(last_out_dir):
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Color.YELLOW}[!] Thao tác đã bị hủy bởi người dùng (Ctrl+C).{Color.RESET}\n")
        sys.exit(0)

