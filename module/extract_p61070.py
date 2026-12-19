"""HPE MSA 2070 FC Controller (PN P61070-001) FW & Raw CLI log extraction."""

import ast
import copy
import os
import re
import xml.etree.ElementTree as ET

from .log_io import find_step_dir, get_log_package_pn, to_long_path

P61070_PART_NUMBER = "P61070-001"
P61070_CLI_REPORT_NAME = "FW.txt"
P61070_RAW_REPORT_NAME = "FW_RAW.md"

P61070_MFG_COMMANDS = (
    "show firmware-bundles",
    "show system",
    "show license",
    "show frus detail",
    "show frus secrets",
    "show configuration",
)

P61070_ALL_COMMANDS = P61070_MFG_COMMANDS + ("show certificates",)

P61070_VERSION_FIELDS = (
    ("Storage Controller CPU Type:", "sc-cpu-type"),
    ("Bundle Version:", "bundle-version"),
    ("Base Bundle Version:", "bundle-base-version"),
    ("Build Date:", "build-date"),
    ("Storage Controller Code Version:", "sc-fw"),
    ("Storage Controller Code Baselevel:", "sc-baselevel"),
    ("ASIC Controller Version:", "sc-fu-version"),
    ("Storage Controller Loader Code Version:", "sc-loader"),
    ("CAPI Version:", "capi-version"),
    ("Management Controller Code Version:", "mc-fw"),
    ("Management Controller Loader Code Version:", "mc-loader"),
    ("Expander Controller Code Version:", "ec-fw"),
    ("CPLD Code Version:", "pld-rev"),
    ("Hardware Version:", "hw-rev"),
    ("Host Interface Module Version:", "him-rev"),
    ("Host Interface Module Model:", "him-model"),
    ("Backplane Type:", "backplane-type"),
    ("Host Interface Hardware (Chip) Version:", "host-channel_revision"),
    ("Disk Interface Hardware (Chip) Version:", "disk-channel_revision"),
    ("SC Boot Memory Reference Code Version:", "mrc-version"),
    ("CTK Version:", "ctk-version"),
    ("MC OS Version:", "mcos-version"),
    ("GEM Version:", "gem-version"),
    ("Help Version:", "pubs-version"),
    ("Translation Version:", "translation-version"),
)

_EXPECTED_FRU_LOCATIONS = {
    "A": "UPPER IOM SLOT",
    "B": "LOWER IOM SLOT",
}


def check_is_p61070(folder_name="", part_number=""):
    """Return True when the package or metadata PN is exactly P61070-001."""
    pn = (part_number or "").strip().upper()
    if not pn or pn == "-":
        pn = get_log_package_pn(folder_name or "")
    return pn == P61070_PART_NUMBER


def _xml_object_to_dict(obj_el):
    """Convert an MSA XML <OBJECT> element recursively into CTP's dict format."""
    item = {"object-name": obj_el.attrib.get("name", "")}
    for prop in obj_el.findall("PROPERTY"):
        name = prop.attrib.get("name", "")
        if name:
            item[name] = prop.text or ""
    for child in obj_el.findall("OBJECT"):
        basetype = child.attrib.get("basetype") or child.attrib.get("name", "")
        if basetype:
            item.setdefault(basetype, []).append(_xml_object_to_dict(child))
    return item


def _parse_xml_response(xml_text):
    """Parse an MSA <RESPONSE> XML payload into top-level grouped object lists."""
    root = ET.fromstring(xml_text)
    result = {}
    for child in root.findall("OBJECT"):
        basetype = child.attrib.get("basetype") or child.attrib.get("name", "")
        if basetype:
            result.setdefault(basetype, []).append(_xml_object_to_dict(child))
    return result


def _has_valid_status(cmd_data):
    """Check whether parsed command output is a dict with a non-empty status response."""
    if not isinstance(cmd_data, dict):
        return False
    statuses = cmd_data.get("status")
    if not isinstance(statuses, list) or not statuses:
        return False
    return any(isinstance(st, dict) and str(st.get("response", "")).strip() for st in statuses)


def _find_matching_step_dirs_desc(test_results_dir, pattern):
    """Return matching step directories inside test_results_dir ordered highest step first."""
    long_tr = to_long_path(test_results_dir)
    if not os.path.isdir(long_tr):
        return []
    candidates = []
    for item in os.listdir(long_tr):
        full_path = os.path.join(test_results_dir, item)
        if os.path.isdir(to_long_path(full_path)) and pattern in item:
            m = re.match(r"^(\d+)-", item)
            step_num = int(m.group(1)) if m else 0
            candidates.append((step_num, full_path))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return [path for _, path in candidates]


