"""Dell 5U chassis FW/VPD extraction helpers specific to PN F8JVR."""

import os
import re

from .log_io import to_long_path

_F8JVR_FW_KEYS = (
    "Midplane VPD structure",
    "Midplane VPD CRC",
    "Midplane CPLD",
    "PCM 1 firmware",
    "PCM 2 firmware",
    "PCM 1 VPD structure",
    "PCM 2 VPD structure",
    "PCM 1 VPD CRC",
    "PCM 2 VPD CRC",
    *(f"Fan Controller {i} {kind}" for i in range(5) for kind in ("config", "deviceFW")),
    *(f"Sled {sled} Element {elem} Firmware" for sled in (1, 2) for elem in range(4)),
)

_F8JVR_CUSTOMER_FIELDS = (
    'FRUID Ver',
    'oem_id',
    'config_selector',
    'reserved',
    'part_number',
    'serial_number',
    'revision',
    'customer_pn',
    'customer_sn',
    'customer_rev',
    'crc',
    'tla_pn',
    'tla_sn',
    'tla_pid',
    'fru_description',
)


def _extract_midplane_validation_lines(lines, part_number="F8JVR"):
    """Read one complete Midplane status block from vpd_validation (Step 07)."""
    markers = ("Midplane VPD structure", "Midplane VPD CRC", "Midplane CPLD")
    for i, line in enumerate(lines):
        if '|0250|Midplane VPD structure' not in line:
            continue
        block = lines[i:i + 3]
        if len(block) == 3 and all(
            f'|0250|{marker}' in row for marker, row in zip(markers, block)
        ):
            return [row[row.index('|0250|'):].rstrip('\r\n') for row in block]
    raise ValueError(f"{part_number}: incomplete Midplane status block in Step 07 vpd_validation; Step 02 is not a valid fallback.")


def extract_f8jvr_fw_snapshot(s07_lines):
    """Extract the 27-line F8JVR Step 07 FW snapshot (Midplane, PCM, Fan, and Sled FW)."""
    midplane = _extract_midplane_validation_lines(s07_lines, part_number="F8JVR")
    snap_idx = next(
        i for i in range(len(s07_lines) - 2)
        if all(s07_lines[i + offset].endswith(row) for offset, row in enumerate(midplane))
    )
    fields = {}
    for offset_idx in range(snap_idx, len(s07_lines)):
        line = s07_lines[offset_idx]
        if offset_idx > snap_idx and '|0250|Midplane VPD structure' in line:
            break
        m = re.search(r'\|0250\|(([^:|\r\n]+?)\s*:\s*\S.*)$', line)
        if not m:
            continue
        payload, key_raw = m.group(1).rstrip(), m.group(2).strip()
        if key_raw not in _F8JVR_FW_KEYS:
            continue
        if key_raw in fields and fields[key_raw] != payload:
            raise ValueError(f"F8JVR Step 07: conflicting FW field '{key_raw}'")
        fields[key_raw] = payload

    missing = [k for k in _F8JVR_FW_KEYS if k not in fields]
    if missing:
        raise ValueError(f"F8JVR Step 07: missing FW field '{missing[0]}'")
    return [fields[k] for k in _F8JVR_FW_KEYS]


def extract_f8jvr_expander_wwns(s07_lines):
    """Extract sorted gncli exp:0..7 set_ebodvpd 2 WWN lines from Step 07."""
    wwns = {}
    for line in s07_lines:
        m = re.search(r'\|\d{4}\|exp:([0-7]):\s+vpd_type 2:\s+\[([0-9a-fA-F]{16})\]', line)
        if not m:
            continue
        exp_id = int(m.group(1))
        wwn = m.group(2).lower()
        if exp_id in wwns and wwns[exp_id] != wwn:
            raise ValueError(f"F8JVR Step 07: conflicting WWN for exp:{exp_id}")
        wwns[exp_id] = wwn
    for exp_id in range(8):
        if exp_id not in wwns:
            raise ValueError(f"F8JVR Step 07: missing WWN for exp:{exp_id}")
    return [f"gncli exp:{exp_id} set_ebodvpd 2 {wwns[exp_id]}" for exp_id in range(8)]


