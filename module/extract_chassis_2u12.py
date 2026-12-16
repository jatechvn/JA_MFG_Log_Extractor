"""Dell Chassis 2U12 (G1JNY / WTK5R) & 2U24 (TYNP0 / W7DDK) extraction."""

import os
import re

from .log_io import clean_log_lines, find_step_dir, get_log_package_pn, to_long_path

CHASSIS_2U12_PART_NUMBERS = ("G1JNY", "WTK5R")
CHASSIS_2U24_PART_NUMBERS = ("TYNP0", "W7DDK")
CHASSIS_2U12_REPORT_NAME = "FW_VPD.txt"

_MIDPLANE_LOW_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x00E0, 0x10))
_MIDPLANE_HIGH_OFFSETS = tuple(f"{off:04x}" for off in range(0x0340, 0x03B0, 0x10))

_MIDPLANE_2U24_LOW_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x00F0, 0x10))
_MIDPLANE_2U24_HIGH_OFFSETS = tuple(f"{off:04x}" for off in range(0x0360, 0x03A0, 0x10))


def _normalize_2u_pn(pn, allowed_pns):
    """Normalize Dell 2U part numbers (supports optional 0-prefix and DH- prefix)."""
    token = (pn or "").strip().upper()
    if token.startswith("DH-"):
        token = token[3:]
    if len(token) == 6 and token.startswith("0") and token[1:] in allowed_pns:
        token = token[1:]
    return token if token in allowed_pns else ""


def _normalize_2u12_pn(pn):
    """Normalize Dell 2U12 part numbers."""
    return _normalize_2u_pn(pn, CHASSIS_2U12_PART_NUMBERS)


def _normalize_2u24_pn(pn):
    """Normalize Dell 2U24 part numbers."""
    return _normalize_2u_pn(pn, CHASSIS_2U24_PART_NUMBERS)