def find_p61070_mfg_default_log(test_results_dir):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    try:
        step_dir = find_step_dir(test_results_dir, "test_mfg_restore_default_setting")
    except FileNotFoundError:
        step_dir = find_step_dir(test_results_dir, "rbod_test_mfg_default")
    log_path = os.path.join(step_dir, "debug.log")
    if not os.path.isfile(to_long_path(log_path)):
        raise FileNotFoundError(f"P61070-001: missing debug.log in {step_dir}")
    return log_path


def find_p61070_certificates_log(test_results_dir):
    """Locate the post-remove-certs restore_default debug.log containing show certificates XML."""
    search_patterns = ("test_restore_defaults_factory_remove_certs", "restore_default")
    checked = set()
    for pattern in search_patterns:
        for step_dir in _find_matching_step_dirs_desc(test_results_dir, pattern):
            norm_dir = os.path.normpath(step_dir)
            if norm_dir in checked:
                continue
            checked.add(norm_dir)
            log_path = os.path.join(step_dir, "debug.log")
            long_log = to_long_path(log_path)
            if not os.path.isfile(long_log):
                continue
            with open(long_log, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            if 'REQUEST="show certificates"' in content:
                return log_path
    raise ValueError("P61070-001: missing 'show certificates' XML response in restore_default steps")


def _extract_command_from_mfg_text(text, cmd):
    """Parse one command block from Step 62 text (dict line first, XML response fallback)."""
    from .extract_s1h41 import _parse_last_xml_command_safe

    dict_pattern = (
        r"(?:rbod_test_mfg_default\.py\|\d+\||L\d+\s+DEBUG\|\s*)"
        + re.escape(cmd)
        + r":[ \t]*\r?\n(\{[^\r\n]+\})"
    )
    dict_matches = re.findall(dict_pattern, text)
    for raw_dict in reversed(dict_matches):
        try:
            parsed = ast.literal_eval(raw_dict)
        except (SyntaxError, ValueError):
            continue
        if _has_valid_status(parsed):
            return parsed

    xml_requests = ("show frus secrets", "show fru secrets") if cmd == "show frus secrets" else (cmd,)
    for req_name in xml_requests:
        parsed = _parse_last_xml_command_safe(text, req_name, list_key=None)
        if parsed is not None:
            return parsed

    raise ValueError(f"P61070-001: missing or incomplete '{cmd}' block with status")


def parse_p61070_mfg_default_commands(log_path):
    """Parse all 6 required MSA commands from the mfg_restore_default_setting debug.log."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = {}
    for cmd in P61070_MFG_COMMANDS:
        parsed[cmd] = _extract_command_from_mfg_text(text, cmd)
    return parsed


def parse_p61070_certificates(log_path):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    from .extract_s1h41 import _parse_last_xml_command_safe

    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = _parse_last_xml_command_safe(text, "show certificates", "certificates")
    if parsed is not None:
        return parsed
    raise ValueError("P61070-001: missing valid 'show certificates' XML response with status")


def detect_p61070_controller(config_data, frus_data, target_sn):
    """Map target_sn to ('ctrla'|'ctrlb', 'A'|'B') with FRU and redundancy cross-checks."""
    sn_up = (target_sn or "").strip().upper()
    if not sn_up:
        raise ValueError("P61070-001: empty target serial number")

    matched_ctrls = [
        c for c in config_data.get("controllers", [])
        if str(c.get("serial-number", "")).strip().upper() == sn_up
    ]
    if len(matched_ctrls) != 1:
        raise ValueError(
            f"P61070-001: expected exactly 1 controller matching SN '{sn_up}', found {len(matched_ctrls)}"
        )

    ctrl_letter = str(matched_ctrls[0].get("controller-id", "")).strip().upper()
    if ctrl_letter not in ("A", "B"):
        raise ValueError(f"P61070-001: invalid controller-id '{ctrl_letter}' for SN '{sn_up}'")

    matched_frus = [
        f for f in frus_data.get("enclosure-fru", [])
        if str(f.get("name", "")).strip().upper() == "RAID_IOM"
        and str(f.get("serial-number", "")).strip().upper() == sn_up
    ]
    if len(matched_frus) != 1:
        raise ValueError(
            f"P61070-001: expected exactly 1 RAID_IOM FRU for SN '{sn_up}', found {len(matched_frus)}"
        )

    fru_loc = str(matched_frus[0].get("fru-location", "")).strip().upper()
    if fru_loc in _EXPECTED_FRU_LOCATIONS.values() and fru_loc != _EXPECTED_FRU_LOCATIONS[ctrl_letter]:
        raise ValueError(
            f"P61070-001: controller '{ctrl_letter}' contradicts FRU location '{fru_loc}' for SN '{sn_up}'"
        )

    red_key = f"controller-{ctrl_letter.lower()}-serial-number"
    for sys_item in config_data.get("system", []):
        for red in sys_item.get("redundancy", []) if isinstance(sys_item.get("redundancy"), list) else []:
            red_sn = str(red.get(red_key, "")).strip().upper()
            if red_sn and red_sn != sn_up:
                raise ValueError(
                    f"P61070-001: redundancy {red_key} '{red_sn}' contradicts SN '{sn_up}'"
                )

    controller_role = "ctrla" if ctrl_letter == "A" else "ctrlb"
    return controller_role, ctrl_letter


def prepare_p61070_data(raw_commands, target_sn):
    """Validate and canonically order all 7 MSA commands for controller P61070-001."""
    from .extract_s1h41 import _order_by_controller, _require_controllers_a_and_b

    for cmd in P61070_ALL_COMMANDS:
        if cmd not in raw_commands or not _has_valid_status(raw_commands[cmd]):
            raise ValueError(f"P61070-001: missing required command or status for '{cmd}'")

    cfg_raw = raw_commands.get("show configuration", {})
    frus_raw = raw_commands.get("show frus detail", {})
    sys_raw = raw_commands.get("show system", {})

    controller_role, ctrl_letter = detect_p61070_controller(cfg_raw, frus_raw, target_sn)
    sn_up = (target_sn or "").strip().upper()

    cfg_frus = [
        f for f in cfg_raw.get("enclosure-fru", [])
        if isinstance(f, dict)
        and str(f.get("name", "")).strip().upper() == "RAID_IOM"
        and str(f.get("serial-number", "")).strip().upper() == sn_up
    ]
    if len(cfg_frus) != 1:
        raise ValueError(
            f"P61070-001: expected exactly 1 RAID_IOM FRU for SN '{sn_up}' in 'show configuration', found {len(cfg_frus)}"
        )

    expected_loc = _EXPECTED_FRU_LOCATIONS[ctrl_letter]
    cfg_loc = str(cfg_frus[0].get("fru-location", "")).strip().upper()
    if cfg_loc in _EXPECTED_FRU_LOCATIONS.values() and cfg_loc != expected_loc:
        raise ValueError(
            f"P61070-001: controller '{ctrl_letter}' contradicts 'show configuration' FRU location '{cfg_loc}' for SN '{sn_up}'"
        )

    red_key = f"controller-{ctrl_letter.lower()}-serial-number"
    for sys_item in sys_raw.get("system", []):
        if not isinstance(sys_item, dict):
            continue
        reds = sys_item.get("redundancy")
        if not isinstance(reds, list):
            continue
        for red in reds:
            if not isinstance(red, dict):
                continue
            red_sn = str(red.get(red_key, "")).strip().upper()
            if red_sn and red_sn != sn_up:
                raise ValueError(
                    f"P61070-001: 'show system' redundancy {red_key} '{red_sn}' contradicts SN '{sn_up}'"
                )

    fw_cmd = copy.deepcopy(raw_commands["show firmware-bundles"])
    if not fw_cmd.get("firmware-bundles"):
        raise ValueError("P61070-001: empty firmware-bundles in 'show firmware-bundles'")

    sys_cmd = copy.deepcopy(raw_commands["show system"])
    if not sys_cmd.get("system"):
        raise ValueError("P61070-001: empty system list in 'show system'")

    lic_cmd = copy.deepcopy(raw_commands["show license"])
    if not lic_cmd.get("license"):
        raise ValueError("P61070-001: empty license list in 'show license'")

    frus_cmd = copy.deepcopy(raw_commands["show frus detail"])
    if not frus_cmd.get("enclosure-sku") or not frus_cmd.get("enclosure-fru"):
        raise ValueError("P61070-001: missing enclosure-sku or enclosure-fru in 'show frus detail'")

    secrets_cmd = copy.deepcopy(raw_commands["show frus secrets"])
    if not secrets_cmd.get("enclosure-fru-secrets"):
        raise ValueError("P61070-001: empty enclosure-fru-secrets in 'show frus secrets'")

    cfg_cmd = copy.deepcopy(raw_commands["show configuration"])
    if not cfg_cmd.get("system"):
        raise ValueError("P61070-001: empty system list in 'show configuration'")

    try:
        ordered_ctrls = _require_controllers_a_and_b(cfg_cmd.get("controllers", []))
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("S1H41-62001:"):
            msg = f"{P61070_PART_NUMBER}:" + msg[len("S1H41-62001:"):]
        raise ValueError(msg) from exc

    cfg_cmd["controllers"] = ordered_ctrls
    cfg_cmd["dns-parameters"] = _order_by_controller(cfg_cmd.get("dns-parameters", []), "controller")
    cfg_cmd["mgmt-hostnames"] = _order_by_controller(cfg_cmd.get("mgmt-hostnames", []), "controller")

    ver_by_obj = {
        str(v.get("object-name", "")).strip().lower(): copy.deepcopy(v)
        for v in cfg_cmd.get("versions", [])
        if isinstance(v, dict)
    }
    if "controller-a-versions" not in ver_by_obj or "controller-b-versions" not in ver_by_obj:
        raise ValueError("P61070-001: missing controller-a-versions or controller-b-versions in 'show configuration'")
    cfg_cmd["versions"] = [ver_by_obj["controller-a-versions"], ver_by_obj["controller-b-versions"]]

    fru_versions = cfg_cmd.get("fru-versions", [])
    if not fru_versions:
        raise ValueError("P61070-001: missing fru-versions in 'show configuration'")
    has_midplane = False
    exp_ctrls = set()
    has_psus = False
    for fv in fru_versions:
        if not isinstance(fv, dict):
            continue
        if fv.get("midplane-versions"):
            has_midplane = True
        exps = _order_by_controller(fv.get("expander-versions", []), "controller")
        if exps:
            fv["expander-versions"] = exps
            exp_ctrls.update(str(e.get("controller", "")).strip().upper() for e in exps)
        if fv.get("psu-versions"):
            has_psus = True
    if not has_midplane:
        raise ValueError("P61070-001: missing midplane-versions in 'show configuration'")
    if not {"A", "B"}.issubset(exp_ctrls):
        raise ValueError("P61070-001: missing expander-versions for Controller A or B")
    if not has_psus:
        raise ValueError("P61070-001: missing psu-versions in 'show configuration'")

    ports = copy.deepcopy(cfg_cmd.get("port", []))
    if not ports:
        for ctrl in ordered_ctrls:
            ports.extend(copy.deepcopy(ctrl.get("port", [])))
    ports = _order_by_controller(ports, "controller")
    port_ctrls = {str(p.get("controller", "")).strip().upper() for p in ports}
    if not {"A", "B"}.issubset(port_ctrls):
        raise ValueError("P61070-001: missing ports for Controller A or B")
    cfg_cmd["port"] = ports

    if not cfg_cmd.get("enclosures"):
        raise ValueError("P61070-001: missing enclosures in 'show configuration'")
    if not cfg_cmd.get("enclosure-sku") or not cfg_cmd.get("enclosure-fru"):
        raise ValueError("P61070-001: missing enclosure-sku or enclosure-fru in 'show configuration'")

    cert_cmd = copy.deepcopy(raw_commands["show certificates"])
    certs = _order_by_controller(cert_cmd.get("certificates", []), "certificate-controller")
    cert_ctrls = {str(c.get("certificate-controller", "")).strip().upper() for c in certs}
    if not {"A", "B"}.issubset(cert_ctrls):
        raise ValueError("P61070-001: missing certificate for Controller A or B")
    cert_cmd["certificates"] = certs

    prepared = {
        "show firmware-bundles": fw_cmd,
        "show system": sys_cmd,
        "show license": lic_cmd,
        "show frus detail": frus_cmd,
        "show frus secrets": secrets_cmd,
        "show configuration": cfg_cmd,
        "show certificates": cert_cmd,
    }
    return prepared, controller_role, ctrl_letter


def _kv(label, value):
    """Format 'Label: value' or 'Label:' with no trailing space when value is empty."""
    val = "" if value is None else str(value)
    return f"{label}: {val}" if val != "" else f"{label}:"


def _format_status_lines(status_list):
    """Render MSA status object list as real Success/Info lines from the log."""
    lines = []
    for st in status_list:
        rtype = str(st.get("response-type", "Success")).strip() or "Success"
        resp = str(st.get("response", "")).strip()
        if resp:
            lines.append(f"{rtype}: {resp}")
    return lines


def _format_table_row(cells, widths):
    """Format cells left-aligned with fixed widths, stripping trailing spaces on the last column."""
    parts = []
    for idx, (cell, width) in enumerate(zip(cells, widths)):
        text = "" if cell is None else str(cell)
        if idx == len(cells) - 1:
            parts.append(text)
        else:
            parts.append(text.ljust(width))
    return "".join(parts).rstrip()


def _compute_col_widths(rows, min_widths, gap=3):
    """Compute per-column widths safely exceeding every cell's length by at least `gap`."""
    widths = list(min_widths)
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len("" if cell is None else str(cell)) + gap)
    return widths


