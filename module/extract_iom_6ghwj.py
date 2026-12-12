"""Dell Controller IOM 6GHWJ & XR0PC FW_VPD.txt extraction."""

import os
import re

from .extract_rpc73 import find_rpc73_fw_step_dir
from .log_io import clean_log_lines, find_step_dir, get_log_package_pn, to_long_path

IOM_6GHWJ_PART_NUMBER = "6GHWJ"
IOM_XR0PC_PART_NUMBER = "XR0PC"
IOM_ME5_EBOD_PART_NUMBERS = (IOM_6GHWJ_PART_NUMBER, IOM_XR0PC_PART_NUMBER)
IOM_6GHWJ_REPORT_NAME = "FW_VPD.txt"

_VPD49_LOW_OFFSETS = tuple(range(0x0000, 0x00E0, 0x10))
_VPD49_HIGH_OFFSETS = tuple(range(0x0360, 0x03C0, 0x10))
_VPD49_ALL_OFFSETS = _VPD49_LOW_OFFSETS + _VPD49_HIGH_OFFSETS
_CHECK_VPD49_HEADER = re.compile(r"^\|3898\|Checking (ctrl[ab]) customer VPD \(ID = 49\)")


def _normalize_me5_iom_pn(pn):
    """Normalize Dell 6GHWJ / XR0PC part numbers (supports optional 0-prefix and DH- prefix)."""
    token = (pn or "").strip().upper()
    if token.startswith("DH-"):
        token = token[3:]
    if len(token) == 6 and token.startswith("0") and token[1:] in IOM_ME5_EBOD_PART_NUMBERS:
        token = token[1:]
    return token if token in IOM_ME5_EBOD_PART_NUMBERS else ""


def detect_iom_me5_pn(test_results_dir=None, folder_name="", part_number=""):
    """Return canonical PN ('6GHWJ' or 'XR0PC') when package/metadata/PCD identifies Dell ME5 IOM."""
    pn_norm = _normalize_me5_iom_pn(part_number)
    if pn_norm:
        return pn_norm

    pkg_pn = get_log_package_pn(folder_name or "")
    pkg_norm = _normalize_me5_iom_pn(pkg_pn)
    if pkg_norm:
        return pkg_norm

    m_tok = re.search(
        r"(?<![A-Z0-9])(?:DH-|0)?(6GHWJ|XR0PC)(?![A-Z0-9])",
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
                    r"Initializing PCD Object - (6GHWJ|XR0PC)\b|"
                    r"key=pn[^\r\n]*=>\s*'(?:DH-|0)?(6GHWJ|XR0PC)'",
                    content,
                    re.IGNORECASE,
                )
                if m_pcd:
                    return (m_pcd.group(1) or m_pcd.group(2)).upper()
        except Exception:
            pass
    return ""


def check_is_iom_6ghwj(test_results_dir=None, folder_name="", part_number=""):
    """Return True when package metadata, folder name, or Step 07 PCD identifies IOM 6GHWJ."""
    return (
        detect_iom_me5_pn(
            test_results_dir=test_results_dir,
            folder_name=folder_name,
            part_number=part_number,
        )
        == IOM_6GHWJ_PART_NUMBER
    )


def check_is_iom_xr0pc(test_results_dir=None, folder_name="", part_number=""):
    """Return True when package metadata, folder name, or Step 07 PCD identifies IOM XR0PC."""
    return (
        detect_iom_me5_pn(
            test_results_dir=test_results_dir,
            folder_name=folder_name,
            part_number=part_number,
        )
        == IOM_XR0PC_PART_NUMBER
    )