def extract_f8jvr_vpd16(s07_lines):
    """Extract VPD 16 (1) - Midplane A left column (0000: through 0090:) from Step 07."""
    block = []
    in_b1 = False
    for line in s07_lines:
        if not in_b1 and 'VPD 16 (1) - Midplane A' in line and ('+' in line or '|' in line):
            header = line.split(' + ', 1)[0].split(' | ', 1)[0].rstrip()
            block.append(header)
            in_b1 = True
            continue
        if in_b1:
            stripped = line.strip()
            if re.match(r'^[0-9a-fA-F]{4}:', stripped):
                row = line[:72].rstrip()
                block.append(row)
                if stripped.startswith('0090:'):
                    break
            elif block and len(block) > 1:
                break

    offsets = [m.group(1).lower() for row in block if (m := re.match(r'^([0-9a-fA-F]{4}):', row))]
    expected = [f'{off:04x}' for off in range(0, 0xa0, 0x10)]
    if not block or offsets != expected:
        raise ValueError("F8JVR Step 07: missing or incomplete VPD 16 (1) offsets 0000..0090")
    return block


def extract_f8jvr_vpd18(s07_lines):
    """Extract VPD 18 (1) - Midplane Customer A (0000..00a0 and 0360..0380) from Step 07."""
    expected_offsets = [f'{off:04x}' for off in (*range(0, 0xb0, 0x10), 0x360, 0x370, 0x380)]
    block = []
    seen_read = False
    for line in s07_lines:
        if re.search(r'\|\d{4}\|Reading customer VPD \(ID = 18\)', line):
            if block:
                break
            seen_read = True
            continue
        if not seen_read:
            continue
        if re.search(r'\|\d{4}\|(?:Checking chassis customer VPD|Reading customer VPD \(ID = 19\))', line):
            break
        m = re.search(r'\|\d{4}\|(.*)$', line)
        if not m:
            continue
        clean = m.group(0).rstrip()
        payload = m.group(1)
        if payload.startswith(('VPD 18 (1) - Midplane Customer A', 'Header: VPD 18 (1) - Midplane Customer A')):
            block.append(clean)
            continue
        hm = re.match(r'^([0-9a-fA-F]{4}):', payload)
        if hm and hm.group(1).lower() in expected_offsets:
            block.append(clean)

    has_hdr = any('VPD 18 (1) - Midplane Customer A' in r for r in block)
    has_hdr2 = any('Header: VPD 18 (1) - Midplane Customer A' in r for r in block)
    offsets = [m.group(1).lower() for row in block if (m := re.match(r'^\|\d{4}\|([0-9a-fA-F]{4}):', row))]
    if not (has_hdr and has_hdr2) or offsets != expected_offsets:
        raise ValueError("F8JVR Step 07: missing or invalid VPD 18 (1) Midplane Customer A offsets")
    return block


def extract_f8jvr_canister_vpd48(s06_lines):
    """Extract sorted exp:0..7 Canister VPD 48 left column (0000: through 0060:) from Step 06."""
    exp_vpd = {}
    for i, line in enumerate(s06_lines):
        if 'VPD 48 (1) - Canister' in line and '|' in line and line.startswith('exp:'):
            exp_id = int(line.split(':', 2)[1])
            hdr = line.split(' | ', 1)[0].rstrip()
            hex_rows = []
            for j in range(i + 1, i + 8):
                offset = (j - i - 1) * 0x10
                if j >= len(s06_lines) or not re.match(rf'^{offset:04x}:(?: [0-9a-fA-F]{{2}}){{16}}  ', s06_lines[j]):
                    raise ValueError(f"F8JVR Step 06: Canister VPD 48 exp:{exp_id} missing or invalid offset {offset:04x}")
                hex_rows.append(s06_lines[j][:72].rstrip())
            block = [hdr] + hex_rows
            if exp_id in exp_vpd and exp_vpd[exp_id] != block:
                raise ValueError(f"F8JVR Step 06: conflicting Canister VPD 48 block for exp:{exp_id}")
            exp_vpd[exp_id] = block
    if set(exp_vpd) != set(range(8)):
        raise ValueError("F8JVR Step 06: missing Canister VPD 48 blocks for exp:0..7")
    return [exp_vpd[k] for k in range(8)]