def _render_system_info_lines(sys_obj, *, include_scsi=False, underline="------------------"):
    """Render MSA System Information block for show system / show configuration."""
    fields = [
        ("System Name", sys_obj.get("system-name", "")),
        ("System Contact", sys_obj.get("system-contact", "")),
        ("System Location", sys_obj.get("system-location", "")),
        ("System Information", sys_obj.get("system-information", "")),
        ("Vendor Name", sys_obj.get("vendor-name", "")),
        ("Product ID", sys_obj.get("product-id", "")),
        ("Product Brand", sys_obj.get("product-brand", "")),
    ]
    if include_scsi:
        fields.extend([
            ("SCSI Vendor ID", sys_obj.get("scsi-vendor-id", "")),
            ("SCSI Product ID", sys_obj.get("scsi-product-id", "")),
        ])
    fields.extend([
        ("Enclosure Count", sys_obj.get("enclosure-count", "")),
        ("Health", sys_obj.get("health", "")),
        ("Health Reason", sys_obj.get("health-reason", "")),
        ("Other MC Status", sys_obj.get("other-MC-status", "")),
        ("PFU Status", sys_obj.get("pfuStatus", "")),
        ("Security System Management", sys_obj.get("security-system-management", "")),
        ("Supported Locales", sys_obj.get("supported-locales", "")),
    ])
    lines = ["System Information", underline]
    lines.extend(_kv(lbl, val) for lbl, val in fields)
    return lines


