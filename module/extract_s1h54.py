"""HPE MSA 2U Drive Enclosure (PN S1H54-62001 / S1H54A & S1H55-62001 / S1H55A) FW & VPD extraction."""

import os
import re

from .log_io import clean_log_lines, find_step_dir, get_log_package_pn, to_long_path

S1H54_PART_NUMBER = "S1H54-62001"
S1H54_ALIASES = ("S1H54-62001", "S1H54A")
S1H54_UNIT_TYPE = "Chas S1H54"

S1H55_PART_NUMBER = "S1H55-62001"
S1H55_ALIASES = ("S1H55-62001", "S1H55A")
S1H55_UNIT_TYPE = "Chas S1H55"

HPE_JBOD_2U_PART_NUMBERS = (S1H54_PART_NUMBER, S1H55_PART_NUMBER)
_ALIAS_TO_CANONICAL_PN = {
    **{alias: S1H54_PART_NUMBER for alias in S1H54_ALIASES},
    **{alias: S1H55_PART_NUMBER for alias in S1H55_ALIASES},
}

_STEP06_LEFT_HEX_RE = re.compile(
    r"^([0-9a-f]{4}:\s+(?:[0-9a-f]{2}\s+){16}\s.{16})\s+[|+-]\s+",
    re.IGNORECASE,
)
_VPD_ROW_HEX_RE = re.compile(
    r"^(?:\|0509\|)?([0-9a-f]{4}):\s+((?:[0-9a-f]{2}\s+){15}[0-9a-f]{2})\b",
    re.IGNORECASE,
)

_STEP06_VPD16_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x00C0, 0x10))
_STEP06_VPD40_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x0070, 0x10))
_STEP06_VPD48_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x0060, 0x10))

_STEP07_VPD18_LOW_OFFSETS = tuple(f"{off:04x}" for off in range(0x0000, 0x00B0, 0x10))
_STEP07_VPD18_HIGH_OFFSETS = tuple(f"{off:04x}" for off in range(0x0300, 0x0380, 0x10))
_STEP07_VPD49_LOW_OFFSETS = _STEP07_VPD18_LOW_OFFSETS
_STEP07_VPD49_HIGH_OFFSETS = ("0360", "0370")
_STEP07_VPD60_LOW_OFFSETS = _STEP07_VPD18_LOW_OFFSETS
_STEP07_VPD60_HIGH_OFFSETS = ("0360", "0370", "0380")