def extract_f8jvr_midplane_blocks(s07_lines, target_sn=""):
    """Extract F8JVR set_midplanevpd verification blocks (types 2, 3, 5, 7, 8) from Step 07."""
    blocks = []
    sn_target_up = (target_sn or "").strip().upper()
    for vpd_type in (2, 3, 5, 7, 8):
        match_pat = re.compile(rf'\|\d{{4}}\|(TWI bus 2 vpd_type {vpd_type}:\s*\[([^\]]*)\].*->\s*match)\s*$')
        bus1_pat = re.compile(rf'\|\d{{4}}\|(TWI bus 1 vpd_type {vpd_type}:\s*\[([^\]]*)\].*->\s*match)\s*$')
        match_idx = None
        val_bus2 = None
        for i, line in enumerate(s07_lines):
            m2 = match_pat.search(line)
            if m2 and i + 1 < len(s07_lines):
                m1 = bus1_pat.search(s07_lines[i + 1])
                if m1:
                    match_idx = i
                    val_bus2 = m2.group(2)
                    val_bus1 = m1.group(2)
                    break
        if match_idx is None:
            raise ValueError(f"F8JVR Step 07: missing validation for set_midplanevpd {vpd_type}")
        if val_bus2 != val_bus1:
            raise ValueError(f"F8JVR Step 07: TWI bus mismatch for set_midplanevpd {vpd_type}")
        if vpd_type == 3 and sn_target_up and val_bus2.strip().upper() != sn_target_up:
            raise ValueError(
                f"F8JVR Step 07: chassis_serialnumber '{val_bus2.strip()}' does not match target SN '{sn_target_up}'"
            )

        comp_idx = None
        out_idx = None
        for j in range(match_idx - 1, max(-1, match_idx - 25), -1):
            if re.search(rf'\|\d{{4}}\|TWI bus [12] vpd_type \d+:.*->\s*match\s*$', s07_lines[j]):
                break
            if out_idx is None and f'Output of cmd "set_midplanevpd {vpd_type}" is' in s07_lines[j]:
                out_idx = j
            if re.search(r'\|\d{4}\|Component name:', s07_lines[j]):
                comp_idx = j
                break
        if comp_idx is None or out_idx is None or out_idx + 2 >= match_idx:
            raise ValueError(f"F8JVR Step 07: incomplete set_midplanevpd {vpd_type} command block")

        blk = []
        wwn_prefix = []
        if vpd_type == 2:
            exp_wwn = val_bus2.strip().lower()
            if not re.fullmatch(r'[0-9a-f]{16}', exp_wwn):
                raise ValueError("F8JVR Step 07: invalid WWN in set_midplanevpd 2")
            for k in range(match_idx - 1, -1, -1):
                if re.search(r'\|\d{4}\|TWI bus [12] vpd_type 2:.*->', s07_lines[k]):
                    break
                mv = re.search(r'\|\d{4}\|WWN:\s*([0-9a-fA-F]{16})\s*$', s07_lines[k])
                if mv:
                    mg = re.search(r'\|\d{4}\|(get_wwn:\s*WWN\s*=\s*([0-9a-fA-F]{16}))\s*$', s07_lines[k - 1]) if k else None
                    if not (mg and mv.group(1).lower() == mg.group(2).lower() == exp_wwn):
                        raise ValueError("F8JVR Step 07: WWN read pair is incomplete or does not match set_midplanevpd 2")
                    wwn_prefix = [
                        re.search(r'\|\d{4}\|(.*)$', s07_lines[k - 1]).group(0).rstrip(),
                        re.search(r'\|\d{4}\|(.*)$', s07_lines[k]).group(0).rstrip(),
                    ]
                    break
            if not wwn_prefix:
                raise ValueError("F8JVR Step 07: missing get_wwn/WWN pair for set_midplanevpd 2")

        for k in range(comp_idx, out_idx):
            ml = re.search(r'\|(\d{4})\|(.*)$', s07_lines[k])
            if not ml:
                continue
            payload = ml.group(2)
            if payload.startswith((
                'Component name:',
                'Checking vpd type:',
                'Changed want:',
                f'Sending GEM cmd set_midplanevpd {vpd_type}',
                'Command executed in wbcli is:',
                'Command execution interval',
            )):
                blk.append(ml.group(0).rstrip())

        out_hdr = re.search(r'\|\d{4}\|(.*)$', s07_lines[out_idx]).group(0).rstrip()
        twi2_line = s07_lines[out_idx + 1].strip()
        twi1_line = s07_lines[out_idx + 2].strip()
        if not (twi2_line.startswith(f'TWI bus 2 vpd_type {vpd_type}:') and twi1_line.startswith(f'TWI bus 1 vpd_type {vpd_type}:')):
            raise ValueError(f"F8JVR Step 07: missing TWI command output for set_midplanevpd {vpd_type}")
        blk.extend([out_hdr, twi2_line, twi1_line])
        if wwn_prefix:
            blk = wwn_prefix + blk
        blk.append(re.search(r'\|\d{4}\|(.*)$', s07_lines[match_idx]).group(0).rstrip())
        blk.append(re.search(r'\|\d{4}\|(.*)$', s07_lines[match_idx + 1]).group(0).rstrip())
        blocks.append(blk)

    return blocks