def _render_fru_lines(fru, underline="------", include_enclosure_id=True):
    """Render one FRU detail block."""
    fields = [
        ("Name", fru.get("name", "")),
        ("Description", fru.get("description", "")),
        ("Part Number", fru.get("part-number", "")),
        ("Serial Number", fru.get("serial-number", "")),
        ("Revision", fru.get("revision", "")),
        ("Dash Level", fru.get("dash-level", "")),
        ("FRU Shortname", fru.get("fru-shortname", "")),
        ("Manufacturing Date", fru.get("mfg-date", "")),
        ("Manufacturing Location", fru.get("mfg-location", "")),
        ("Manufacturing Vendor ID", fru.get("mfg-vendor-id", "")),
        ("FRU Location", fru.get("fru-location", "")),
        ("FRU Status", fru.get("fru-status", "")),
    ]
    if include_enclosure_id:
        fields.append(("Enclosure ID", fru.get("enclosure-id", "")))
    lines = ["FRU", underline]
    lines.extend(_kv(lbl, val) for lbl, val in fields)
    return lines


def _render_controller_lines(ctrl):
    """Render MSA Controller properties block matching OFAIR Section 4 pages 5-6."""
    fields = [
        ("Controller ID", ctrl.get("controller-id", "")),
        ("Serial Number", ctrl.get("serial-number", "")),
        ("Hardware Version", ctrl.get("hardware-version", "")),
        ("CPLD Version", ctrl.get("cpld-version", "")),
        ("MAC Address", ctrl.get("mac-address", "")),
        ("WWNN", ctrl.get("node-wwn", "")),
        ("IP Address", ctrl.get("ip-address", "")),
        ("IP Subnet Mask", ctrl.get("ip-subnet-mask", "")),
        ("IP Gateway", ctrl.get("ip-gateway", "")),
        ("IP6 Link Local", ctrl.get("ip6-link-local-address", "")),
        ("IP6 Link Local GW", ctrl.get("ip6-link-local-gateway", "")),
        ("Autoconfig", ctrl.get("autoconfig", "")),
        ("DHCPv6", ctrl.get("dhcpv6", "")),
        ("SLAAC IP Address", ctrl.get("slaac-ip", "")),
        ("IP6 Auto Gateway", ctrl.get("ip6-auto-gateway", "")),
        ("Disks", ctrl.get("disks", "")),
        ("Virtual Pools", ctrl.get("number-of-storage-pools", "")),
        ("Disk Groups", ctrl.get("virtual-disks", "")),
        ("System Memory (MB)", ctrl.get("system-memory-size", "")),
        ("Host Ports", ctrl.get("host-ports", "")),
        ("Disk Channels", ctrl.get("drive-channels", "")),
        ("Disk Bus Type", ctrl.get("drive-bus-type", "")),
        ("Status", ctrl.get("status", "")),
        ("Failed Over to This Controller", ctrl.get("failed-over", "")),
        ("Fail Over Reason", ctrl.get("fail-over-reason", "")),
        ("Multi-core", ctrl.get("multicore", "")),
        ("Health", ctrl.get("health", "")),
        ("Health Reason", ctrl.get("health-reason", "")),
        ("Health Recommendation", ctrl.get("health-recommendation", "")),
        ("Position", ctrl.get("position", "")),
        ("Phy Isolation", ctrl.get("phy-isolation", "")),
        ("Controller Redundancy Mode", ctrl.get("redundancy-mode", "")),
        ("Controller Redundancy Status", ctrl.get("redundancy-status", "")),
    ]
    lines = ["Controller", "-------------"]
    lines.extend(_kv(lbl, val) for lbl, val in fields)
    return lines


