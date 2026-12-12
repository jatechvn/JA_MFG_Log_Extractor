"""Dell Fan 5U (PN 11JVX, 5-fan batch CTO package) FW_VPD.txt extraction."""

import os
import re

from .log_io import find_step_dir, get_log_package_pn, to_long_path

FAN_5U_11JVX_PART_NUMBER = "11JVX"
FAN_5U_REPORT_NAME = "FW_VPD.txt"

_EXPECTED_FAN_FW_KEYS = tuple((i, kind) for i in range(5) for kind in ("config", "deviceFW"))


def check_is_fan_5u_11jvx(test_results_dir=None, folder_name="", part_number=""):
    """Return True when package metadata, name, or Step 07 PCD identifies Dell Fan 5U (11JVX)."""
    pn = (part_number or "").strip().upper() or get_log_package_pn(folder_name or "")
    if pn in (FAN_5U_11JVX_PART_NUMBER, "DH-11JVX"):
        return True

    if test_results_dir and (not pn or pn == "-"):
        try:
            vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
            vpd_log_path = os.path.join(vpd_step_dir, "debug.log")
            long_p = to_long_path(vpd_log_path)
            if os.path.isfile(long_p):
                with open(long_p, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read(32768)
                if "Initializing PCD Object - 11JVX" in content or re.search(
                    r"key=pn[^\r\n]*=>\s*'11JVX'", content
                ):
                    return True
        except Exception:
            pass
    return False


def _flush_complete_snapshot(current_fields):
    """Validate and return ordered 10-line Fan Controller snapshot if complete, else None."""
    if not current_fields or len(current_fields) < len(_EXPECTED_FAN_FW_KEYS):
        return None
    if all(key in current_fields for key in _EXPECTED_FAN_FW_KEYS):
        return [current_fields[key] for key in _EXPECTED_FAN_FW_KEYS]
    return None


def extract_fan_5u_fw_lines(s07_lines, target_fan_idx=None):
    """Extract the 10-line |0250|Fan Controller 0..4 FW snapshot from Step 07 vpd_validation."""
    complete_snapshots = []
    snapshot_by_fan = {}
    current = {}
    last_complete = None

    for line in s07_lines:
        clean = line.rstrip("\r\n")
        m_fan = re.search(r"Start checking fan([0-4]) vendor VPD", clean)
        if m_fan:
            flushed = _flush_complete_snapshot(current)
            if flushed is not None:
                complete_snapshots.append(flushed)
                last_complete = flushed
            elif current:
                raise ValueError("11JVX Step 07: missing or incomplete Fan Controller FW block")
            current = {}
            fan_id = int(m_fan.group(1))
            if last_complete is not None:
                snapshot_by_fan[fan_id] = last_complete
            continue

        m = re.search(r"(\|0250\|Fan Controller ([0-4]) (config|deviceFW)\s*:\s*\S.*)$", clean)
        if not m:
            continue
        key = (int(m.group(2)), m.group(3))
        val = m.group(1)
        if key in current:
            if current[key] == val:
                continue
            flushed = _flush_complete_snapshot(current)
            if flushed is not None:
                complete_snapshots.append(flushed)
                last_complete = flushed
                current = {key: val}
                continue
            raise ValueError(f"11JVX Step 07: conflicting Fan Controller {key[0]} {key[1]}")
        current[key] = val

    flushed = _flush_complete_snapshot(current)
    if flushed is not None:
        complete_snapshots.append(flushed)
    elif current:
        raise ValueError("11JVX Step 07: missing or incomplete Fan Controller FW block")

    if target_fan_idx is not None and target_fan_idx in snapshot_by_fan:
        return snapshot_by_fan[target_fan_idx]
    if complete_snapshots:
        return complete_snapshots[-1]
    raise ValueError("11JVX Step 07: missing or incomplete Fan Controller FW block")


def extract_fan_5u_vpd_block(s06_lines, target_sn):
    """Locate the unique VPD 122..126 Fan Controller block matching `target_sn` in Step 06."""
    sn_up = (target_sn or "").strip().upper()
    if not sn_up:
        raise ValueError("11JVX Step 06: empty target serial number")

    seen_blocks = {}
    matches = []

    for i, raw_line in enumerate(s06_lines):
        line = raw_line.rstrip("\r\n")
        header_left = line.split("|", 1)[0]
        m = re.match(r"^VPD (12[2-6]) \(0\) - Fan Controller VPD ([1-5]) - ", header_left)
        if not m:
            continue
        vpd_id = int(m.group(1))
        fan_num = int(m.group(2))
        if vpd_id - 121 != fan_num:
            raise ValueError(f"11JVX Step 06: Fan Controller number {fan_num} does not match VPD {vpd_id}")

        block_lines = [line[:72]]
        decoded_bytes = bytearray()
        for row_no, offset in enumerate(range(0, 0x100, 0x10), 1):
            if i + row_no >= len(s06_lines):
                raise ValueError(f"11JVX Step 06: VPD {vpd_id} truncated at offset {offset:04x}")
            row = s06_lines[i + row_no].rstrip("\r\n")
            hm = re.match(rf"^{offset:04x}:((?: [0-9a-fA-F]{{2}}){{16}})\s", row)
            if not hm:
                raise ValueError(f"11JVX Step 06: VPD {vpd_id} missing or invalid offset {offset:04x}")
            decoded_bytes.extend(bytes.fromhex(hm.group(1)))
            block_lines.append(row[:72])

        if vpd_id in seen_blocks and seen_blocks[vpd_id] != block_lines:
            raise ValueError(f"11JVX Step 06: conflicting Fan Controller blocks for VPD {vpd_id}")
        if vpd_id in seen_blocks:
            continue
        seen_blocks[vpd_id] = block_lines

        ascii_blob = "".join(chr(b) if 0x20 <= b <= 0x7E else "\x00" for b in decoded_bytes)
        tokens = {tok.strip().upper() for tok in ascii_blob.split("\x00") if tok.strip()}
        if sn_up in tokens:
            matches.append((vpd_id - 122, vpd_id, block_lines))

    if not matches:
        raise ValueError(f"11JVX Step 06: no Fan Controller VPD 122..126 block matches target SN '{sn_up}'")
    if len(matches) > 1:
        raise ValueError(f"11JVX Step 06: multiple Fan Controller VPD blocks match target SN '{sn_up}'")
    return matches[0]


def validate_fan_5u_step07_sn(s07_lines, fan_idx, target_sn):
    """Verify Step 07 vendor VPD validation for `fan{fan_idx}` passed with `target_sn`."""
    sn_up = (target_sn or "").strip().upper()
    in_fan = False
    found_section = False
    for line in s07_lines:
        clean = line.rstrip("\r\n")
        m_start = re.search(r"Start checking (fan[0-4]) vendor VPD", clean)
        if m_start:
            if in_fan:
                break
            if m_start.group(1) == f"fan{fan_idx}":
                in_fan = True
                found_section = True
            continue
        if in_fan and "Start checking " in clean:
            break
        if in_fan:
            m_match = re.search(r"vpd_type 4:\s*\[([^\]]+)\]\s*;\s*want:\s*\[([^\]]+)\]\s*->\s*match", clean)
            if m_match:
                got_sn = m_match.group(1).strip().upper()
                want_sn = m_match.group(2).strip().upper()
                if got_sn == sn_up and want_sn == sn_up:
                    return
                raise ValueError(
                    f"11JVX Step 07: fan{fan_idx} SN '{got_sn}' / want '{want_sn}' contradicts target SN '{sn_up}'"
                )

    if not found_section:
        raise ValueError(f"11JVX Step 07: missing 'Start checking fan{fan_idx} vendor VPD' block for SN '{sn_up}'")
    raise ValueError(f"11JVX Step 07: missing matching vpd_type 4 SN validation for fan{fan_idx} ('{sn_up}')")


def extract_fan_5u_11jvx_logs(test_results_dir, target_sn):
    """Extract 28-line FW_VPD.txt and controller slot id ('fan0'..'fan4') for Dell Fan 5U (11JVX)."""
    s06_dir = find_step_dir(test_results_dir, "write_vpd")
    s06_path = os.path.join(s06_dir, "debug.log")
    s07_dir = find_step_dir(test_results_dir, "vpd_validation")
    s07_path = os.path.join(s07_dir, "debug.log")

    with open(to_long_path(s06_path), "r", encoding="utf-8", errors="ignore") as f:
        s06_lines = f.readlines()
    with open(to_long_path(s07_path), "r", encoding="utf-8", errors="ignore") as f:
        s07_lines = f.readlines()

    fan_idx, _vpd_id, vpd_block = extract_fan_5u_vpd_block(s06_lines, target_sn)
    validate_fan_5u_step07_sn(s07_lines, fan_idx, target_sn)
    fw_lines = extract_fan_5u_fw_lines(s07_lines, target_fan_idx=fan_idx)

    out_lines = [line + "\n" for line in (fw_lines + [""] + vpd_block)]
    return out_lines, f"fan{fan_idx}"
