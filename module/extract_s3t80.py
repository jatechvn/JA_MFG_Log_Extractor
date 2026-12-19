"""HPE MSA 2070 32Gb FC SFF Storage Chassis (PN S3T80-62001) FW & Raw CLI log extraction."""

import ast
import copy
import re
import xml.etree.ElementTree as ET

from .extract_s1h41 import validate_s1h41_target_sn
from .log_io import get_log_package_pn, to_long_path
from .msa2070_cli_render import (
    _render_ports_s3t80,
    render_msa_7cmd_cli_report,
)
from .msa2070_common import (
    MSA_ALL_COMMANDS,
    MSA_MFG_COMMANDS,
    S3T80_FRU_SECRETS_FIELDS,
    _has_valid_status,
    _order_by_controller,
    _parse_last_xml_command,
    _parse_xml_response,
    _require_controllers_a_and_b,
    find_msa_certificates_log,
    find_msa_mfg_default_log,
)
from .msa2070_raw_render import render_msa_raw_markdown

S3T80_PART_NUMBER = "S3T80-62001"
S3T80_CLI_REPORT_NAME = "FW.txt"
S3T80_RAW_REPORT_NAME = "FW_RAW.md"

S3T80_MFG_COMMANDS = MSA_MFG_COMMANDS
S3T80_ALL_COMMANDS = MSA_ALL_COMMANDS


def check_is_s3t80(folder_name="", part_number=""):
    """Return True when the package or metadata PN is exactly S3T80-62001."""
    pn = (part_number or "").strip().upper()
    if not pn or pn == "-":
        pn = get_log_package_pn(folder_name or "")
    return pn == S3T80_PART_NUMBER


def find_s3t80_mfg_default_log(test_results_dir):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    return find_msa_mfg_default_log(test_results_dir, S3T80_PART_NUMBER)


def find_s3t80_certificates_log(test_results_dir):
    """Locate the post-remove-certs restore_default debug.log containing show certificates XML."""
    return find_msa_certificates_log(test_results_dir, S3T80_PART_NUMBER)


def _extract_s3t80_mfg_command(text, cmd):
    """Parse one mfg command from Step 62 text (dict line first, XML response fallback)."""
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
        xml_pattern = r'<RESPONSE\b[^>]*\bREQUEST="' + re.escape(req_name) + r'"[^>]*>.*?</RESPONSE>'
        xml_matches = re.findall(xml_pattern, text, re.DOTALL)
        for raw_xml in reversed(xml_matches):
            try:
                parsed = _parse_xml_response(raw_xml)
            except ET.ParseError:
                continue
            if _has_valid_status(parsed):
                return parsed

    raise ValueError(f"S3T80-62001: missing or incomplete '{cmd}' block with status")