def _version_value(ver_dict, key):
    """Extract display value for a version row, matching CLI Help Version fallback."""
    val = str(ver_dict.get(key, "")).strip()
    if key == "pubs-version" and not val:
        return "No Help Version"
    return val


def _render_versions_table_cli(versions_list):
    """Render 2-column Controller A & Controller B Versions table with non-colliding padding."""
    ver_by_obj = {str(v.get("object-name", "")).lower(): v for v in versions_list}
    has_a = "controller-a-versions" in ver_by_obj
    has_b = "controller-b-versions" in ver_by_obj

    columns = []
    if has_a:
        columns.append(("Controller A Versions", ver_by_obj["controller-a-versions"]))
    if has_b:
        columns.append(("Controller B Versions", ver_by_obj["controller-b-versions"]))

    lbl_w = max(len(lbl) for lbl, _ in P61070_VERSION_FIELDS) + 3
    row_values = []
    for lbl, key in P61070_VERSION_FIELDS:
        row_values.append((lbl, [_version_value(vdict, key) for _, vdict in columns]))

    col_widths = []
    for idx, (header, _) in enumerate(columns):
        max_len = max([len(header)] + [len(vals[idx]) for _, vals in row_values])
        col_widths.append(max_len + 4)

    lines = ["Versions", "--------"]
    header_parts = [" ".ljust(lbl_w)]
    dash_parts = [" ".ljust(lbl_w)]
    for idx, (header, _) in enumerate(columns):
        w = col_widths[idx]
        if idx == len(columns) - 1:
            header_parts.append(header)
            dash_parts.append("-" * len(header))
        else:
            header_parts.append(header.ljust(w))
            dash_parts.append(("-" * len(header)).ljust(w))
    lines.append("".join(header_parts).rstrip())
    lines.append("".join(dash_parts).rstrip())

    for lbl, vals in row_values:
        parts = [lbl.ljust(lbl_w)]
        for idx, val in enumerate(vals):
            parts.append(val if idx == len(vals) - 1 else val.ljust(col_widths[idx]))
        lines.append("".join(parts).rstrip())
    return lines