def extract_f8jvr_customer_validation(s07_lines, target_sn=""):
    """Extract all 15 Customer VPD (ID = 18) validation blocks for F8JVR in log order."""
    header = []
    fields = {}
    field_order = []
    current = None
    in_section = False

    for line in s07_lines:
        m = re.search(r'\|(\d{4})\|(.*)$', line)
        if not m:
            continue
        _, payload = m.groups()
        row = m.group(0).rstrip()
        if not in_section:
            if payload.startswith('Checking chassis customer VPD (ID = 18)'):
                in_section = True
                header.append(row)
            continue
        if payload.startswith(('Checking chassis customer VPD', 'Reading chassis customer VPD', 'Reading customer VPD')):
            break
        if len(header) < 3 and (payload.startswith('Name') or payload.startswith('---')):
            header.append(row)
            continue
        if payload.startswith('Converted '):
            continue
        if payload.startswith('name:'):
            nm = re.match(r'name:\s*([^,]+),', payload)
            current = nm.group(1).strip() if nm and nm.group(1).strip() in _F8JVR_CUSTOMER_FIELDS else None
            if current:
                if current in fields:
                    raise ValueError(f"F8JVR Step 07: duplicate Customer VPD 18 field {current}")
                fields[current] = [row]
                field_order.append(current)
            continue
        if current:
            fields[current].append(row)
            if payload.startswith('---'):
                if current == 'fru_description':
                    break
                current = None

    if len(header) != 3 or not header[0].endswith('Checking chassis customer VPD (ID = 18) ...'):
        raise ValueError("F8JVR Step 07: missing Customer VPD 18 validation header")

    if tuple(field_order) != _F8JVR_CUSTOMER_FIELDS:
        raise ValueError("F8JVR Step 07: missing or out-of-order Customer VPD 18 validation fields")

    for name in _F8JVR_CUSTOMER_FIELDS:
        blk = fields[name]
        if len(blk) < 3 or 'result: match' not in blk[-2] or not re.search(r'\|\d{4}\|-+$', blk[-1]):
            raise ValueError(f"F8JVR Step 07: missing or incomplete Customer VPD 18 field {name}")

    for pn_field in ('part_number', 'customer_pn'):
        if not any(f'expected:  [F8JVR]' in row and 'got:' not in row for row in fields[pn_field]) and not any(
            f'want: F8JVR,' in row for row in fields[pn_field]
        ):
            raise ValueError(f"F8JVR Step 07: Customer VPD 18 {pn_field} does not match F8JVR")

    sn_up = (target_sn or "").strip().upper()
    if sn_up:
        got_sn = None
        for row in fields['serial_number']:
            mg = re.search(r'got:\s*\[([^\]]+)\]', row)
            if mg:
                got_sn = mg.group(1).strip().upper()
                break
        if got_sn != sn_up:
            raise ValueError(f"F8JVR Step 07: Customer VPD 18 serial_number '{got_sn or ''}' does not match target SN '{sn_up}'")

    out = list(header)
    for name in _F8JVR_CUSTOMER_FIELDS:
        out.extend(fields[name])
    return out


