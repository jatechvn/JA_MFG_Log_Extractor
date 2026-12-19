"""Central PN catalog, unit-type inference, and single-unit parser dispatch."""

import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from .console_style import Color
from .extract_basic import extract_chassis_vpd, extract_fw, extract_vpd
from .extract_chassis_2u12 import (
    check_is_chassis_2u12,
    check_is_chassis_2u24,
    detect_chassis_2u12_pn,
    detect_chassis_2u24_pn,
    extract_chassis_2u12_logs,
    extract_chassis_2u24_logs,
)
from .extract_chassis_5u import (
    check_is_chassis_5u_dell,
    detect_chassis_5u_pn,
    extract_chassis_5u_dell_logs,
)
from .extract_fan_5u import (
    FAN_5U_11JVX_PART_NUMBER,
    check_is_fan_5u_11jvx,
    extract_fan_5u_11jvx_logs,
)
from .extract_iom_6ghwj import (
    check_is_iom_6ghwj,
    check_is_iom_xr0pc,
    detect_iom_me5_pn,
    extract_iom_6ghwj_logs,
)
from .extract_juno import extract_chassis_4u_logs
from .extract_p61070 import P61070_PART_NUMBER, check_is_p61070, extract_p61070_logs
from .extract_p61071 import P61071_PART_NUMBER, P61071_UNIT_TYPE, check_is_p61071, extract_p61071_logs
from .extract_p61073 import P61073_PART_NUMBER, P61073_UNIT_TYPE, check_is_p61073, extract_p61073_logs
from .extract_p71558 import P71558_PART_NUMBER, P71558_UNIT_TYPE, check_is_p71558, extract_p71558_logs
from .extract_psu import check_is_psu, detect_psu_model_info, extract_psu_logs
from .extract_rpc73 import check_is_iom_rpc73, detect_rpc73_controller_from_vpd, extract_iom_rpc73
from .extract_s1h41 import S1H41_PART_NUMBER, check_is_s1h41, extract_s1h41_logs
from .extract_s1h42 import S1H42_PART_NUMBER, check_is_s1h42, extract_s1h42_logs
from .extract_s1h44 import S1H44_PART_NUMBER, check_is_s1h44, extract_s1h44_logs
from .extract_s1h47 import S1H47_PART_NUMBER, check_is_s1h47, extract_s1h47_logs
from .extract_s1h48 import S1H48_PART_NUMBER, check_is_s1h48, extract_s1h48_logs
from .extract_s1h54 import (
    S1H54_PART_NUMBER,
    S1H55_PART_NUMBER,
    check_is_s1h54,
    check_is_s1h55,
    detect_s1h54_family_pn,
    extract_s1h54_logs,
)
from .extract_s3t80 import S3T80_PART_NUMBER, check_is_s3t80, extract_s3t80_logs
from .log_io import (
    clean_log_lines,
    find_step_dir,
    format_report_filename,
    get_log_package_pn,
    resolve_output_paths,
    write_extracted_file,
)