def extract_iom_6ghwj_vpd49(s7_lines, target_sn):
    """Pair the target serial's VPD 49 dump (0000..00d0 & 0360..03b0) with full validation."""
    sn_up = (target_sn or "").strip().upper()
    if not sn_up:
        raise ValueError("IOM 6GHWJ Step 07: empty target serial number")

    starts = [i for i, row in enumerate(s7_lines) if row.startswith("|0608|VPD 49 (1) - Canister Customer")]
    expected_serial = sn_up.encode("ascii", errors="replace")

    for start, end in zip(starts, starts[1:] + [len(s7_lines)]):
        dump = {}
        for i in range(start + 2, end):
            match = re.match(r"^\|0509\|([0-9a-fA-F]{4}):((?: [0-9a-fA-F]{2}){16})\s", s7_lines[i])
            if not match:
                break
            offset = int(match[1], 16)
            if offset in _VPD49_ALL_OFFSETS:
                dump[offset] = (s7_lines[i].rstrip("\r\n"), bytes.fromhex(match[2]))

        if not {0x20, 0x30, 0x40}.issubset(dump):
            continue

        serial = (dump[0x20][1][8:] + dump[0x30][1] + dump[0x40][1][:8]).split(b"\0", 1)[0]
        if serial.upper() != expected_serial:
            continue

        if start + 1 >= len(s7_lines) or not s7_lines[start + 1].startswith("|0609|Header:"):
            raise ValueError(f"IOM 6GHWJ Step 07: missing |0609|Header for {sn_up}")

        missing = [f"{off:04x}" for off in _VPD49_ALL_OFFSETS if off not in dump]
        if missing:
            raise ValueError(
                f"IOM 6GHWJ Step 07: incomplete VPD 49 hex dump for {sn_up} (missing {', '.join(missing)})"
            )

        boundary = next(
            (i for i in range(start + 2, end) if s7_lines[i].startswith(("|3896|Reading customer VPD", "|3898|Checking "))),
            None,
        )
        m_hdr = _CHECK_VPD49_HEADER.match(s7_lines[boundary]) if boundary is not None else None
        if not m_hdr:
            raise ValueError(f"IOM 6GHWJ Step 07: missing VPD 49 validation header for {sn_up}")

        controller = m_hdr.group(1)
        in_serial = False
        in_fru_desc = False
        validated_serial = False

        for j in range(boundary + 1, end):
            row = s7_lines[j]
            if row.startswith(("|3896|Reading customer VPD", "|3898|Checking ")):
                break
            if row.startswith("|3908|name: "):
                in_fru_desc = row.startswith("|3908|name: fru_description,")
                in_serial = row.startswith("|3908|name: serial_number,")
            if in_serial and re.fullmatch(
                r"\|4001\|\s*got:\s*\[" + re.escape(sn_up) + r"\]\s*",
                row,
                re.IGNORECASE,
            ):
                validated_serial = True
            if in_fru_desc and row.startswith("|4021|") and s7_lines[j - 1].startswith("|4004|result:"):
                if not validated_serial:
                    raise ValueError(f"IOM 6GHWJ Step 07: VPD 49 validation serial does not match {sn_up}")
                vpd49_low = [
                    s7_lines[start].rstrip("\r\n"),
                    s7_lines[start + 1].rstrip("\r\n"),
                ] + [dump[off][0] for off in _VPD49_LOW_OFFSETS]
                vpd49_high = [dump[off][0] for off in _VPD49_HIGH_OFFSETS]
                validation_lines = [line.rstrip("\r\n") for line in s7_lines[boundary : j + 1]]
                return controller, vpd49_low, vpd49_high, validation_lines

        raise ValueError(f"IOM 6GHWJ Step 07: incomplete VPD 49 fru_description validation for {sn_up}")

    raise ValueError(f"IOM 6GHWJ Step 07: VPD 49 dump not found for {sn_up}")


def detect_iom_6ghwj_controller_from_vpd(s7_lines, target_sn):
    """Determine 'ctrla' or 'ctrlb' by locating `target_sn` in VPD 49 hex blocks."""
    return extract_iom_6ghwj_vpd49(s7_lines, target_sn)[0]