def _render_expanders_cli(fru_versions):
    """Render multi-row Root Expander table for the filtered controller."""
    exps = []
    for fv in fru_versions:
        exps.extend(fv.get("expander-versions", []))
    if not exps:
        return []

    r1_rows = [("Name", "Location", "Ctlr")]
    r2_rows = [("Firmware Version", "Firmware Version (full)", "VPD Format Version", "VPD CRC")]
    r3_rows = [("CFG Format Version", "CFG CRC", "Boot Loader Version", "CPLD Version", "Part Number")]
    r4_rows = [("Serial Number",)]
    for exp in exps:
        r1_rows.append((exp.get("name", ""), exp.get("location", ""), exp.get("controller", "")))
        r2_rows.append((
            exp.get("fw-revision", ""),
            exp.get("fw-revision-full", ""),
            exp.get("vpd-format-version", ""),
            exp.get("vpd-crc", ""),
        ))
        r3_rows.append((
            exp.get("cfg-format-version", ""),
            exp.get("cfg-crc", ""),
            exp.get("bootloader-version", ""),
            exp.get("cpld-version", ""),
            exp.get("part-number", ""),
        ))
        r4_rows.append((exp.get("serial-number", ""),))

    w1 = _compute_col_widths(r1_rows, [17, 41, 4])
    w2 = _compute_col_widths(r2_rows, [17, 24, 19, 10])
    w3 = _compute_col_widths(r3_rows, [19, 10, 20, 13, 12])
    rule_len = max(sum(w1[:-1]) + len(r1_rows[0][-1]), sum(w2[:-1]) + len(r2_rows[0][-1]), sum(w3[:-1]) + len(r3_rows[0][-1]), 76)

    lines = [
        _format_table_row(r1_rows[0], w1),
        "  " + _format_table_row(r2_rows[0], w2),
        "  " + _format_table_row(r3_rows[0], w3),
        "  " + r4_rows[0][0],
        "  " + ("-" * rule_len),
    ]
    for i in range(1, len(r1_rows)):
        lines.append(_format_table_row(r1_rows[i], w1))
        lines.append("  " + _format_table_row(r2_rows[i], w2))
        lines.append("  " + _format_table_row(r3_rows[i], w3))
        lines.append("  " + r4_rows[i][0])
    return lines


