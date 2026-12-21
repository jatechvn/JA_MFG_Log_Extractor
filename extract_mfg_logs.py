import argparse
import sys

from module.batch_workflow import (
    generate_sample_csv,
    parse_csv_file,
    run_cycle_time_analysis as _run_cycle_time_analysis,
    scan_parent_folder_for_logs,
)
from module.console_style import Color
from module.extract_chassis_5u import (
    check_is_chassis_5u_dell,
    extract_7pntn_customer_validation,
    extract_7pntn_fan_fw,
    extract_7pntn_fan_vpd,
    extract_7pntn_wwn,
    extract_chassis_5u_midplane_validation,
    strip_5u_log_code,
)
from module.extract_rpc73 import (
    detect_rpc73_controller_from_vpd,
    extract_rpc73_revision_vpd,
)
from module.extraction_workflows import (
    detect_sns_from_folder,
    process_remote_extraction as _process_remote_extraction,
    process_single_extraction,
    run_batch_extraction as _run_batch_extraction,
)
from module.fleet_scanner import process_fleet_extraction as _process_fleet_extraction
from module.log_io import (
    clean_log_lines,
    find_test_results_dir,
    format_report_filename,
    format_unit_folder_name,
    from_long_path,
    get_default_reports_dir,
    get_log_package_pn,
    resolve_output_paths,
    to_long_path,
)
from module.log_table_format import print_batch_summary_table
from module.reporting import (
    compare_with_golden_sample,
    export_cycle_time_summary_csv,
    extract_cycle_time_metadata,
    validate_extracted_reports,
)

APP_NAME = "JA_MFG_Log_Extractor"
APP_TITLE = "CÔNG CỤ TRÍCH XUẤT LOG TỰ ĐỘNG (IO, CHASSIS & PSU UNITS)"
APP_VERSION = "1.9.4"
APP_BUILD = "0"

# Enable UTF-8 & ANSI escape sequences on Windows console
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
            sys.stdin.reconfigure(encoding="utf-8")
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # ENABLE_PROCESSED_OUTPUT (1) | ENABLE_WRAP_AT_EOL_OUTPUT (2) | ENABLE_VIRTUAL_TERMINAL_PROCESSING (4)
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass


def safe_input(prompt_text="", default=""):
    """Safely read input from stdin, returning default on EOFError or exception."""
    try:
        val = input(prompt_text)
        return val.strip(' "\' \t\r\n')
    except (EOFError, Exception):
        print()
        return default


def run_cycle_time_analysis(batch_items, output_csv_path=None, diagnose=False):
    """Fast Cycle Time & Test Metadata analysis across one or more log folders/archives."""
    return _run_cycle_time_analysis(
        batch_items,
        output_csv_path=output_csv_path,
        diagnose=diagnose,
        show_summary=print_batch_summary_table,
    )


def process_remote_extraction(*args, **kwargs):
    """Run remote extraction with dynamic safe_input and summary adapters."""
    kwargs.setdefault("read_input", safe_input)
    kwargs.setdefault("show_summary", print_batch_summary_table)
    return _process_remote_extraction(*args, **kwargs)


def run_batch_extraction(*args, **kwargs):
    """Run the batch workflow through the headless remote handler and summary."""
    kwargs.setdefault("extract_remote", process_remote_extraction)
    kwargs.setdefault("show_summary", print_batch_summary_table)
    return _run_batch_extraction(*args, **kwargs)


def process_fleet_extraction(*args, **kwargs):
    """Run multi-station fleet scan & extraction with dynamic input/summary adapters."""
    kwargs.setdefault("read_input", safe_input)
    kwargs.setdefault("show_summary", print_batch_summary_table)
    if "ssh_service_cls" in kwargs and kwargs["ssh_service_cls"] is None:
        del kwargs["ssh_service_cls"]
    return _process_fleet_extraction(*args, **kwargs)