def detect_s1h54_family_pn(folder_name="", part_number="", test_results_dir=None):
    """Return canonical 'S1H54-62001' or 'S1H55-62001' when package/metadata/PCD matches."""
    pn_norm = (part_number or "").strip().upper()
    if pn_norm in _ALIAS_TO_CANONICAL_PN:
        return _ALIAS_TO_CANONICAL_PN[pn_norm]

    pkg_pn = (get_log_package_pn(folder_name or "") or "").strip().upper()
    if pkg_pn in _ALIAS_TO_CANONICAL_PN:
        return _ALIAS_TO_CANONICAL_PN[pkg_pn]

    m_tok = re.search(
        r"(?<![A-Z0-9])(S1H54-62001|S1H54A|S1H55-62001|S1H55A)(?![A-Z0-9])",
        (folder_name or "").upper(),
    )
    if m_tok:
        return _ALIAS_TO_CANONICAL_PN[m_tok.group(1)]

    if (not pn_norm or pn_norm == "-") and not pkg_pn and test_results_dir:
        try:
            vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
            vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
            long_p = to_long_path(vpd_log_path)
            if os.path.isfile(long_p):
                with open(long_p, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read(32768)
                m_pcd = re.search(
                    r"Initializing PCD Object - (S1H54-62001|S1H54A|S1H55-62001|S1H55A)\b|"
                    r"key=pn[^\r\n]*=>\s*'(S1H54-62001|S1H54A|S1H55-62001|S1H55A)'",
                    content,
                    re.IGNORECASE,
                )
                if m_pcd:
                    tok = (m_pcd.group(1) or m_pcd.group(2)).upper()
                    return _ALIAS_TO_CANONICAL_PN[tok]
        except Exception:
            pass
    return ""


def check_is_s1h54(folder_name="", part_number="", test_results_dir=None):
    """Return True when package name, metadata PN, or Step 07 PCD identifies S1H54-62001 / S1H54A."""
    return detect_s1h54_family_pn(folder_name, part_number, test_results_dir=test_results_dir) == S1H54_PART_NUMBER


def check_is_s1h55(folder_name="", part_number="", test_results_dir=None):
    """Return True when package name, metadata PN, or Step 07 PCD identifies S1H55-62001 / S1H55A."""
    return detect_s1h54_family_pn(folder_name, part_number, test_results_dir=test_results_dir) == S1H55_PART_NUMBER


def _strip_step06_left_col(line, is_header=False):
    """Extract left column ('AFTER VPD PROGRAMMING') from Step 06 side-by-side table."""
    stripped = line.rstrip("\r\n")
    if is_header:
        return re.split(r"\s+[|+]\s+", stripped, maxsplit=1)[0].rstrip()
    m = _STEP06_LEFT_HEX_RE.match(stripped)
    if m:
        return m.group(1).rstrip()
    # Fallback when separator is malformed or already single-column
    return re.split(r"\s+[|+-]\s+(?=[0-9a-f]{4}:)", stripped, maxsplit=1)[0].rstrip()


def extract_s1h54_fw_summary(s07_clean_lines, part_number=S1H54_PART_NUMBER):
    """Extract the last complete 23-line firmware/VPD/PCM summary from Step 07 vpd_validation."""
    last_block = None
    total = len(s07_clean_lines)
    for idx, line in enumerate(s07_clean_lines):
        if not line.startswith("|0250|Canister firmware "):
            continue
        if idx + 22 >= total:
            continue
        raw_block = s07_clean_lines[idx:idx + 23]
        if not all(item.startswith("|0250|") for item in raw_block):
            continue
        clean_block = [item[6:].rstrip() for item in raw_block]
        if (
            clean_block[0].startswith("Canister firmware")
            and clean_block[14].startswith("Midplane CPLD")
            and clean_block[15].startswith("PCM 1 firmware")
            and clean_block[16].startswith("PCM 2 firmware")
            and clean_block[22].startswith("Battery 2 firmware")
        ):
            last_block = clean_block

    if last_block is None:
        raise ValueError(f"{part_number}: missing complete 23-line firmware summary in Step 07 vpd_validation")
    return last_block


def _extract_step06_blocks_by_header(s06_raw_lines, header_prefix, required_offsets, left_only):
    """Capture all matching Step 06 VPD blocks carrying the required hex offsets."""
    results = []
    idx = 0
    total = len(s06_raw_lines)
    while idx < total:
        raw_line = s06_raw_lines[idx].rstrip("\r\n")
        if raw_line.startswith(header_prefix):
            hdr = _strip_step06_left_col(raw_line, is_header=True) if left_only else raw_line.rstrip()
            rows_by_off = {}
            j = idx + 1
            while j < total:
                row_line = s06_raw_lines[j].rstrip("\r\n")
                m_off = re.match(r"^([0-9a-f]{4}):", row_line, re.IGNORECASE)
                if not m_off:
                    break
                off = m_off.group(1).lower()
                val = _strip_step06_left_col(row_line, is_header=False) if left_only else row_line.rstrip()
                rows_by_off[off] = val
                j += 1
            if all(off in rows_by_off for off in required_offsets):
                results.append([hdr] + [rows_by_off[off] for off in required_offsets])
            idx = j
            continue
        idx += 1
    return results


def extract_s1h54_step06_blocks(s06_raw_lines, part_number=S1H54_PART_NUMBER):
    """Extract VPD 16 (diff), VPD 40, VPD 41, and both VPD 48 left-column blocks from Step 06 write_vpd."""
    vpd16_hits = _extract_step06_blocks_by_header(
        s06_raw_lines, "VPD 16 (1) - Midplane A -", _STEP06_VPD16_OFFSETS, left_only=False
    )
    if not vpd16_hits:
        raise ValueError(f"{part_number}: missing complete VPD 16 (0000..00b0) block in Step 06 write_vpd")

    vpd40_hits = _extract_step06_blocks_by_header(
        s06_raw_lines, "VPD 40 (1) - PSMI PCM 1 A -", _STEP06_VPD40_OFFSETS, left_only=True
    )
    if not vpd40_hits:
        raise ValueError(f"{part_number}: missing complete VPD 40 (0000..0060) block in Step 06 write_vpd")

    vpd41_hits = _extract_step06_blocks_by_header(
        s06_raw_lines, "VPD 41 (1) - PSMI PCM 2 A -", _STEP06_VPD40_OFFSETS, left_only=True
    )
    if not vpd41_hits:
        raise ValueError(f"{part_number}: missing complete VPD 41 (0000..0060) block in Step 06 write_vpd")

    vpd48_hits = _extract_step06_blocks_by_header(
        s06_raw_lines, "VPD 48 (1) - Canister -", _STEP06_VPD48_OFFSETS, left_only=True
    )
    if len(vpd48_hits) < 2:
        raise ValueError(
            f"{part_number}: expected at least 2 complete VPD 48 blocks in Step 06 write_vpd, found {len(vpd48_hits)}"
        )

    return {
        "vpd16": vpd16_hits[-1],
        "vpd40": vpd40_hits[-1],
        "vpd41": vpd41_hits[-1],
        "vpd48_list": vpd48_hits[-2:],
    }


def _extract_step07_blocks_by_header(s07_clean_lines, header_prefix, required_offsets):
    """Capture all Step 07 '|0608|VPD <id>' + '|0609|Header:' + selected '|0509|' hex blocks."""
    results = []
    total = len(s07_clean_lines)
    idx = 0
    while idx < total:
        line = s07_clean_lines[idx]
        if line.startswith(header_prefix):
            hdr_line = line.rstrip()
            sub_hdr = ""
            rows_by_off = {}
            j = idx + 1
            while j < total:
                cur = s07_clean_lines[j]
                if j > idx and (
                    cur.startswith("|0608|")
                    or cur.startswith("|3898|")
                    or cur.startswith("|0180|")
                ):
                    break
                if cur.startswith("|0609|Header:") and not sub_hdr:
                    sub_hdr = cur.rstrip()
                else:
                    m_row = re.match(r"^\|0509\|([0-9a-f]{4}):", cur, re.IGNORECASE)
                    if m_row:
                        rows_by_off[m_row.group(1).lower()] = cur.rstrip()
                j += 1

            if sub_hdr and all(off in rows_by_off for off in required_offsets):
                results.append([hdr_line, sub_hdr] + [rows_by_off[off] for off in required_offsets])
            idx = j
            continue
        idx += 1
    return results


def extract_s1h54_step07_blocks(s07_clean_lines, part_number=S1H54_PART_NUMBER):
    """Extract VPD 18, VPD 19, two VPD 49 blocks, VPD 60, and VPD 61 from Step 07 vpd_validation."""
    vpd18_offsets = _STEP07_VPD18_LOW_OFFSETS + _STEP07_VPD18_HIGH_OFFSETS
    vpd18_hits = _extract_step07_blocks_by_header(
        s07_clean_lines, "|0608|VPD 18 (1) - Midplane Customer A", vpd18_offsets
    )
    if not vpd18_hits:
        raise ValueError(f"{part_number}: missing complete VPD 18 block in Step 07 vpd_validation")

    vpd19_hits = _extract_step07_blocks_by_header(
        s07_clean_lines, "|0608|VPD 19 (1) - Midplane Customer B", vpd18_offsets
    )
    if not vpd19_hits:
        raise ValueError(f"{part_number}: missing complete VPD 19 block in Step 07 vpd_validation")

    vpd49_offsets = _STEP07_VPD49_LOW_OFFSETS + _STEP07_VPD49_HIGH_OFFSETS
    vpd49_hits = _extract_step07_blocks_by_header(
        s07_clean_lines, "|0608|VPD 49 (1) - Canister Customer", vpd49_offsets
    )
    if len(vpd49_hits) < 2:
        raise ValueError(
            f"{part_number}: expected at least 2 complete VPD 49 blocks in Step 07 vpd_validation, found {len(vpd49_hits)}"
        )

    vpd60_offsets = _STEP07_VPD60_LOW_OFFSETS + _STEP07_VPD60_HIGH_OFFSETS
    vpd60_hits = _extract_step07_blocks_by_header(
        s07_clean_lines, "|0608|VPD 60 (1) - PSMI PCM 1 Customer", vpd60_offsets
    )
    if not vpd60_hits:
        raise ValueError(f"{part_number}: missing complete VPD 60 block in Step 07 vpd_validation")

    vpd61_hits = _extract_step07_blocks_by_header(
        s07_clean_lines, "|0608|VPD 61 (1) - PSMI PCM 2 Customer", vpd60_offsets
    )
    if not vpd61_hits:
        raise ValueError(f"{part_number}: missing complete VPD 61 block in Step 07 vpd_validation")

    return {
        "vpd18": vpd18_hits[-1],
        "vpd19": vpd19_hits[-1],
        "vpd49_list": vpd49_hits[-2:],
        "vpd60": vpd60_hits[-1],
        "vpd61": vpd61_hits[-1],
    }


def _decode_vpd_hex_map(block_lines):
    """Map lowercase hex offset -> 16-byte list from a VPD block."""
    hex_map = {}
    for line in block_lines:
        m = _VPD_ROW_HEX_RE.match(line)
        if m:
            hex_map[m.group(1).lower()] = [int(tok, 16) for tok in m.group(2).split()]
    return hex_map


def _decode_ascii_slice(byte_values):
    """Decode null/0xff-terminated ASCII token from byte list."""
    out = []
    for b in byte_values:
        if b in (0x00, 0xFF):
            break
        if 32 <= b <= 126:
            out.append(chr(b))
    return "".join(out).strip()


def validate_s1h54_target_sn(s07_blocks, s07_clean_lines, target_sn, part_number=S1H54_PART_NUMBER):
    """Verify VPD 18/19 customer_sn & tla_sn hex values and validation lines match target_sn."""
    target_norm = (target_sn or "").strip().upper()
    if not target_norm:
        raise ValueError(f"{part_number}: target_sn cannot be empty")

    for label, key in (("VPD 18", "vpd18"), ("VPD 19", "vpd19")):
        hex_map = _decode_vpd_hex_map(s07_blocks[key])
        for off in ("0070", "0080", "0320", "0330"):
            if off not in hex_map or len(hex_map[off]) < 16:
                raise ValueError(f"{part_number}: missing {label} offset {off} for SN validation")
        customer_sn = _decode_ascii_slice(hex_map["0070"][8:] + hex_map["0080"]).upper()
        tla_sn = _decode_ascii_slice(hex_map["0320"] + hex_map["0330"]).upper()
        if not customer_sn or customer_sn != target_norm:
            raise ValueError(
                f"{part_number}: {label} customer_sn '{customer_sn}' does not match target SN '{target_norm}'"
            )
        if not tla_sn or tla_sn != target_norm:
            raise ValueError(
                f"{part_number}: {label} tla_sn '{tla_sn}' does not match target SN '{target_norm}'"
            )

    # Cross-check Step 07 Checking chassis customer VPD (ID = 18 / 19) validation lines if present
    active_vpd = None
    cur_field = None
    for line in s07_clean_lines:
        m_chk = re.search(r"Checking chassis customer VPD \(ID = (18|19)\)", line)
        if m_chk:
            active_vpd = m_chk.group(1)
            cur_field = None
            continue
        if active_vpd and (line.startswith("|0608|") or line.startswith("|0180|Sending GEM cmd vpd ")):
            active_vpd = None
            cur_field = None
            continue
        if not active_vpd:
            continue
        m_name = re.search(r"name:\s*([a-z0-9_]+)\s*,", line, re.IGNORECASE)
        if m_name:
            cur_field = m_name.group(1).lower()
            continue
        if cur_field in ("customer_sn", "tla_sn"):
            m_got = re.search(r"got:\s*\[([^\]]*)\]", line)
            if m_got:
                got_val = m_got.group(1).strip().upper()
                if got_val != target_norm:
                    raise ValueError(
                        f"{part_number}: VPD {active_vpd} validation {cur_field} '{got_val}' "
                        f"does not match target SN '{target_norm}'"
                    )


def extract_s1h54_logs(test_results_dir, target_sn, part_number=S1H54_PART_NUMBER):
    """Extract the 181-line S1H54/S1H55 FW + VPD report matching Section 4 FAIR pages 2–4."""
    s06_dir = find_step_dir(test_results_dir, "write_vpd")
    s07_dir = find_step_dir(test_results_dir, "vpd_validation")

    s06_log_path = os.path.join(s06_dir, "debug.log")
    s07_log_path = os.path.join(s07_dir, "debug.log")
    if not os.path.isfile(to_long_path(s06_log_path)):
        raise FileNotFoundError(f"{part_number}: missing write_vpd debug.log at {s06_log_path}")
    if not os.path.isfile(to_long_path(s07_log_path)):
        raise FileNotFoundError(f"{part_number}: missing vpd_validation debug.log at {s07_log_path}")

    with open(to_long_path(s06_log_path), "r", encoding="utf-8", errors="ignore") as f:
        s06_raw_lines = f.readlines()
    s07_clean_lines = [line.rstrip("\r\n") for line in clean_log_lines(s07_log_path)]

    fw_summary = extract_s1h54_fw_summary(s07_clean_lines, part_number=part_number)
    s06_blocks = extract_s1h54_step06_blocks(s06_raw_lines, part_number=part_number)
    s07_blocks = extract_s1h54_step07_blocks(s07_clean_lines, part_number=part_number)
    validate_s1h54_target_sn(s07_blocks, s07_clean_lines, target_sn, part_number=part_number)

    sections = [
        fw_summary,
        s06_blocks["vpd16"],
        s07_blocks["vpd18"],
        s07_blocks["vpd19"],
        s07_blocks["vpd49_list"][0],
        s07_blocks["vpd49_list"][1],
        s07_blocks["vpd60"],
        s07_blocks["vpd61"],
        s06_blocks["vpd40"],
        s06_blocks["vpd41"],
        s06_blocks["vpd48_list"][0],
        s06_blocks["vpd48_list"][1],
    ]

    assembled = []
    for idx, section in enumerate(sections):
        if idx > 0:
            assembled.append("")
        assembled.extend(section)

    return [line + "\n" for line in assembled], s07_log_path


def extract_s1h55_logs(test_results_dir, target_sn):
    """Extract the 181-line S1H55-62001 FW + VPD report (same layout as S1H54-62001)."""
    return extract_s1h54_logs(test_results_dir, target_sn, part_number=S1H55_PART_NUMBER)
