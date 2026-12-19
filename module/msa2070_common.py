"""Shared constants, XML parsers, step locators, and ordering helpers for HPE MSA 2070 parsers."""

import ast
import copy
import os
import re
import xml.etree.ElementTree as ET

from .log_io import find_step_dir, to_long_path

MSA_MFG_COMMANDS = (
    "show firmware-bundles",
    "show system",
    "show license",
    "show frus detail",
    "show frus secrets",
    "show configuration",
)

MSA_ALL_COMMANDS = MSA_MFG_COMMANDS + ("show certificates",)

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

S1H41_FRU_SECRETS_FIELDS = (
    ("FRU ID OUI", "fru-oui"),
    ("FRU Revision Level", "fru-revlevel"),
    ("Supplier Part Number", "fru-supplierpn"),
    ("Supplier Serial Number", "fru-suppliersn"),
    ("Top Level Assembly Part Number", "fru-tlapn"),
    ("Top Level Assembly Serial Number", "fru-tlasn"),
    ("OEM Part Number", "fru-oempn"),
    ("OEM Serial Number", "fru-oemsn"),
    ("SCSI Vendor ID", "fru-vendorid"),
    ("SCSI Product ID", "fru-productid"),
)

S3T80_FRU_SECRETS_FIELDS = (
    ("FRU ID OUI", "fru-oui"),
    ("FRU ID Revision Level", "fru-revlevel"),
    ("Supplier Part Number", "fru-supplierpn"),
    ("Supplier Serial Number", "fru-suppliersn"),
    ("Top Level Assembly Part Number", "fru-tlapn"),
    ("Top Level Assembly Serial Number", "fru-tlasn"),
    ("OEM Part Number", "fru-oempn"),
    ("OEM Serial Number", "fru-oemsn"),
    ("SCSI Vendor ID", "fru-vendorid"),
    ("SCSI Product ID", "fru-productid"),
)

S1H41_LICENSE_FIELDS = (
    ("License Key", "license-key"),
    ("Licensing Serial Number", "license-serial-number"),
    ("Maximum Licensable Snapshots", "platform-max-snapshots"),
    ("Base Maximum Snapshots", "base-max-snapshots"),
    ("Licensed Snapshots", "max-snapshots"),
    ("In-Use Snapshots", "in-use-snapshots"),
    ("Snapshots Expire", "max-snapshots-expiry"),
    ("Virtualization", "virtualization"),
    ("Virtualization Expires", "virtualization-expiry"),
    ("Performance Tier", "performance-tier"),
    ("Performance Tier Expires", "performance-tier-expiry"),
    ("Volume Copy", "volume-copy"),
    ("Volume Copy Expires", "volume-copy-expiry"),
    ("Replication", "remote-snapshot-replication"),
    ("Replication Expires", "remote-snapshot-replication-expiry"),
    ("VSS", "vss"),
    ("VSS Expires", "vss-expiry"),
)

S1H41_PSU_VERSION_FIELDS = (
    ("Name:", "name"),
    ("Firmware Version:", "fw-revision"),
    ("PSU DSP version:", "dsp-version"),
    ("VPD Format Version:", "vpd-format-version"),
    ("VPD CRC:", "vpd-crc"),
    ("FRU Descriptor:", "fru-descriptor"),
    ("Part Number:", "part-number"),
    ("Power Supply Serial Number:", "psu-serial-number"),
)

_EXPECTED_FRU_LOCATIONS = {
    "A": "UPPER IOM SLOT",
    "B": "LOWER IOM SLOT",
}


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


def _parse_last_xml_command(text, cmd, list_key):
    """Parse the last valid XML <RESPONSE> for `cmd` with a non-empty `list_key` and status."""
    xml_pattern = r'<RESPONSE\b[^>]*\bREQUEST="' + re.escape(cmd) + r'"[^>]*>.*?</RESPONSE>'
    xml_matches = re.findall(xml_pattern, text, re.DOTALL)
    for raw_xml in reversed(xml_matches):
        try:
            parsed = _parse_xml_response(raw_xml)
        except ET.ParseError:
            continue
        items = parsed.get(list_key)
        if isinstance(items, list) and items and _has_valid_status(parsed):
            return parsed
    return None


def _parse_last_xml_command_safe(text, cmd, list_key=None):
    """Parse the last valid single-line-tag XML <RESPONSE> for `cmd` without swallowing split lines."""
    tag_pattern = r'<RESPONSE\b[^>\r\n]*\bREQUEST="' + re.escape(cmd) + r'"[^>\r\n]*>'
    matches = list(re.finditer(tag_pattern, text))
    for match in reversed(matches):
        end_idx = text.find("</RESPONSE>", match.end())
        if end_idx == -1:
            continue
        raw_xml = text[match.start():end_idx + len("</RESPONSE>")]
        try:
            parsed = _parse_xml_response(raw_xml)
        except ET.ParseError:
            continue
        if not _has_valid_status(parsed):
            continue
        if list_key is not None:
            items = parsed.get(list_key)
            if not isinstance(items, list) or not items:
                continue
        return parsed
    return None


def _get_sku_serial(sku_obj):
    """Read SKU serial number handling both sku_serialnumber and sku-serialnumber keys."""
    if not isinstance(sku_obj, dict):
        return ""
    val = sku_obj.get("sku_serialnumber")
    if not val:
        val = sku_obj.get("sku-serialnumber")
    return str(val or "").strip().upper()


def _require_controllers_a_and_b(controllers, pn_label="S1H41-62001"):
    """Return [Controller A, Controller B] from `controllers` or raise ValueError."""
    by_id = {}
    for ctrl in controllers or []:
        if isinstance(ctrl, dict):
            cid = str(ctrl.get("controller-id", "")).strip().upper()
            if cid in ("A", "B"):
                by_id[cid] = copy.deepcopy(ctrl)
    missing = [cid for cid in ("A", "B") if cid not in by_id]
    if missing:
        raise ValueError(f"{pn_label}: missing controller(s) {missing} in 'show configuration'")
    return [by_id["A"], by_id["B"]]


def _order_by_controller(items, key="controller"):
    """Deep-copy list items ordered Controller A then B (plus any remaining items)."""
    order_map = {"A": 0, "B": 1}
    copied = [copy.deepcopy(item) for item in (items or []) if isinstance(item, dict)]
    copied.sort(key=lambda item: order_map.get(str(item.get(key, "")).strip().upper(), 2))
    return copied


def find_msa_mfg_default_log(test_results_dir, pn_label):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    try:
        step_dir = find_step_dir(test_results_dir, "test_mfg_restore_default_setting")
    except FileNotFoundError:
        step_dir = find_step_dir(test_results_dir, "rbod_test_mfg_default")
    log_path = os.path.join(step_dir, "debug.log")
    if not os.path.isfile(to_long_path(log_path)):
        raise FileNotFoundError(f"{pn_label}: missing debug.log in {step_dir}")
    return log_path


def find_msa_certificates_log(test_results_dir, pn_label):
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
    raise ValueError(f"{pn_label}: missing 'show certificates' XML response in restore_default steps")


def extract_msa_mfg_command(text, cmd, pn_label):
    """Parse one mfg command block from Step 62 text (dict line first, XML response fallback)."""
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

    raise ValueError(f"{pn_label}: missing or incomplete '{cmd}' block with status")


def parse_msa_certificates(log_path, pn_label):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = _parse_last_xml_command_safe(text, "show certificates", "certificates")
    if parsed is not None:
        return parsed
    raise ValueError(f"{pn_label}: missing valid 'show certificates' XML response with status")