def _detect_chassis_2u_variant_pn(allowed_pns, test_results_dir=None, folder_name="", part_number=""):
    """Detect canonical PN from `allowed_pns` via metadata, folder token, or Step 07 PCD."""
    pn_norm = _normalize_2u_pn(part_number, allowed_pns)
    if pn_norm:
        return pn_norm

    pkg_pn = get_log_package_pn(folder_name or "")
    pkg_norm = _normalize_2u_pn(pkg_pn, allowed_pns)
    if pkg_norm:
        return pkg_norm

    pn_alt = "|".join(re.escape(p) for p in allowed_pns)
    m_tok = re.search(
        rf"(?<![A-Z0-9])(?:DH-|0)?({pn_alt})(?![A-Z0-9])",
        (folder_name or "").upper(),
    )
    if m_tok:
        return m_tok.group(1)

    pn_clean = (part_number or "").strip().upper()
    if (not pn_clean or pn_clean == "-") and not pkg_pn and test_results_dir:
        try:
            vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
            vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
            long_p = to_long_path(vpd_log_path)
            if os.path.isfile(long_p):
                with open(long_p, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read(32768)
                m_pcd = re.search(
                    rf"Initializing PCD Object - ({pn_alt})\b|"
                    rf"key=pn[^\r\n]*=>\s*'(?:DH-|0)?({pn_alt})'",
                    content,
                    re.IGNORECASE,
                )
                if m_pcd:
                    return (m_pcd.group(1) or m_pcd.group(2)).upper()
        except Exception:
            pass
    return ""


def detect_chassis_2u12_pn(test_results_dir=None, folder_name="", part_number=""):
    """Return canonical PN ('G1JNY' or 'WTK5R') when package/metadata/PCD identifies Dell 2U12."""
    return _detect_chassis_2u_variant_pn(
        CHASSIS_2U12_PART_NUMBERS,
        test_results_dir=test_results_dir,
        folder_name=folder_name,
        part_number=part_number,
    )


def check_is_chassis_2u12(test_results_dir=None, folder_name="", part_number=""):
    """Return True when Dell Chassis 2U12 (G1JNY / WTK5R) is detected."""
    return bool(
        detect_chassis_2u12_pn(
            test_results_dir=test_results_dir,
            folder_name=folder_name,
            part_number=part_number,
        )
    )


def detect_chassis_2u24_pn(test_results_dir=None, folder_name="", part_number=""):
    """Return canonical PN ('TYNP0' or 'W7DDK') when package/metadata/PCD identifies Dell 2U24."""
    return _detect_chassis_2u_variant_pn(
        CHASSIS_2U24_PART_NUMBERS,
        test_results_dir=test_results_dir,
        folder_name=folder_name,
        part_number=part_number,
    )


def check_is_chassis_2u24(test_results_dir=None, folder_name="", part_number=""):
    """Return True when Dell Chassis 2U24 (TYNP0 / W7DDK) is detected."""
    return bool(
        detect_chassis_2u24_pn(
            test_results_dir=test_results_dir,
            folder_name=folder_name,
            part_number=part_number,
        )
    )


def _extract_vpd18_dump(
    clean_lines,
    low_offsets=_MIDPLANE_LOW_OFFSETS,
    high_offsets=_MIDPLANE_HIGH_OFFSETS,
    label="2U12",
):
    """Locate VPD 18 (1) Midplane Customer A header and return (idx, low_block, high_block)."""
    vpd18_idx = None
    for idx, raw in enumerate(clean_lines):
        stripped = raw.rstrip("\r\n")
        if re.search(r"\|0608\|VPD 18 \(1\) - Midplane Customer A\b", stripped):
            vpd18_idx = idx
            break

    if vpd18_idx is None:
        raise ValueError(f"{label} VPD 18: missing '|0608|VPD 18 (1) - Midplane Customer A' header")
    if vpd18_idx + 1 >= len(clean_lines):
        raise ValueError(f"{label} VPD 18: truncated after |0608| header")

    line_0608 = clean_lines[vpd18_idx].rstrip("\r\n") + "\n"
    line_0609_raw = clean_lines[vpd18_idx + 1].rstrip("\r\n")
    if not re.search(r"\|0609\|Header:\s*VPD 18 \(1\) - Midplane Customer A\b", line_0609_raw):
        raise ValueError(f"{label} VPD 18: missing '|0609|Header: VPD 18 (1) - Midplane Customer A'")
    line_0609 = line_0609_raw + "\n"

    offset_map = {}
    for raw in clean_lines[vpd18_idx + 2 :]:
        stripped = raw.rstrip("\r\n")
        if not stripped.startswith("|0509|"):
            break
        m_off = re.match(r"^\|0509\|([0-9a-fA-F]{4}):", stripped)
        if m_off:
            offset_map[m_off.group(1).lower()] = stripped + "\n"

    missing_low = [off for off in low_offsets if off not in offset_map]
    if missing_low:
        raise ValueError(f"{label} VPD 18: missing low dump offset(s): {', '.join(missing_low)}")

    missing_high = [off for off in high_offsets if off not in offset_map]
    if missing_high:
        raise ValueError(f"{label} VPD 18: missing high dump offset(s): {', '.join(missing_high)}")

    vpd18_low = [line_0608, line_0609] + [offset_map[off] for off in low_offsets]
    vpd18_high = [offset_map[off] for off in high_offsets]
    return vpd18_idx, vpd18_low, vpd18_high


def _extract_last_midplane_status(clean_lines, before_idx, label="2U12"):
    """Extract the last complete 3-line |0250|Midplane status block before `before_idx`."""
    blocks = []
    current = []
    for raw in clean_lines[:before_idx]:
        stripped = raw.rstrip("\r\n")
        if re.match(r"^\|0250\|Midplane VPD structure\b", stripped):
            current = [stripped + "\n"]
        elif re.match(r"^\|0250\|Midplane VPD CRC\b", stripped):
            current = current + [stripped + "\n"] if len(current) == 1 else []
        elif re.match(r"^\|0250\|Midplane CPLD\b", stripped):
            if len(current) == 2:
                blocks.append(current + [stripped + "\n"])
            current = []

    if not blocks:
        raise ValueError(f"{label} VPD 18: missing complete '|0250|Midplane' status block before VPD 18 dump")
    return blocks[-1]


def _extract_vpd18_validation_table(clean_lines, start_idx, target_sn="", label="2U12"):
    """Extract the 'Checking chassis customer VPD (ID = 18)' validation table and verify target_sn."""
    check_idx = None
    for idx in range(start_idx, len(clean_lines)):
        stripped = clean_lines[idx].rstrip("\r\n")
        if "Checking chassis customer VPD (ID = 18)" in stripped:
            check_idx = idx
            break

    if check_idx is None:
        raise ValueError(f"{label} VPD 18: missing 'Checking chassis customer VPD (ID = 18)' section")

    table_lines = []
    in_fru_desc = False
    saw_fru_result = False
    completed = False

    for raw in clean_lines[check_idx:]:
        stripped = raw.rstrip("\r\n")
        if "Checking chassis customer VPD (ID = 19)" in stripped or "Reading customer VPD (ID = 19)" in stripped:
            break
        table_lines.append(stripped + "\n")
        if "name: fru_description" in stripped:
            in_fru_desc = True
        elif in_fru_desc and "result:" in stripped:
            saw_fru_result = True
        elif saw_fru_result and re.match(r"^\|\d+\|-{20,}$", stripped):
            completed = True
            break

    if not completed:
        raise ValueError(f"{label} VPD 18: truncated 'Checking chassis customer VPD (ID = 18)' validation table")

    sn_up = (target_sn or "").strip().upper()
    if sn_up:
        in_sn_field = False
        got_sn = None
        for line in table_lines:
            stripped = line.rstrip("\r\n")
            if "name: serial_number" in stripped:
                in_sn_field = True
                continue
            if in_sn_field:
                if re.match(r"^\|\d+\|-{20,}$", stripped) or "|3908|name:" in stripped:
                    break
                m_got = re.search(r"got:\s*\[([^\]]+)\]", stripped)
                if m_got:
                    got_sn = m_got.group(1).strip()
                    break

        if got_sn is None:
            raise ValueError(f"{label} VPD 18: missing serial_number validation for target SN '{sn_up}'")
        if got_sn.upper() != sn_up:
            raise ValueError(f"{label} VPD 18: serial_number mismatch (expected '{sn_up}', got '{got_sn}')")

    return table_lines


def extract_chassis_2u12_vpd(clean_lines, target_sn=""):
    """Extract the 129-line FW_VPD.txt report from cleaned Step 07 vpd_validation lines."""
    vpd18_idx, vpd18_low, vpd18_high = _extract_vpd18_dump(clean_lines)
    midplane_lines = _extract_last_midplane_status(clean_lines, vpd18_idx)
    vpd18_check_lines = _extract_vpd18_validation_table(clean_lines, vpd18_idx + 2, target_sn=target_sn)

    return (
        midplane_lines
        + ["\n"]
        + vpd18_low
        + ["\n"]
        + vpd18_high
        + ["\n"]
        + vpd18_check_lines
        + ["\n"]
    )


def extract_chassis_2u12_logs(test_results_dir, target_sn=""):
    """Locate Step 07 vpd_validation/debug.log and extract 2U12 FW_VPD.txt lines."""
    vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
    vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
    clean_lines = clean_log_lines(vpd_log_path)
    out_lines = extract_chassis_2u12_vpd(clean_lines, target_sn=target_sn)
    return out_lines, vpd_log_path


def extract_chassis_2u24_vpd(clean_lines, target_sn=""):
    """Extract the 126-line <SN>.txt report from cleaned Step 07 vpd_validation lines (no EOF newline)."""
    vpd18_idx, vpd18_low, vpd18_high = _extract_vpd18_dump(
        clean_lines,
        low_offsets=_MIDPLANE_2U24_LOW_OFFSETS,
        high_offsets=_MIDPLANE_2U24_HIGH_OFFSETS,
        label="2U24",
    )
    midplane_lines = _extract_last_midplane_status(clean_lines, vpd18_idx, label="2U24")
    vpd18_check_lines = _extract_vpd18_validation_table(
        clean_lines,
        vpd18_idx + 2,
        target_sn=target_sn,
        label="2U24",
    )

    return (
        midplane_lines
        + ["\n"]
        + vpd18_low
        + ["\n"]
        + vpd18_high
        + ["\n"]
        + vpd18_check_lines
    )


def extract_chassis_2u24_logs(test_results_dir, target_sn=""):
    """Locate Step 07 vpd_validation/debug.log and extract 2U24 <SN>.txt lines."""
    vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
    vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
    clean_lines = clean_log_lines(vpd_log_path)
    out_lines = extract_chassis_2u24_vpd(clean_lines, target_sn=target_sn)
    return out_lines, vpd_log_path