def _format_vpd_hex_row(row):
    """Keep existing 72-col hex+ASCII rows or append deterministic 16-char ASCII from hex bytes."""
    m = re.match(r'^([0-9a-fA-F]{4}):((?:\s+[0-9a-fA-F]{2}){16})(.*)$', row.rstrip())
    if not m:
        return None
    offset_hex, hex_part, tail = m.group(1).lower(), m.group(2), m.group(3)
    if re.match(r'^\s{2}.{16}$', tail.rstrip()):
        return row[:72].rstrip()
    raw_bytes = bytes.fromhex(hex_part)
    ascii_col = ''.join(chr(b) if 0x20 <= b <= 0x7e else '.' for b in raw_bytes)
    normalized_hex = ' '.join(f'{b:02x}' for b in raw_bytes)
    return f"{offset_hex}: {normalized_hex}  {ascii_col}"


def _parse_fan_vpd_blocks_from_lines(lines):
    """Parse VPD 122..126 Fan Controller blocks (offsets 0000..0050) from line list."""
    blocks = {}
    for i, line in enumerate(lines):
        if line.lstrip().startswith('exp:'):
            continue
        header = line.split(' | ', 1)[0].rstrip()
        match = re.match(r'^VPD (12[2-6]) \(0\) - Fan Controller VPD (\d+) - ', header)
        if not match:
            continue
        vpd_id = int(match.group(1))
        if int(match.group(2)) != vpd_id - 121:
            continue
        if i + 1 < len(lines) and 'Could not read VPD from slave' in lines[i + 1]:
            continue
        block = [header]
        valid = True
        for row_no, offset in enumerate(range(0, 0x60, 0x10), 1):
            raw_row = lines[i + row_no] if i + row_no < len(lines) else ''
            formatted = _format_vpd_hex_row(raw_row)
            if formatted is None or not formatted.startswith(f'{offset:04x}:'):
                valid = False
                break
            block.append(formatted)
        if not valid:
            continue
        if vpd_id in blocks and blocks[vpd_id] != block:
            raise ValueError(f"F8JVR: conflicting Fan Controller blocks for VPD {vpd_id}")
        blocks[vpd_id] = block
    return blocks


def extract_f8jvr_fan_vpd(s06_lines, unit_root):
    """Extract Fan Controller VPD 122..126 blocks from Step 06 or enc_logs/*gem_info.log."""
    blocks = _parse_fan_vpd_blocks_from_lines(s06_lines)
    if set(blocks) == set(range(122, 127)):
        return [blocks[vpd_id] for vpd_id in range(122, 127)]

    enc_dir = os.path.join(unit_root, "enc_logs")
    long_enc = to_long_path(enc_dir)
    if os.path.isdir(long_enc):
        for fname in sorted(os.listdir(long_enc)):
            if not fname.endswith('gem_info.log'):
                continue
            fpath = os.path.join(enc_dir, fname)
            with open(to_long_path(fpath), 'r', encoding='utf-8', errors='ignore') as f:
                enc_lines = [line.rstrip('\r\n') for line in f]
            file_blocks = _parse_fan_vpd_blocks_from_lines(enc_lines)
            for vpd_id, block in file_blocks.items():
                if vpd_id in blocks and blocks[vpd_id] != block:
                    raise ValueError(f"F8JVR enc_logs: conflicting Fan Controller blocks for VPD {vpd_id}")
                blocks[vpd_id] = block

    for vpd_id in range(122, 127):
        if vpd_id not in blocks:
            raise ValueError(f"F8JVR: missing Fan Controller VPD {vpd_id} in Step 06 and enc_logs")
    return [blocks[vpd_id] for vpd_id in range(122, 127)]


def build_f8jvr_reports(s06_lines, s07_lines, unit_root, target_sn):
    """Build (fw_lines, vpd_lines) for Dell 5U F8JVR."""
    fw_all_lines = extract_f8jvr_fw_snapshot(s07_lines) + [""] + extract_f8jvr_expander_wwns(s07_lines)
    all_vpd_sections = (
        [extract_f8jvr_vpd16(s07_lines), extract_f8jvr_vpd18(s07_lines)]
        + extract_f8jvr_canister_vpd48(s06_lines)
        + extract_f8jvr_midplane_blocks(s07_lines, target_sn=target_sn)
        + [extract_f8jvr_customer_validation(s07_lines, target_sn=target_sn)]
        + extract_f8jvr_fan_vpd(s06_lines, unit_root)
    )
    vpd_full_text = '\n\n'.join('\n'.join(sec) for sec in all_vpd_sections)
    vpd_lines_out = [l + '\n' for l in vpd_full_text.splitlines()]
    return [l + "\n" for l in fw_all_lines], vpd_lines_out
