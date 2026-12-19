"""Coordinate local, remote and batch report extraction (thin facade over modular workflows)."""

import os
import re
import threading

from .batch_workflow import (
    _PRINT_LOCK,
    is_remote_ip_target,
    run_batch_extraction as _run_batch_extraction_impl,
)
from .console_style import Color
from .log_io import (
    find_test_results_dir,
    get_default_downloads_dir,
    get_default_reports_dir,
    get_log_package_pn,
    get_log_unit_root,
    prepare_log_input_source,
    strip_archive_ext,
)
from .parser_registry import MSA_FAMILY_PNS, dispatch_single_unit
from .remote_workflow import process_remote_extraction as _process_remote_extraction_impl
from .reporting import (
    analyze_test_failures,
    extract_cycle_time_metadata,
    validate_extracted_reports,
)


def determine_controller(folder_name, target_sn):
    """Determine whether target_sn corresponds to ctrla or ctrlb from folder name."""
    sn_matches = re.findall(r'S[AG]F[A-Z0-9]+', folder_name)
    if target_sn in sn_matches:
        idx = sn_matches.index(target_sn)
        return 'ctrla' if idx == 0 else 'ctrlb'

    sn_matches = re.findall(r'[A-Z0-9]{14,}', folder_name)
    if target_sn in sn_matches:
        idx = sn_matches.index(target_sn)
        return 'ctrla' if idx == 0 else 'ctrlb'

    raise ValueError(f"Target SN '{target_sn}' not found in folder name '{folder_name}' to determine controller.")


def process_single_extraction(input_dir_raw, target_sn_raw, output_base_raw, quiet=False, diagnose=False):
    """Extract reports for a single unit (folder or archive) and return full result dict."""
    target_sn = target_sn_raw.strip(' "\' \t\r\n')
    logs_buffer = []

    def log_print(msg):
        if quiet:
            logs_buffer.append(msg)
        else:
            with _PRINT_LOCK:
                print(msg)

    with prepare_log_input_source(input_dir_raw) as (working_input_dir, logical_unit_root, folder_name):
        if not output_base_raw:
            output_base_raw = get_default_reports_dir()

        test_results_dir = find_test_results_dir(working_input_dir)
        actual_working_root = get_log_unit_root(working_input_dir)
        cycle_meta = extract_cycle_time_metadata(actual_working_root, test_results_dir, folder_name)

        unit_type, controller, out_dir, saved_paths = dispatch_single_unit(
            working_input_dir=working_input_dir,
            logical_unit_root=logical_unit_root,
            folder_name=folder_name,
            test_results_dir=test_results_dir,
            target_sn=target_sn,
            output_base_raw=output_base_raw,
            cycle_meta=cycle_meta,
            log_print=log_print,
            determine_controller_fn=determine_controller,
        )

        # Sanity & Completeness Validation
        _, warnings = validate_extracted_reports(unit_type, saved_paths)
        if warnings:
            log_print(f"{Color.BRIGHT_YELLOW}⚠ Phát hiện {len(warnings)} cảnh báo Mismatch / Toàn vẹn trong báo cáo:{Color.RESET}")
            for w in warnings[:5]:
                log_print(f"  {Color.YELLOW}• {w}{Color.RESET}")

        # Failure Root-Cause Analyzer
        diag_lines = analyze_test_failures(
            actual_working_root,
            test_results_dir,
            out_dir=out_dir,
            warnings=warnings,
            force_write=diagnose,
        )
        if diag_lines and (warnings or cycle_meta["test_status"] == "FAIL" or diagnose):
            log_print(f"{Color.YELLOW}📋 Đã lưu tóm tắt chẩn đoán tại: {os.path.join(out_dir, 'ERROR_SUMMARY.txt')}{Color.RESET}")

        return {
            "sn": target_sn,
            "unit_type": unit_type,
            "controller": controller,
            "status": "SUCCESS",
            "error": "; ".join(warnings) if warnings else None,
            "warnings": warnings,
            "out_dir": out_dir,
            "paths": saved_paths,
            "cycle_time": cycle_meta.get("cycle_time_short", "N/A"),
            "metadata": cycle_meta,
            "cycle_meta": cycle_meta,
        }


def detect_sns_from_folder(folder_path):
    """Extract Serial Numbers found in input folder or archive name."""
    raw_name = os.path.basename(folder_path.rstrip('\\/'))
    folder_name = strip_archive_ext(raw_name)
    matches = re.findall(r'S[AG]F[A-Z0-9]+', folder_name)
    if not matches:
        matches = re.findall(r'FVB[A-Z0-9]{6,12}', folder_name)
    if not matches:
        matches = re.findall(r'PM[A-Z0-9]{10,}', folder_name)
    if not matches:
        matches = re.findall(r'[A-Z0-9]{14,}', folder_name)
    pkg_pn = get_log_package_pn(folder_name)
    if not matches and pkg_pn in MSA_FAMILY_PNS:
        m_after = re.search(r'_' + re.escape(pkg_pn) + r'_(.+)$', folder_name, re.IGNORECASE)
        if m_after:
            tail = re.sub(r'_\d{8}-\d{6}.*$', '', m_after.group(1))
            for tok in tail.split('_'):
                tok_up = tok.strip().upper()
                if re.fullmatch(r'(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{8,14}', tok_up):
                    matches.append(tok_up)

    unique_sns = []
    for sn in matches:
        if sn not in unique_sns:
            unique_sns.append(sn)
    return unique_sns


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
    *,
    read_input,
    show_summary,
):
    """Delegate remote extraction to module.remote_workflow."""
    return _process_remote_extraction_impl(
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
        read_input=read_input,
        show_summary=show_summary,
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
    *,
    extract_remote,
    show_summary,
):
    """Delegate batch extraction to module.batch_workflow."""
    return _run_batch_extraction_impl(
        batch_items,
        max_workers=max_workers,
        export_csv=export_csv,
        diagnose=diagnose,
        stages=stages,
        status_filter=status_filter,
        all_logs=all_logs,
        download_only=download_only,
        keep_raw_zip=keep_raw_zip,
        extract_remote=extract_remote,
        show_summary=show_summary,
    )