SUPPORTED_PN_CATALOG: Tuple[Dict[str, Any], ...] = (
    {"pn": "P61070-001", "aliases": (), "unit_type": "IO P61070", "family": "HPE MSA 2070 Controller", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 16G FC Controller / IOM"},
    {"pn": "P61071-001", "aliases": (), "unit_type": "IO P61071", "family": "HPE MSA 2070 Controller", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 10/25GbE iSCSI Controller / IOM"},
    {"pn": "P61073-001", "aliases": (), "unit_type": "IO P61073", "family": "HPE MSA 2070 Controller", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 12Gb SAS Controller / IOM"},
    {"pn": "P71558-001", "aliases": (), "unit_type": "IO P71558", "family": "HPE MSA 2070 Controller", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 32G FC Controller / IOM"},
    {"pn": "S1H41-62001", "aliases": (), "unit_type": "Chas S1H41", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 16Gb FC LFF Chassis (12 slots)"},
    {"pn": "S1H42-62001", "aliases": (), "unit_type": "Chas S1H42", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 16Gb FC SFF Chassis (24 slots)"},
    {"pn": "S1H44-62001", "aliases": (), "unit_type": "Chas S1H44", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 10/25GbE iSCSI SFF Chassis (24 slots)"},
    {"pn": "S1H47-62001", "aliases": (), "unit_type": "Chas S1H47", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 12Gb SAS LFF Chassis (12 slots)"},
    {"pn": "S1H48-62001", "aliases": (), "unit_type": "Chas S1H48", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 12Gb SAS SFF Chassis (24 slots)"},
    {"pn": "S3T80-62001", "aliases": (), "unit_type": "Chas S3T80", "family": "HPE MSA 2070 Chassis", "reports": ("FW_<SN>.txt", "FW_RAW_<SN>.md"), "description": "MSA 2070 32Gb FC SFF Chassis (24 slots)"},
    {"pn": "S1H54-62001", "aliases": ("S1H54A",), "unit_type": "Chas S1H54", "family": "HPE MSA 2U JBOD", "reports": ("<SN>.txt",), "description": "MSA 2U 12d LFF Drive Enclosure JBOD CTO"},
    {"pn": "S1H55-62001", "aliases": ("S1H55A",), "unit_type": "Chas S1H55", "family": "HPE MSA 2U JBOD", "reports": ("<SN>.txt",), "description": "MSA 2U 24d SFF Drive Enclosure JBOD CTO"},
    {"pn": "W47DG", "aliases": (), "unit_type": "Chassis 5U", "family": "Dell 5U Chassis", "reports": ("FW_<SN>.txt", "VPD_<SN>.txt"), "description": "Dell 5U84 Chassis (W47DG)"},
    {"pn": "7PNTN", "aliases": (), "unit_type": "Chassis 5U", "family": "Dell 5U Chassis", "reports": ("FW_<SN>.txt", "VPD_<SN>.txt"), "description": "Dell 5U84 Chassis (7PNTN)"},
    {"pn": "F8JVR", "aliases": (), "unit_type": "Chassis 5U", "family": "Dell 5U Chassis", "reports": ("FW_<SN>.txt", "VPD_<SN>.txt"), "description": "Dell 5U84 Chassis (F8JVR)"},
    {"pn": "11JVX", "aliases": (), "unit_type": "Fan 5U", "family": "Dell Fan 5U", "reports": ("<SN>.txt",), "description": "Dell Fan 5U 5-fan batch CTO (fan0..fan4)"},
    {"pn": "G1JNY", "aliases": ("WTK5R",), "unit_type": "Chas 2U12", "family": "Dell 2U Chassis", "reports": ("<SN>.txt",), "description": "Dell Chassis 2U12 (trailing CRLF)"},
    {"pn": "TYNP0", "aliases": ("W7DDK",), "unit_type": "Chas 2U24", "family": "Dell 2U Chassis", "reports": ("<SN>.txt",), "description": "Dell Chassis 2U24 (no EOF newline)"},
    {"pn": "6GHWJ", "aliases": (), "unit_type": "IOM 6GHWJ", "family": "Dell ME5 IOM", "reports": ("<SN>.txt",), "description": "Dell Controller IOM 6GHWJ"},
    {"pn": "XR0PC", "aliases": (), "unit_type": "IOM XR0PC", "family": "Dell ME5 IOM", "reports": ("<SN>.txt",), "description": "Dell Controller IOM XR0PC"},
    {"pn": "RPC73", "aliases": ("9D57G",), "unit_type": "IOM RPC73", "family": "Dell IOM", "reports": ("<SN>.txt",), "description": "Dell IOM RPC73 / 9D57G"},
    {"pn": "DYJW5", "aliases": ("0R4C4",), "unit_type": "PSU", "family": "PSU", "reports": ("<SN>.txt",), "description": "PSU 2U DYJW5 / 5U 0R4C4"},
    {"pn": "J024X1-995", "aliases": ("FVB",), "unit_type": "Chassis 4U", "family": "Juno 4U", "reports": ("FW_<SN>.txt", "VPD_<SN>.txt", "GETVPD_<SN>.txt", "VER_<SN>.txt", "Restore_Default_<SN>.txt", "Provisioning_State_<SN>.txt"), "description": "Juno 4U Chassis (6 Type-A reports)"},
    {"pn": "TD214", "aliases": ("NP0W0", "J2PTD"), "unit_type": "IO / Chassis", "family": "Standard IO / 2U", "reports": ("FW_<SN>.txt", "VPD_<SN>.txt", "<SN>.txt"), "description": "Standard IO Controller & legacy 2U Chassis"},
)

MSA_FAMILY_PNS: Tuple[str, ...] = (
    "P61070-001", "P61071-001", "P61073-001", "P71558-001",
    "S1H41-62001", "S1H42-62001", "S1H44-62001", "S1H47-62001",
    "S1H48-62001", "S1H54-62001", "S1H55-62001", "S3T80-62001",
)

_MSA_CHASSIS_SPECS = (
    ("S1H41", check_is_s1h41, extract_s1h41_logs, S1H41_PART_NUMBER, "Chas S1H41", "HPE MSA S1H41-62001", "Chas S1H41 (MSA 2070 FC LFF)"),
    ("S3T80", check_is_s3t80, extract_s3t80_logs, S3T80_PART_NUMBER, "Chas S3T80", "HPE MSA S3T80-62001", "Chas S3T80 (MSA 2070 32Gb FC SFF)"),
    ("S1H42", check_is_s1h42, extract_s1h42_logs, S1H42_PART_NUMBER, "Chas S1H42", "HPE MSA S1H42-62001", "Chas S1H42 (MSA 2070 16Gb FC SFF)"),
    ("S1H44", check_is_s1h44, extract_s1h44_logs, S1H44_PART_NUMBER, "Chas S1H44", "HPE MSA S1H44-62001", "Chas S1H44 (MSA 2070 10/25GbE iSCSI SFF)"),
    ("S1H47", check_is_s1h47, extract_s1h47_logs, S1H47_PART_NUMBER, "Chas S1H47", "HPE MSA S1H47-62001", "Chas S1H47 (MSA 2070 12Gb SAS LFF)"),
    ("S1H48", check_is_s1h48, extract_s1h48_logs, S1H48_PART_NUMBER, "Chas S1H48", "HPE MSA S1H48-62001", "Chas S1H48 (MSA 2070 12Gb SAS SFF)"),
)

_MSA_CONTROLLER_SPECS = (
    ("P61070", check_is_p61070, extract_p61070_logs, P61070_PART_NUMBER, "IO P61070", "HPE MSA P61070-001", "IO P61070 (MSA 2070 16G FC)"),
    ("P61071", check_is_p61071, extract_p61071_logs, P61071_PART_NUMBER, P61071_UNIT_TYPE, "HPE MSA P61071-001", "IO P61071 (MSA 2070 iSCSI)"),
    ("P61073", check_is_p61073, extract_p61073_logs, P61073_PART_NUMBER, P61073_UNIT_TYPE, "HPE MSA P61073-001", "IO P61073 (MSA 2070 SAS)"),
    ("P71558", check_is_p71558, extract_p71558_logs, P71558_PART_NUMBER, P71558_UNIT_TYPE, "HPE MSA P71558-001", "IO P71558 (MSA 2070 32G FC)"),
)


def infer_unit_type_from_context(
    folder_name: str = "",
    target_sn: str = "",
    part_number: str = "",
    test_results_dir: Optional[str] = None,
    log_path: str = "",
) -> str:
    """Infer standardized unit_type label using the exact project priority order."""
    sn = (target_sn or "").strip()
    pn = str(part_number or "").strip().upper()
    name = folder_name or (os.path.basename(log_path.rstrip("\\/")) if log_path else "")
    haystack = log_path or name

    if sn.startswith("FVB"):
        return "Chassis 4U"
    if check_is_fan_5u_11jvx(test_results_dir, name, pn) if test_results_dir is not None else check_is_fan_5u_11jvx(folder_name=name):
        return "Fan 5U"
    if any(tok in haystack for tok in ("W47DG", "5U_Dell", "5U84", "F8JVR")) or pn in ("W47DG", "7PNTN", "F8JVR"):
        return "Chassis 5U"
    if test_results_dir is not None:
        if check_is_chassis_2u12(test_results_dir, name, pn):
            return "Chas 2U12"
        if check_is_chassis_2u24(test_results_dir, name, pn):
            return "Chas 2U24"
    if check_is_s1h55(name, pn, test_results_dir=test_results_dir):
        return "Chas S1H55"
    if check_is_s1h54(name, pn, test_results_dir=test_results_dir):
        return "Chas S1H54"
    if sn.startswith("SGF"):
        return "Chassis"
    if sn.startswith("PM"):
        return "PSU"
    for _, check_fn, _, _, unit_type, _, _ in _MSA_CHASSIS_SPECS:
        if check_fn(name, pn):
            return unit_type
    for _, check_fn, _, _, unit_type, _, _ in _MSA_CONTROLLER_SPECS:
        if check_fn(name, pn):
            return unit_type
    if test_results_dir is not None:
        if check_is_iom_6ghwj(test_results_dir, name, pn):
            return "IOM 6GHWJ"
        if check_is_iom_xr0pc(test_results_dir, name, pn):
            return "IOM XR0PC"
    return "IO"


def _save_msa_pair(
    output_base_raw,
    target_sn,
    logical_unit_root,
    part_number,
    cli_lines,
    raw_lines,
    log_print,
):
    out_dir, _ = resolve_output_paths(
        output_base_raw,
        target_sn,
        is_chassis=False,
        unit_root=logical_unit_root,
        part_number=part_number,
    )
    saved_paths = []
    fw_name = format_report_filename("fw", target_sn)
    fw_out_path = os.path.join(out_dir, fw_name)
    write_extracted_file(fw_out_path, cli_lines, trim_last_newline=True)
    saved_paths.append(fw_out_path)
    log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {fw_name} ({len(cli_lines)} dòng) tại:{Color.RESET}")
    log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fw_out_path}{Color.RESET}")

    raw_name = format_report_filename("fw_raw", target_sn)
    raw_out_path = os.path.join(out_dir, raw_name)
    write_extracted_file(raw_out_path, raw_lines, trim_last_newline=True)
    saved_paths.append(raw_out_path)
    log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {raw_name} ({len(raw_lines)} dòng) tại:{Color.RESET}")
    log_print(f"  {Color.BOLD}{Color.WHITE}➜ {raw_out_path}{Color.RESET}")
    return out_dir, saved_paths


def dispatch_single_unit(
    *,
    working_input_dir: str,
    logical_unit_root: str,
    folder_name: str,
    test_results_dir: str,
    target_sn: str,
    output_base_raw: str,
    cycle_meta: Dict[str, Any],
    log_print: Callable[[str], None],
    determine_controller_fn: Callable[[str, str], str],
) -> Tuple[str, str, str, List[str]]:
    """Dispatch extraction for one unit preserving exact priority, bytes, and messages."""
    part_number = cycle_meta["part_number"].strip().upper()
    is_chassis_4u = target_sn.startswith("FVB")

    msa_chassis_match = next(
        (spec for spec in _MSA_CHASSIS_SPECS if spec[1](folder_name, part_number)),
        None,
    )
    msa_ctrl_match = next(
        (spec for spec in _MSA_CONTROLLER_SPECS if spec[1](folder_name, part_number)),
        None,
    )
    is_any_msa_chassis = msa_chassis_match is not None
    is_any_msa_ctrl = msa_ctrl_match is not None
    hpe_jbod_2u_pn = detect_s1h54_family_pn(folder_name, part_number, test_results_dir=test_results_dir)
    is_chassis_s1h54 = bool(hpe_jbod_2u_pn)
    is_any_msa = is_any_msa_chassis or is_any_msa_ctrl or is_chassis_s1h54

    is_fan_5u = (not is_any_msa) and check_is_fan_5u_11jvx(test_results_dir, folder_name, part_number)
    is_chassis_5u_dell = (
        not is_fan_5u
        and not is_any_msa
        and (
            part_number in ("7PNTN", "F8JVR")
            or "F8JVR" in folder_name.upper()
            or (
                (target_sn.startswith("SGF") or "W47DG" in folder_name or "5U_Dell" in folder_name or "5U84" in folder_name)
                and check_is_chassis_5u_dell(test_results_dir, folder_name, part_number)
            )
        )
    )
    is_chassis_2u12 = (
        not is_fan_5u
        and not is_chassis_5u_dell
        and not is_any_msa
        and check_is_chassis_2u12(test_results_dir, folder_name, part_number)
    )
    is_chassis_2u24 = (
        not is_fan_5u
        and not is_chassis_5u_dell
        and not is_chassis_2u12
        and not is_any_msa
        and check_is_chassis_2u24(test_results_dir, folder_name, part_number)
    )
    iom_me5_pn = (
        ""
        if (is_chassis_4u or is_fan_5u or is_chassis_5u_dell or is_chassis_2u12 or is_chassis_2u24 or is_any_msa)
        else detect_iom_me5_pn(test_results_dir, folder_name, part_number)
    )
    is_chassis_2u = (
        not is_fan_5u
        and not is_any_msa
        and target_sn.startswith("SGF")
        and not is_chassis_5u_dell
        and not is_chassis_2u12
        and not is_chassis_2u24
    )

    if is_chassis_4u:
        pn_4u = part_number if part_number not in ("", "-") else get_log_package_pn(folder_name)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ CHASSIS 4U]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Chassis 4U (Juno){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        out_dir, saved_paths = extract_chassis_4u_logs(working_input_dir, target_sn, output_base_raw, part_number=pn_4u)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã tạo {len(saved_paths)} file báo cáo Chassis 4U tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {out_dir}{Color.RESET}")
        return "Chassis 4U", "-", out_dir, saved_paths

    if is_fan_5u:
        out_lines, unit_id = extract_fan_5u_11jvx_logs(test_results_dir, target_sn)
        out_dir, _ = resolve_output_paths(
            output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=FAN_5U_11JVX_PART_NUMBER
        )
        fan_num = int(unit_id[3:]) + 1
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ DELL FAN 5U 11JVX]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Dell Fan 5U (11JVX){Color.RESET} │ Slot: {Color.YELLOW}{unit_id} (Fan {fan_num}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        fan_report_name = format_report_filename("single", target_sn)
        fan_out_path = os.path.join(out_dir, fan_report_name)
        write_extracted_file(fan_out_path, out_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {fan_report_name} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fan_out_path}{Color.RESET}")
        return "Fan 5U", unit_id, out_dir, [fan_out_path]

    if is_chassis_5u_dell:
        pn_label = detect_chassis_5u_pn(test_results_dir, folder_name, part_number)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ CHASSIS 5U DELL]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Chassis 5U Dell ({pn_label}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        out_dir, saved_paths = extract_chassis_5u_dell_logs(working_input_dir, target_sn, output_base_raw, part_number=part_number)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã tạo {len(saved_paths)} file báo cáo Chassis 5U Dell tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {out_dir}{Color.RESET}")
        return "Chassis 5U", "-", out_dir, saved_paths

    if is_chassis_2u12:
        out_lines, vpd_log_path = extract_chassis_2u12_logs(test_results_dir, target_sn)
        pn_label = detect_chassis_2u12_pn(test_results_dir, folder_name, part_number)
        out_dir, _ = resolve_output_paths(output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=pn_label)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ DELL CHASSIS 2U12 {pn_label}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Dell 2U12 ({pn_label}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        log_print(f"{Color.BLUE}📂 Log nguồn:{Color.RESET} {Color.GRAY}{vpd_log_path}{Color.RESET}")
        report_name = format_report_filename("single", target_sn)
        fw_vpd_out_path = os.path.join(out_dir, report_name)
        write_extracted_file(fw_vpd_out_path, out_lines, trim_last_newline=False)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {report_name} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fw_vpd_out_path}{Color.RESET}")
        return "Chas 2U12", "-", out_dir, [fw_vpd_out_path]

    if is_chassis_2u24:
        out_lines, vpd_log_path = extract_chassis_2u24_logs(test_results_dir, target_sn)
        pn_label = detect_chassis_2u24_pn(test_results_dir, folder_name, part_number)
        out_dir, chassis_file_path = resolve_output_paths(output_base_raw, target_sn, is_chassis=True, unit_root=logical_unit_root, part_number=pn_label)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ DELL CHASSIS 2U24 {pn_label}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Dell 2U24 ({pn_label}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        log_print(f"{Color.BLUE}📂 Log nguồn:{Color.RESET} {Color.GRAY}{vpd_log_path}{Color.RESET}")
        write_extracted_file(chassis_file_path, out_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {os.path.basename(chassis_file_path)} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {chassis_file_path}{Color.RESET}")
        return "Chas 2U24", "-", out_dir, [chassis_file_path]

    if iom_me5_pn:
        out_lines, controller = extract_iom_6ghwj_logs(test_results_dir, target_sn, part_number=iom_me5_pn)
        out_dir, _ = resolve_output_paths(output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=iom_me5_pn)
        unit_type = f"IOM {iom_me5_pn}"
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ {unit_type}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{unit_type} (DELL CONTROLLER){Color.RESET} │ Controller: {Color.YELLOW}{controller}{Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        report_name = format_report_filename("single", target_sn)
        fw_vpd_out_path = os.path.join(out_dir, report_name)
        write_extracted_file(fw_vpd_out_path, out_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {report_name} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fw_vpd_out_path}{Color.RESET}")
        return unit_type, controller, out_dir, [fw_vpd_out_path]

    if msa_chassis_match is not None:
        _, _, extract_fn, pn_const, unit_type, title_label, desc_label = msa_chassis_match
        cli_lines, raw_lines = extract_fn(test_results_dir, target_sn)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ CHASSIS {title_label}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{desc_label}{Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        out_dir, saved_paths = _save_msa_pair(output_base_raw, target_sn, logical_unit_root, pn_const, cli_lines, raw_lines, log_print)
        return unit_type, "-", out_dir, saved_paths

    if is_chassis_s1h54:
        out_lines, vpd_log_path = extract_s1h54_logs(test_results_dir, target_sn, part_number=hpe_jbod_2u_pn)
        out_dir, chassis_file_path = resolve_output_paths(output_base_raw, target_sn, is_chassis=True, unit_root=logical_unit_root, part_number=hpe_jbod_2u_pn)
        is_s1h55_unit = hpe_jbod_2u_pn == S1H55_PART_NUMBER
        unit_type = "Chas S1H55" if is_s1h55_unit else "Chas S1H54"
        encl_desc = "MSA 2U 24d SFF Encl" if is_s1h55_unit else "MSA 2U 12d LFF Encl"
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ CHASSIS HPE MSA {hpe_jbod_2u_pn}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{unit_type} ({encl_desc}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        log_print(f"{Color.BLUE}📂 Log nguồn:{Color.RESET} {Color.GRAY}{vpd_log_path}{Color.RESET}")
        write_extracted_file(chassis_file_path, out_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {os.path.basename(chassis_file_path)} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {chassis_file_path}{Color.RESET}")
        return unit_type, "-", out_dir, [chassis_file_path]

    if is_chassis_2u:
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ CHASSIS 2U]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}Chassis (SGF){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
        vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
        log_print(f"{Color.BLUE}📂 Log nguồn:{Color.RESET} {Color.GRAY}{vpd_log_path}{Color.RESET}")
        extracted_lines = extract_chassis_vpd(clean_log_lines(vpd_log_path))
        pn_2u = part_number if part_number not in ("", "-") else get_log_package_pn(folder_name)
        out_dir, chassis_file_path = resolve_output_paths(output_base_raw, target_sn, is_chassis=True, unit_root=logical_unit_root, part_number=pn_2u)
        write_extracted_file(chassis_file_path, extracted_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã tạo file báo cáo Chassis ({len(extracted_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {chassis_file_path}{Color.RESET}")
        return "Chassis", "-", out_dir, [chassis_file_path]

    if msa_ctrl_match is not None:
        _, _, extract_fn, pn_const, unit_type, title_label, desc_label = msa_ctrl_match
        cli_lines, raw_lines, controller = extract_fn(test_results_dir, target_sn)
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ {title_label}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{desc_label}{Color.RESET} │ Controller: {Color.YELLOW}{controller}{Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        out_dir, saved_paths = _save_msa_pair(output_base_raw, target_sn, logical_unit_root, pn_const, cli_lines, raw_lines, log_print)
        return unit_type, controller, out_dir, saved_paths

    is_psu = target_sn.startswith("PM") or "DYJW5" in folder_name or "0R4C4" in folder_name or check_is_psu(test_results_dir, folder_name)
    is_rpc73 = check_is_iom_rpc73(test_results_dir)

    if is_psu:
        psu_short, psu_full = detect_psu_model_info(test_results_dir, folder_name)
        out_lines, unit_id = extract_psu_logs(test_results_dir, target_sn)
        pn_psu = (
            part_number
            if part_number not in ("", "-")
            else (get_log_package_pn(folder_name) or ("DYJW5" if "2U" in psu_short else ("0R4C4" if "5U" in psu_short else "")))
        )
        out_dir, _ = resolve_output_paths(output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=pn_psu)
        pcm_name = "PCM 1" if unit_id == "psu0" else "PCM 2"
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ {psu_short.upper()}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{psu_full}{Color.RESET} │ Unit: {Color.YELLOW}{unit_id} ({pcm_name}){Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        psu_report_name = format_report_filename("single", target_sn)
        psu_out_path = os.path.join(out_dir, psu_report_name)
        write_extracted_file(psu_out_path, out_lines, trim_last_newline=True)
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {psu_report_name} ({len(out_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {psu_out_path}{Color.RESET}")
        return psu_short, unit_id, out_dir, [psu_out_path]

    if is_rpc73:
        vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
        vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
        detected_ctrl = detect_rpc73_controller_from_vpd(clean_log_lines(vpd_log_path), target_sn)
        controller = detected_ctrl if detected_ctrl else determine_controller_fn(folder_name, target_sn)
        if package_pn := get_log_package_pn(folder_name):
            part_number = package_pn
            cycle_meta["part_number"] = package_pn
        unit_type = f"IOM {part_number}" if part_number not in ("", "-") else "IOM"
        log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ {unit_type}]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}{unit_type}{Color.RESET} │ Controller: {Color.YELLOW}{controller}{Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")
        rpc73_lines = extract_iom_rpc73(test_results_dir, target_sn, controller, part_number=part_number)
        pn_rpc = part_number if part_number not in ("", "-") else "RPC73"
        out_dir, _ = resolve_output_paths(output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=pn_rpc)
        rpc73_name = format_report_filename("single", target_sn)
        fw_vpd_out_path = os.path.join(out_dir, rpc73_name)
        write_extracted_file(fw_vpd_out_path, rpc73_lines, trim_last_newline=not rpc73_lines[-1].startswith('|4021|'))
        log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {rpc73_name} ({len(rpc73_lines)} dòng) tại:{Color.RESET}")
        log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fw_vpd_out_path}{Color.RESET}")
        return unit_type, controller, out_dir, [fw_vpd_out_path]

    controller = determine_controller_fn(folder_name, target_sn)
    log_print(f"\n{Color.BRIGHT_CYAN}⚡ [XỬ LÝ IO]{Color.RESET} Target SN: {Color.BOLD}{Color.WHITE}{target_sn}{Color.RESET} │ Dòng SP: {Color.MAGENTA}IO (SAF){Color.RESET} │ Controller: {Color.YELLOW}{controller}{Color.RESET} │ Cycle Time: {Color.BRIGHT_YELLOW}{cycle_meta['cycle_time_short']}{Color.RESET}")

    fw_step_dir = find_step_dir(test_results_dir, "check_and_load_fw_test")
    fw_log_path = os.path.join(fw_step_dir, "debug.log")
    log_print(f"{Color.BLUE}📂 [FW Log]:{Color.RESET} {Color.GRAY}{fw_log_path}{Color.RESET}")
    fw_extracted = extract_fw(clean_log_lines(fw_log_path), controller)

    vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
    vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
    log_print(f"{Color.BLUE}📂 [VPD Log]:{Color.RESET} {Color.GRAY}{vpd_log_path}{Color.RESET}")
    vpd_extracted = extract_vpd(clean_log_lines(vpd_log_path), controller)

    pn_io = part_number if part_number not in ("", "-") else get_log_package_pn(folder_name)
    out_dir, _ = resolve_output_paths(output_base_raw, target_sn, is_chassis=False, unit_root=logical_unit_root, part_number=pn_io)
    saved_paths = []
    fw_name = format_report_filename("fw", target_sn)
    fw_out_path = os.path.join(out_dir, fw_name)
    write_extracted_file(fw_out_path, fw_extracted, trim_last_newline=True)
    saved_paths.append(fw_out_path)
    log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {fw_name} ({len(fw_extracted)} dòng) tại:{Color.RESET}")
    log_print(f"  {Color.BOLD}{Color.WHITE}➜ {fw_out_path}{Color.RESET}")

    vpd_name = format_report_filename("vpd", target_sn)
    vpd_out_path = os.path.join(out_dir, vpd_name)
    write_extracted_file(vpd_out_path, vpd_extracted, trim_last_newline=True)
    saved_paths.append(vpd_out_path)
    log_print(f"{Color.BRIGHT_GREEN}✔ Đã lưu {vpd_name} ({len(vpd_extracted)} dòng) tại:{Color.RESET}")
    log_print(f"  {Color.BOLD}{Color.WHITE}➜ {vpd_out_path}{Color.RESET}")
    return "IO", controller, out_dir, saved_paths