def _render_ports_cli(ports):
    """Render target controller Ports and nested fc-port SFP tables."""
    main_header = ("Ports", "Media", "Target ID", "Status", "Speed(A)", "Health", "Reason", "Action")
    main_rows = [main_header]
    sub_header = ("Topo(C)", "PID", "SFP Status", "Part Number", "Supported Speeds")
    sub_rows = [sub_header]

    for p in ports:
        actual_spd = str(p.get("actual-speed", "")).strip()
        cfg_spd = str(p.get("configured-speed", "")).strip()
        speed_disp = actual_spd if actual_spd and actual_spd.upper() != "N/A" else cfg_spd
        main_rows.append((
            p.get("port", ""),
            p.get("media", ""),
            p.get("target-id", ""),
            p.get("status", ""),
            speed_disp,
            p.get("health", ""),
            p.get("health-reason", ""),
            "",
        ))
        fc = (p.get("fc-port") or [{}])[0]
        sfp_present = str(fc.get("sfp-present", "")).strip().lower() == "present"
        sfp_status = fc.get("sfp-status", "OK") if sfp_present else "Not present"
        sfp_pn = fc.get("sfp-part-number", "") if sfp_present else ""
        sfp_speeds = fc.get("sfp-supported-speeds", "N/A") if sfp_present else "N/A"
        sub_rows.append((
            fc.get("configured-topology", "PTP"),
            fc.get("primary-loop-id", "N/A"),
            sfp_status,
            sfp_pn,
            sfp_speeds,
        ))

    mw = _compute_col_widths(main_rows, [12, 8, 20, 18, 12, 9, 8, 6])
    sw = _compute_col_widths(sub_rows, [8, 6, 17, 21, 16])
    main_rule = max(100, sum(mw[:-1]) + len(main_header[-1]))
    sub_rule = max(97, sum(sw[:-1]) + len(sub_header[-1]))

    lines = [_format_table_row(main_header, mw), "-" * main_rule]
    for i in range(1, len(main_rows)):
        lines.append(_format_table_row(main_rows[i], mw))
        lines.append("   " + _format_table_row(sub_header, sw))
        lines.append("   " + ("-" * sub_rule))
        lines.append("   " + _format_table_row(sub_rows[i], sw))
    lines.append("-" * main_rule)
    return lines


def _render_certificates_cli(cert_cmd):
    """Render multi-row show certificates table matching OFAIR Section 4 page 8."""
    certs = cert_cmd.get("certificates", [])
    h1 = ("Certificate Name", "Certificate Type", "Controller", "WEB")
    h2 = ("Valid From", "Valid Till")
    h5 = ("State", "Certificate Status")
    h6 = ("Default Services", "Encryption Type")

    r1_rows = [h1]
    r2_rows = [h2]
    r5_rows = [h5]
    r6_rows = [h6]
    for c in certs:
        r1_rows.append((
            c.get("certificate-name", ""),
            c.get("certificate-type", ""),
            c.get("certificate-controller", ""),
            c.get("certificate-service-web", ""),
        ))
        r2_rows.append((c.get("certificate-valid-from", ""), c.get("certificate-valid-till", "")))
        r5_rows.append((c.get("certificate-state", ""), c.get("certificate-status", "")))
        r6_rows.append((c.get("certificate-default-services", ""), c.get("certificate-encryption-type", "")))

    w1 = _compute_col_widths(r1_rows, [22, 19, 12, 5])
    w2 = _compute_col_widths(r2_rows, [27, 27])
    w5 = _compute_col_widths(r5_rows, [15, 20])
    w6 = _compute_col_widths(r6_rows, [21, 18])

    lines = [
        "# show certificates",
        "",
        _format_table_row(h1, w1),
        "   " + _format_table_row(h2, w2),
        "   Issued To",
        "   Issued By",
        "   " + _format_table_row(h5, w5),
        "   " + _format_table_row(h6, w6),
        "-" * 71,
    ]
    for idx, c in enumerate(certs):
        i = idx + 1
        lines.append(_format_table_row(r1_rows[i], w1))
        lines.append("   " + _format_table_row(r2_rows[i], w2))
        lines.append("   " + str(c.get("certificate-issued-to", "")))
        lines.append("   " + str(c.get("certificate-issued-by", "")))
        lines.append("   " + _format_table_row(r5_rows[i], w5))
        lines.append("   " + _format_table_row(r6_rows[i], w6))
    lines.append("-" * 71)
    lines.extend(_format_status_lines(cert_cmd.get("status", [])))
    return lines