def _ensure_cli_mes_session(force_browser: bool = False):
    from module.mes_browser import capture_mes_credentials_via_browser
    from module.mes_client import MesError, MesSessionManager

    mes = MesSessionManager()
    if not force_browser and mes.ensure_authenticated() and mes.verify_session():
        st = mes.get_status(verify=False)
        print(f"{Color.GREEN}✓ Đang dùng phiên CloudMES: {st.get('account') or st.get('username') or 'MES'}{Color.RESET}")
        return mes

    creds = capture_mes_credentials_via_browser(
        wait_login_sec=120.0,
        launch_if_needed=True,
        on_status=lambda msg: print(f"{Color.CYAN}[MES] {msg}{Color.RESET}"),
    )
    if not creds or not creds.get("token"):
        print(f"{Color.RED}✖ Không lấy được token CloudMES từ trình duyệt.{Color.RESET}")
        sys.exit(1)
    try:
        st = mes.import_browser_credentials(
            creds["token"],
            uuid_val=creds.get("uuid", ""),
            operation_id=creds.get("operation_id", ""),
            cookie=creds.get("cookie", ""),
            verify=True,
        )
    except MesError as exc:
        print(f"{Color.RED}✖ Token CloudMES không hợp lệ: {exc}{Color.RESET}")
        sys.exit(1)
    print(f"{Color.GREEN}✓ Đã lưu phiên CloudMES: {st.get('account') or 'MES_USER'}{Color.RESET}")
    return mes


def _run_cli_mes_auto(args):
    from module import config as m_config
    from module import remote_workflow as m_remote_wf
    from module.log_finder import parse_sn_list

    raw_sn = args.sn or args.target_sn
    if not raw_sn:
        print(f"{Color.RED}✖ Vui lòng truyền --sn (hoặc --target-sn) khi chạy --mes-auto.{Color.RESET}")
        sys.exit(1)

    sns = parse_sn_list(raw_sn)
    if not sns:
        print(f"{Color.RED}✖ Không có Serial Number hợp lệ trong '{raw_sn}'.{Color.RESET}")
        sys.exit(1)

    mes = _ensure_cli_mes_session(force_browser=bool(args.mes_login_browser))
    eff_stages, eff_status, _ = m_remote_wf.resolve_remote_filter_config(
        stages=args.stage,
        status_filter=args.status,
        all_logs=args.all_logs,
        diagnose=args.diagnose,
    )
    print(
        f"{Color.CYAN}[MES] Đang tra cứu {len(sns)} SN trên CloudMES "
        f"(ưu tiên: {eff_status or 'ALL'}, stage: {','.join(eff_stages) if eff_stages else 'ALL'})...{Color.RESET}"
    )
    resolved = mes.resolve_sn_batch(
        sns,
        prefer_status=eff_status or "pass",
        prefer_stages=list(eff_stages) if eff_stages else None,
        ip_prefix=m_config.DEFAULT_IP_PREFIX,
    )

    host_groups = {}
    mes_failed = False
    for item in resolved:
        sn_tok = item.get("sn", "")
        if item.get("ok") and item.get("ip"):
            ip = item["ip"]
            host_groups.setdefault(ip, []).append(sn_tok)
            notes = []
            if item.get("matched_criteria"):
                notes.append(item["matched_criteria"])
            if item.get("fallback_note"):
                notes.append(item["fallback_note"])
            if item.get("latest_other_note"):
                notes.append(item["latest_other_note"])
            note = f" ({' | '.join(notes)})" if notes else ""
            print(
                f"  {Color.GREEN}✓{Color.RESET} {sn_tok} -> {item.get('test_host') or '-'} -> {ip} "
                f"[{item.get('process_code') or '-'} / {item.get('test_result') or '-'} / {item.get('test_end_date') or '-'}]{note}"
            )
        else:
            mes_failed = True
            print(f"  {Color.RED}✖{Color.RESET} {sn_tok} -> {item.get('error') or 'Không tìm thấy IP trên MES.'}")

    if not host_groups:
        sys.exit(1)

    all_results = []
    any_error = mes_failed
    for ip, ip_sns in host_groups.items():
        print(f"\n{Color.CYAN}▶ Đang xử lý trạm {ip} ({', '.join(ip_sns)})...{Color.RESET}")
        try:
            results = process_remote_extraction(
                raw_ip=ip, raw_sn=",".join(ip_sns), output_base_raw=args.output_dir,
                latest_n=args.latest, max_days=args.days, remote_path=args.remote_path,
                ssh_user=args.ssh_user, ssh_password=args.ssh_password, ssh_port=args.ssh_port,
                connection_mode=args.connection, bridge_host=args.bridge_host,
                bridge_user=args.bridge_user, bridge_password=args.bridge_password,
                bridge_transport=args.bridge_transport, keep_raw_zip=args.keep_raw_zip,
                diagnose=args.diagnose,
                interactive=(args.latest is None and not args.list_only and sys.stdin.isatty()),
                export_csv=not args.list_only, custom_csv_path=args.export_summary_csv,
                list_only=args.list_only, stages=args.stage, status_filter=args.status,
                all_logs=args.all_logs, download_only=args.download_only,
            )
            if not results or any(r.get("status") != "SUCCESS" for r in results):
                any_error = True
            if results:
                all_results.extend(results)
        except Exception as exc:
            any_error = True
            print(f"{Color.RED}✖ Lỗi kết nối/trích xuất tại {ip}: {exc}{Color.RESET}")

    if args.verify_sample and all_results and not args.download_only:
        all_ok, _ = compare_with_golden_sample(all_results[0]["out_dir"], args.verify_sample)
        if not all_ok:
            sys.exit(1)
    if any_error or not all_results:
        sys.exit(1)