def parse_s3t80_mfg_default_commands(log_path):
    """Parse all 6 required MSA commands from the mfg_restore_default_setting debug.log."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return {cmd: _extract_s3t80_mfg_command(text, cmd) for cmd in S3T80_MFG_COMMANDS}


def parse_s3t80_certificates(log_path):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = _parse_last_xml_command(text, "show certificates", "certificates")
    if parsed is not None:
        return parsed
    raise ValueError("S3T80-62001: missing valid 'show certificates' XML response with status")


def validate_s3t80_target_sn(raw_commands, target_sn):
    """Verify target_sn matches chassis midplane, SKU, FRU, and fru-secrets serials."""
    try:
        validate_s1h41_target_sn(raw_commands, target_sn)
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("S1H41-62001:"):
            msg = S3T80_PART_NUMBER + ":" + msg[len("S1H41-62001:"):]
        raise ValueError(msg) from exc

    sn_up = (target_sn or "").strip().upper()
    secrets_list = raw_commands.get("show frus secrets", {}).get("enclosure-fru-secrets", [])
    if not secrets_list:
        raise ValueError("S3T80-62001: missing enclosure-fru-secrets in 'show frus secrets'")
    for sec in secrets_list:
        if not isinstance(sec, dict):
            raise ValueError("S3T80-62001: invalid enclosure-fru-secrets entry")
        tlasn = str(sec.get("fru-tlasn", "")).strip().upper()
        oemsn = str(sec.get("fru-oemsn", "")).strip().upper()
        if tlasn != sn_up:
            raise ValueError(
                f"S3T80-62001: 'show frus secrets' fru-tlasn '{tlasn}' contradicts target SN '{sn_up}'"
            )
        if oemsn != sn_up:
            raise ValueError(
                f"S3T80-62001: 'show frus secrets' fru-oemsn '{oemsn}' contradicts target SN '{sn_up}'"
            )


def prepare_s3t80_data(raw_commands, target_sn):
    """Validate and canonically order all 7 MSA commands for chassis S3T80-62001."""
    for cmd in S3T80_ALL_COMMANDS:
        if cmd not in raw_commands or not _has_valid_status(raw_commands[cmd]):
            raise ValueError(f"S3T80-62001: missing required command or status for '{cmd}'")

    validate_s3t80_target_sn(raw_commands, target_sn)

    fw_cmd = copy.deepcopy(raw_commands["show firmware-bundles"])
    if not fw_cmd.get("firmware-bundles"):
        raise ValueError("S3T80-62001: empty firmware-bundles in 'show firmware-bundles'")

    sys_cmd = copy.deepcopy(raw_commands["show system"])
    if not sys_cmd.get("system"):
        raise ValueError("S3T80-62001: empty system list in 'show system'")

    lic_cmd = copy.deepcopy(raw_commands["show license"])
    if not lic_cmd.get("license"):
        raise ValueError("S3T80-62001: empty license list in 'show license'")

    frus_cmd = copy.deepcopy(raw_commands["show frus detail"])
    if not frus_cmd.get("enclosure-sku") or not frus_cmd.get("enclosure-fru"):
        raise ValueError("S3T80-62001: missing enclosure-sku or enclosure-fru in 'show frus detail'")

    secrets_cmd = copy.deepcopy(raw_commands["show frus secrets"])
    if not secrets_cmd.get("enclosure-fru-secrets"):
        raise ValueError("S3T80-62001: empty enclosure-fru-secrets in 'show frus secrets'")

    cfg_cmd = copy.deepcopy(raw_commands["show configuration"])
    if not cfg_cmd.get("system"):
        raise ValueError("S3T80-62001: empty system list in 'show configuration'")

    ordered_ctrls = _require_controllers_a_and_b(cfg_cmd.get("controllers", []), pn_label=S3T80_PART_NUMBER)
    cfg_cmd["controllers"] = ordered_ctrls
    cfg_cmd["dns-parameters"] = _order_by_controller(cfg_cmd.get("dns-parameters", []), "controller")
    cfg_cmd["mgmt-hostnames"] = _order_by_controller(cfg_cmd.get("mgmt-hostnames", []), "controller")

    ver_by_obj = {
        str(v.get("object-name", "")).strip().lower(): copy.deepcopy(v)
        for v in cfg_cmd.get("versions", [])
        if isinstance(v, dict)
    }
    if "controller-a-versions" not in ver_by_obj or "controller-b-versions" not in ver_by_obj:
        raise ValueError("S3T80-62001: missing controller-a-versions or controller-b-versions in 'show configuration'")
    cfg_cmd["versions"] = [ver_by_obj["controller-a-versions"], ver_by_obj["controller-b-versions"]]

    fru_versions = cfg_cmd.get("fru-versions", [])
    if not fru_versions:
        raise ValueError("S3T80-62001: missing fru-versions in 'show configuration'")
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
        raise ValueError("S3T80-62001: missing midplane-versions in 'show configuration'")
    if not {"A", "B"}.issubset(exp_ctrls):
        raise ValueError("S3T80-62001: missing expander-versions for Controller A or B")
    if not has_psus:
        raise ValueError("S3T80-62001: missing psu-versions in 'show configuration'")

    ports = copy.deepcopy(cfg_cmd.get("port", []))
    if not ports:
        for ctrl in ordered_ctrls:
            ports.extend(copy.deepcopy(ctrl.get("port", [])))
    ports = _order_by_controller(ports, "controller")
    port_ctrls = {str(p.get("controller", "")).strip().upper() for p in ports}
    if not {"A", "B"}.issubset(port_ctrls):
        raise ValueError("S3T80-62001: missing ports for Controller A or B")
    cfg_cmd["port"] = ports

    if not cfg_cmd.get("enclosures"):
        raise ValueError("S3T80-62001: missing enclosures in 'show configuration'")
    if not cfg_cmd.get("enclosure-sku") or not cfg_cmd.get("enclosure-fru"):
        raise ValueError("S3T80-62001: missing enclosure-sku or enclosure-fru in 'show configuration'")

    cert_cmd = copy.deepcopy(raw_commands["show certificates"])
    certs = _order_by_controller(cert_cmd.get("certificates", []), "certificate-controller")
    cert_ctrls = {str(c.get("certificate-controller", "")).strip().upper() for c in certs}
    if not {"A", "B"}.issubset(cert_ctrls):
        raise ValueError("S3T80-62001: missing certificate for Controller A or B")
    cert_cmd["certificates"] = certs

    return {
        "show firmware-bundles": fw_cmd,
        "show system": sys_cmd,
        "show license": lic_cmd,
        "show frus detail": frus_cmd,
        "show frus secrets": secrets_cmd,
        "show configuration": cfg_cmd,
        "show certificates": cert_cmd,
    }


def render_s3t80_cli_report(data, target_sn):
    """Render FW.txt in MSA CLI format matching Section 4 of the S3T80-62001 FAIR PDF."""
    del target_sn
    return render_msa_7cmd_cli_report(data, fru_secrets_fields=S3T80_FRU_SECRETS_FIELDS, ports_renderer=_render_ports_s3t80)


def render_s3t80_raw_report(data, target_sn):
    """Render FW_RAW.md with clean Markdown tables and complete key:value dumps."""
    return render_msa_raw_markdown(
        S3T80_PART_NUMBER,
        target_sn,
        "Chassis (`Chas S3T80` / HPE MSA 2070 32Gb FC SFF Storage)",
        S3T80_ALL_COMMANDS,
        data,
    )


def extract_s3t80_logs(test_results_dir, target_sn):
    """Extract FW.txt (MSA CLI) and FW_RAW.md (complete raw key:value) for S3T80-62001 chassis."""
    mfg_log_path = find_s3t80_mfg_default_log(test_results_dir)
    cert_log_path = find_s3t80_certificates_log(test_results_dir)

    raw_commands = parse_s3t80_mfg_default_commands(mfg_log_path)
    raw_commands["show certificates"] = parse_s3t80_certificates(cert_log_path)

    prepared = prepare_s3t80_data(raw_commands, target_sn)
    cli_lines = render_s3t80_cli_report(prepared, target_sn)
    raw_lines = render_s3t80_raw_report(prepared, target_sn)
    return cli_lines, raw_lines