def _extract_step02_canister_fw_and_match(s2_lines, controller, raw_lines=None):
    """Extract 9-line Canister FW status and FW match blocks for `controller` from Step 02."""
    dev_to_ctrl = {}
    cur_dev = None
    for line in s2_lines:
        m_dev = re.search(r"Device:\s*(sg\d+)", line)
        if m_dev:
            cur_dev = m_dev.group(1)
        m_ctrl = re.search(r"Controller ID:\s*([AB])", line)
        if m_ctrl and cur_dev:
            dev_to_ctrl[cur_dev] = "ctrla" if m_ctrl.group(1) == "A" else "ctrlb"

    canister_occurrences = []
    for i, line in enumerate(s2_lines):
        if re.match(r"^\|0250\|Canister firmware\s*:", line):
            target_ctrl = None
            for j in range(i - 1, max(-1, i - 30), -1):
                m_dev = re.search(r"/dev/(sg\d+)", s2_lines[j])
                if m_dev:
                    target_ctrl = dev_to_ctrl.get(m_dev.group(1))
                    break
            blk = [row.rstrip("\r\n") for row in s2_lines[i : i + 9]]
            canister_occurrences.append((target_ctrl, blk))

    sec1 = None
    for c, blk in canister_occurrences:
        if c == controller:
            sec1 = blk
    if sec1 is None and canister_occurrences:
        if controller == "ctrla" and canister_occurrences[0][0] is None:
            sec1 = canister_occurrences[0][1]
        elif controller == "ctrlb" and len(canister_occurrences) >= 2 and canister_occurrences[-1][0] is None:
            sec1 = canister_occurrences[-1][1]

    if not sec1 or len(sec1) < 9 or not sec1[-1].startswith("|0250|Canister CPLD"):
        raise ValueError(f"IOM 6GHWJ Step 02: missing 9-line Canister firmware block for {controller}")

    src_lines = raw_lines if raw_lines is not None else s2_lines
    sec2_rounds = []
    i = 0
    while i < len(s2_lines):
        if f"|0573|FW match: Component: {controller}" in s2_lines[i]:
            round_lines = []
            while i < len(s2_lines):
                clean_row = s2_lines[i].rstrip("\r\n")
                if "|0573|FW match: Component:" in clean_row and controller not in clean_row:
                    break
                if "|0589|Files to load:" in clean_row or "|0586|Component FW" in clean_row or "|1117|mismatch:" in clean_row:
                    break
                out_row = src_lines[i].rstrip("\r\n") if i < len(src_lines) else clean_row
                round_lines.append(out_row)
                i += 1
            while round_lines and round_lines[-1] == "":
                round_lines.pop()
            if round_lines:
                sec2_rounds.append(round_lines)
            continue
        i += 1

    if not sec2_rounds:
        raise ValueError(f"IOM 6GHWJ Step 02: missing FW match block for {controller}")
    sec2 = sec2_rounds[-1]
    sec2_joined = "\n".join(sec2)
    if "canister_fw" not in sec2_joined or "canister_cpld" not in sec2_joined:
        raise ValueError(f"IOM 6GHWJ Step 02: incomplete FW match block for {controller}")

    return sec1, sec2


def extract_iom_6ghwj_logs(test_results_dir, target_sn, *, part_number=IOM_6GHWJ_PART_NUMBER):
    """Extract 148-line FW_VPD.txt and controller ('ctrla'/'ctrlb') for IOM 6GHWJ or XR0PC."""
    pn = _normalize_me5_iom_pn(part_number) or IOM_6GHWJ_PART_NUMBER
    fw_step_dir = find_rpc73_fw_step_dir(test_results_dir)
    s2_log_path = os.path.join(fw_step_dir, "debug.log")
    s2_lines = clean_log_lines(s2_log_path)

    s2_raw_lines = None
    if pn == IOM_XR0PC_PART_NUMBER:
        with open(to_long_path(s2_log_path), "r", encoding="utf-8", errors="ignore") as f:
            s2_raw_lines = f.readlines()

    vpd_step_dir = find_step_dir(test_results_dir, "vpd_validation")
    s7_lines = clean_log_lines(os.path.join(vpd_step_dir, "debug.log"))

    controller, sec3_low, sec3_high, sec4 = extract_iom_6ghwj_vpd49(s7_lines, target_sn)
    sec1, sec2 = _extract_step02_canister_fw_and_match(s2_lines, controller, raw_lines=s2_raw_lines)

    # 6GHWJ sample uses '\t' on line 40; XR0PC uses a blank line after timestamped FW match.
    sec2_sep = "\n" if pn == IOM_XR0PC_PART_NUMBER else "\t\n"
    out_lines = (
        [line + "\n" for line in sec1]
        + ["\n"]
        + [line + "\n" for line in sec2]
        + [sec2_sep]
        + [line + "\n" for line in sec3_low]
        + ["\n"]
        + [line + "\n" for line in sec3_high]
        + ["\n"]
        + [line + "\n" for line in sec4]
    )
    return out_lines, controller


def extract_iom_xr0pc_logs(test_results_dir, target_sn):
    """Extract 148-line FW_VPD.txt and controller ('ctrla'/'ctrlb') for IOM XR0PC."""
    return extract_iom_6ghwj_logs(test_results_dir, target_sn, part_number=IOM_XR0PC_PART_NUMBER)