def _launch_web(args):
    from module.web_server import run_web_server

    public_lan = False if args.local_only else (True if args.lan else None)
    run_web_server(
        port=args.port,
        open_browser=not args.no_browser,
        lan_mode=args.lan,
        public_lan=public_lan,
        app_version=APP_VERSION,
    )


def _build_parser():
    parser = argparse.ArgumentParser(
        description="JA_MFG_Log_Extractor: Web UI mặc định + Headless CLI trích xuất log sản xuất (IO, Chassis, PSU) qua Bridge hoặc Local."
    )
    parser.add_argument("--ip", required=False, default=None, help="Remote test station IP or 2-octet shorthand (e.g. 116.174, 116182, 172.19.116.174, 172.21.168.241).")
    parser.add_argument("--sn", required=False, default=None, help="Serial number(s) to search on remote test station (comma-separated, e.g. SN1,SN2).")
    parser.add_argument("--recent", nargs="?", const=10, type=int, required=False, default=None, help="Scan N newest logs on --ip station without requiring --sn (default: 10, max: 30; safe over Bridge).")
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
    parser.add_argument("--web", action="store_true", help="Launch local Web UI server and open default browser (default when no CLI action flag is given).")
    parser.add_argument("--port", type=int, default=8765, help="Preferred HTTP port for Web UI (default: 8765).")
    parser.add_argument("--lan", action="store_true", help="Bind Web UI to 0.0.0.0 and disable server Explorer/clipboard/dialogs for all clients.")
    parser.add_argument("--local-only", action="store_true", help="Bind Web UI to 127.0.0.1 only (disable LAN sharing).")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser when launching Web UI.")
    parser.add_argument("--mes-auto", action="store_true", help="Auto-resolve latest PASS Test Host IP from CloudMES for --sn without specifying --ip.")
    parser.add_argument("--mes-login-browser", action="store_true", help="Open Chrome/Edge to CloudMES and capture/save the session token for CLI & Web.")
    parser.add_argument("--in-terminal", action="store_true", help=argparse.SUPPRESS)
    return parser