def render_p61070_cli_report(data, target_sn, ctrl_letter=None):
    """Render FW.txt in MSA CLI format matching Section 4 (pages 4-12) of the P61070-001 FAIR PDF."""
    del ctrl_letter
    from .extract_s3t80 import render_s3t80_cli_report

    return render_s3t80_cli_report(data, target_sn)


def _dump_raw_node(node, indent, out):
    """Recursively render dict/list structures as indented key: value lines."""
    prefix = "  " * indent
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, (dict, list)):
                out.append(f"{prefix}{k}:")
                _dump_raw_node(v, indent + 1, out)
            else:
                val = "" if v is None else str(v)
                out.append(f"{prefix}{k}: {val}" if val != "" else f"{prefix}{k}:")
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            if isinstance(item, (dict, list)):
                out.append(f"{prefix}[{idx}]:")
                _dump_raw_node(item, indent + 1, out)
            else:
                out.append(f"{prefix}[{idx}]: {item}")
    else:
        out.append(f"{prefix}{node}")


def _escape_md_cell(val):
    """Sanitize a table cell for Markdown rendering."""
    return str(val).replace("|", "\\|").replace("\r", "").replace("\n", " ")


def _render_raw_versions_md_table(versions_list):
    """Render all keys from Controller A & Controller B versions as a clean 2-column Markdown table."""
    ver_by_obj = {str(v.get("object-name", "")).lower(): v for v in versions_list}
    ver_a = ver_by_obj.get("controller-a-versions", {})
    ver_b = ver_by_obj.get("controller-b-versions", {})

    seen_keys = []
    for src in (ver_a, ver_b):
        for k in src:
            if k != "object-name" and k not in seen_keys:
                seen_keys.append(k)

    lines = [
        "### Versions (Controller A vs Controller B)",
        "",
        "| Field Key | Controller A | Controller B |",
        "| --- | --- | --- |",
    ]
    for k in seen_keys:
        va = _escape_md_cell(ver_a.get(k, ""))
        vb = _escape_md_cell(ver_b.get(k, ""))
        lines.append(f"| `{k}` | {va} | {vb} |")
    lines.append("")
    return lines


def render_p61070_raw_report(data, target_sn, ctrl_letter):
    """Render FW_RAW.md with clean Markdown sections, Versions/PSU tables, and full key:value dumps."""
    from .extract_s1h41 import _render_raw_psu_versions_md_table

    ctrl_up = ctrl_letter.strip().upper()
    role = "ctrla" if ctrl_up == "A" else "ctrlb"
    lines = [
        f"# Raw MSA CLI Data — {P61070_PART_NUMBER}",
        "",
        f"- **Part Number**: `{P61070_PART_NUMBER}`",
        f"- **Target SN**: `{target_sn}`",
        "- **Unit Type**: Controller (`IO P61070` / HPE MSA 2070 16G FC Controller)",
        f"- **Controller**: Controller {ctrl_up} (`{role}`)",
        "- **Commands**: 7 (`show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets`, `show configuration`, `show certificates`)",
        "",
    ]

    for cmd in P61070_ALL_COMMANDS:
        lines.append(f"## `# {cmd}`")
        lines.append("")
        cmd_data = data[cmd]
        if cmd == "show configuration":
            if cmd_data.get("versions"):
                lines.extend(_render_raw_versions_md_table(cmd_data["versions"]))
            if cmd_data.get("fru-versions"):
                lines.extend(_render_raw_psu_versions_md_table(cmd_data["fru-versions"]))
            lines.append("### Raw Data")
            lines.append("")
        lines.append("```yaml")
        _dump_raw_node(cmd_data, 0, lines)
        lines.append("```")
        lines.append("")

    while lines and lines[-1] == "":
        lines.pop()

    return [line.rstrip() + "\n" for line in lines]


def extract_p61070_logs(test_results_dir, target_sn):
    """Extract FW.txt (CLI formatted) and FW_RAW.md (raw key:value) for a P61070-001 controller SN."""
    mfg_log_path = find_p61070_mfg_default_log(test_results_dir)
    cert_log_path = find_p61070_certificates_log(test_results_dir)

    raw_commands = parse_p61070_mfg_default_commands(mfg_log_path)
    raw_commands["show certificates"] = parse_p61070_certificates(cert_log_path)

    prepared, controller_role, ctrl_letter = prepare_p61070_data(raw_commands, target_sn)
    cli_lines = render_p61070_cli_report(prepared, target_sn, ctrl_letter)
    raw_lines = render_p61070_raw_report(prepared, target_sn, ctrl_letter)
    return cli_lines, raw_lines, controller_role