def main():
    args = _build_parser().parse_args()

    if args.web:
        _launch_web(args)
        return

    if args.mes_login_browser and not (args.sn or args.target_sn) and not args.mes_auto:
        _ensure_cli_mes_session(force_browser=True)
        return

    if args.generate_csv_template:
        generate_sample_csv("mau_danh_sach_log.csv")
        return

    if args.verify_sample and args.output_dir and not args.input_dir and not args.ip:
        all_ok, _ = compare_with_golden_sample(args.output_dir, args.verify_sample)
        if not all_ok:
            sys.exit(1)
        return

    if args.ip:
        raw_sn = args.sn or args.target_sn
        if not raw_sn and args.recent is None:
            print(f"{Color.RED}✖ Vui lòng truyền --sn (hoặc --recent N để quét log mới nhất) khi kết nối tới trạm test --ip {args.ip}.{Color.RESET}")
            sys.exit(1)
        try:
            results = process_remote_extraction(
                raw_ip=args.ip, raw_sn=raw_sn, output_base_raw=args.output_dir,
                latest_n=args.latest, max_days=args.days, remote_path=args.remote_path,
                ssh_user=args.ssh_user, ssh_password=args.ssh_password, ssh_port=args.ssh_port,
                connection_mode=args.connection, bridge_host=args.bridge_host,
                bridge_user=args.bridge_user, bridge_password=args.bridge_password,
                bridge_transport=args.bridge_transport, keep_raw_zip=args.keep_raw_zip,
                diagnose=args.diagnose,
                interactive=(args.latest is None and not args.list_only and sys.stdin.isatty()),
                export_csv=not args.list_only, custom_csv_path=args.export_summary_csv,
                list_only=args.list_only, stages=args.stage, status_filter=args.status,
                all_logs=args.all_logs, download_only=args.download_only,
                recent_limit=args.recent,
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

    if args.fleet_scan:
        raw_sn = args.sn or args.target_sn
        if not raw_sn:
            print(f"{Color.RED}✖ Vui lòng truyền --sn (hoặc --target-sn) khi chạy --fleet-scan.{Color.RESET}")
            sys.exit(1)
        try:
            results = process_fleet_extraction(
                raw_scope=args.fleet_scan, raw_sn=raw_sn, output_base_raw=args.output_dir,
                latest_n=args.latest, max_days=args.days, remote_path=args.remote_path,
                ssh_user=args.ssh_user, ssh_password=args.ssh_password, ssh_port=args.ssh_port,
                connection_mode=args.connection, bridge_host=args.bridge_host,
                bridge_user=args.bridge_user, bridge_password=args.bridge_password,
                bridge_transport=args.bridge_transport, keep_raw_zip=args.keep_raw_zip,
                diagnose=args.diagnose,
                interactive=(args.latest is None and not args.list_only and sys.stdin.isatty()),
                export_csv=not args.list_only, custom_csv_path=args.export_summary_csv,
                list_only=args.list_only, stages=args.stage, status_filter=args.status,
                all_logs=args.all_logs, download_only=args.download_only,
                scan_timeout=args.scan_timeout, max_workers=args.workers,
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

    if args.cycle_time:
        target = args.batch_dir or args.input_dir
        if not target:
            print(f"{Color.RED}✖ Vui lòng truyền --input-dir hoặc --batch-dir khi dùng --cycle-time.{Color.RESET}")
            sys.exit(1)
        ct_all_logs = args.all_logs or (args.stage is None and args.status is None)
        items = scan_parent_folder_for_logs(
            target, default_output_base=args.output_dir, stages=args.stage,
            status_filter=args.status, all_logs=ct_all_logs, dedup_latest=not ct_all_logs,
        )
        if not items:
            items = [(target, args.target_sn or args.sn or "", args.output_dir or get_default_reports_dir())]
        run_cycle_time_analysis(items, output_csv_path=args.export_summary_csv, diagnose=args.diagnose)
        return

    if args.csv_file:
        batch_items = parse_csv_file(args.csv_file)
        if args.output_dir:
            batch_items = [(lp, tsn, ob or args.output_dir) for lp, tsn, ob in batch_items]
        results = run_batch_extraction(
            batch_items, max_workers=args.workers, export_csv=(not args.export_summary_csv),
            diagnose=args.diagnose, stages=args.stage, status_filter=args.status,
            all_logs=args.all_logs, download_only=args.download_only, keep_raw_zip=args.keep_raw_zip,
        )
        if args.export_summary_csv:
            export_cycle_time_summary_csv(results, args.export_summary_csv)
        return

    if args.batch_dir:
        eff_batch_status = "all" if (args.diagnose and args.status is None) else args.status
        batch_items = scan_parent_folder_for_logs(
            args.batch_dir, default_output_base=args.output_dir, stages=args.stage,
            status_filter=eff_batch_status, all_logs=args.all_logs,
        )
        results = run_batch_extraction(
            batch_items, max_workers=args.workers,
            export_csv=(not args.export_summary_csv), diagnose=args.diagnose,
        )
        if args.export_summary_csv:
            export_cycle_time_summary_csv(results, args.export_summary_csv)
        return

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

    if args.mes_auto or (
        (args.sn or args.target_sn)
        and not args.ip
        and not args.fleet_scan
        and not args.input_dir
        and not args.batch_dir
        and not args.csv_file
        and not args.cycle_time
    ):
        _run_cli_mes_auto(args)
        return

    _launch_web(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Color.YELLOW}[!] Thao tác đã bị hủy bởi người dùng (Ctrl+C).{Color.RESET}\n")
        sys.exit(0)
