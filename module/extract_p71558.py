"""HPE MSA 2070 32G FC Controller / IOM (PN P71558-001) FW & Raw CLI log extraction."""

import ast
import copy
import os
import re

from .extract_p61070 import detect_p61070_controller
from .extract_s3t80 import render_s3t80_cli_report
from .log_io import find_step_dir, get_log_package_pn, to_long_path
from .msa2070_common import (
    MSA_ALL_COMMANDS as S3T80_ALL_COMMANDS,
    MSA_MFG_COMMANDS as S3T80_MFG_COMMANDS,
    _find_matching_step_dirs_desc,
    _has_valid_status,
    _order_by_controller,
    _parse_last_xml_command_safe,
    _require_controllers_a_and_b,
)
from .msa2070_raw_render import (
    _dump_raw_node,
    _render_raw_psu_versions_md_table,
    _render_raw_versions_md_table,
)

P71558_PART_NUMBER = "P71558-001"
P71558_CLI_REPORT_NAME = "FW.txt"
P71558_RAW_REPORT_NAME = "FW_RAW.md"
P71558_UNIT_TYPE = "IO P71558"

P71558_MFG_COMMANDS = S3T80_MFG_COMMANDS
P71558_ALL_COMMANDS = S3T80_ALL_COMMANDS


def _retag_pn_error(exc, old_prefix):
    """Rewrite a reused helper's PN error prefix to P71558-001."""
    msg = str(exc)
    if msg.startswith(old_prefix):
        msg = f"{P71558_PART_NUMBER}:" + msg[len(old_prefix):]
    return ValueError(msg)


def check_is_p71558(folder_name="", part_number=""):
    """Return True when the package or metadata PN is exactly P71558-001."""
    pn = (part_number or "").strip().upper()
    if not pn or pn == "-":
        pn = get_log_package_pn(folder_name or "")
    return pn == P71558_PART_NUMBER


def find_p71558_mfg_default_log(test_results_dir):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    try:
        step_dir = find_step_dir(test_results_dir, "test_mfg_restore_default_setting")
    except FileNotFoundError:
        step_dir = find_step_dir(test_results_dir, "rbod_test_mfg_default")
    log_path = os.path.join(step_dir, "debug.log")
    if not os.path.isfile(to_long_path(log_path)):
        raise FileNotFoundError(f"P71558-001: missing debug.log in {step_dir}")
    return log_path


def find_p71558_certificates_log(test_results_dir):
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
    raise ValueError("P71558-001: missing 'show certificates' XML response in restore_default steps")


def _extract_p71558_mfg_command(text, cmd):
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

    raise ValueError(f"P71558-001: missing or incomplete '{cmd}' block with status")


def parse_p71558_mfg_default_commands(log_path):
    """Parse all 6 required MSA commands from the mfg_restore_default_setting debug.log."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return {cmd: _extract_p71558_mfg_command(text, cmd) for cmd in P71558_MFG_COMMANDS}


def parse_p71558_certificates(log_path):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    parsed = _parse_last_xml_command_safe(text, "show certificates", "certificates")
    if parsed is not None:
        return parsed
    raise ValueError("P71558-001: missing valid 'show certificates' XML response with status")


def detect_p71558_controller(raw_commands, target_sn):
    """Map target_sn to ('ctrla'|'ctrlb', 'A'|'B') with FRU and redundancy cross-checks."""
    cfg_cmd = raw_commands.get("show configuration", {})
    frus_cmd = raw_commands.get("show frus detail", {})
    sys_cmd = raw_commands.get("show system", {})

    try:
        controller_role, ctrl_letter = detect_p61070_controller(cfg_cmd, frus_cmd, target_sn)
    except ValueError as exc:
        raise _retag_pn_error(exc, "P61070-001:") from exc

    sn_up = (target_sn or "").strip().upper()
    cfg_frus = [
        f for f in cfg_cmd.get("enclosure-fru", [])
        if isinstance(f, dict)
        and str(f.get("name", "")).strip().upper() == "RAID_IOM"
        and str(f.get("serial-number", "")).strip().upper() == sn_up
    ]
    if len(cfg_frus) != 1:
        raise ValueError(
            f"P71558-001: expected exactly 1 RAID_IOM FRU for SN '{sn_up}' in 'show configuration', found {len(cfg_frus)}"
        )

    expected_loc = "UPPER IOM SLOT" if ctrl_letter == "A" else "LOWER IOM SLOT"
    cfg_loc = str(cfg_frus[0].get("fru-location", "")).strip().upper()
    if cfg_loc in ("UPPER IOM SLOT", "LOWER IOM SLOT") and cfg_loc != expected_loc:
        raise ValueError(
            f"P71558-001: controller '{ctrl_letter}' contradicts 'show configuration' FRU location '{cfg_loc}' for SN '{sn_up}'"
        )

    red_key = f"controller-{ctrl_letter.lower()}-serial-number"
    for sys_item in sys_cmd.get("system", []):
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
                    f"P71558-001: 'show system' redundancy {red_key} '{red_sn}' contradicts SN '{sn_up}'"
                )

    return controller_role, ctrl_letter


def prepare_p71558_data(raw_commands, target_sn):
    """Validate and canonically order all 7 MSA commands for controller P71558-001."""
    for cmd in P71558_ALL_COMMANDS:
        if cmd not in raw_commands or not _has_valid_status(raw_commands[cmd]):
            raise ValueError(f"P71558-001: missing required command or status for '{cmd}'")

    controller_role, ctrl_letter = detect_p71558_controller(raw_commands, target_sn)

    fw_cmd = copy.deepcopy(raw_commands["show firmware-bundles"])
    if not fw_cmd.get("firmware-bundles"):
        raise ValueError("P71558-001: empty firmware-bundles in 'show firmware-bundles'")

    sys_cmd = copy.deepcopy(raw_commands["show system"])
    if not sys_cmd.get("system"):
        raise ValueError("P71558-001: empty system list in 'show system'")

    lic_cmd = copy.deepcopy(raw_commands["show license"])
    if not lic_cmd.get("license"):
        raise ValueError("P71558-001: empty license list in 'show license'")

    frus_cmd = copy.deepcopy(raw_commands["show frus detail"])
    if not frus_cmd.get("enclosure-sku") or not frus_cmd.get("enclosure-fru"):
        raise ValueError("P71558-001: missing enclosure-sku or enclosure-fru in 'show frus detail'")

    secrets_cmd = copy.deepcopy(raw_commands["show frus secrets"])
    if not secrets_cmd.get("enclosure-fru-secrets"):
        raise ValueError("P71558-001: empty enclosure-fru-secrets in 'show frus secrets'")

    cfg_cmd = copy.deepcopy(raw_commands["show configuration"])
    if not cfg_cmd.get("system"):
        raise ValueError("P71558-001: empty system list in 'show configuration'")

    try:
        ordered_ctrls = _require_controllers_a_and_b(cfg_cmd.get("controllers", []))
    except ValueError as exc:
        raise _retag_pn_error(exc, "S1H41-62001:") from exc

    cfg_cmd["controllers"] = ordered_ctrls
    cfg_cmd["dns-parameters"] = _order_by_controller(cfg_cmd.get("dns-parameters", []), "controller")
    cfg_cmd["mgmt-hostnames"] = _order_by_controller(cfg_cmd.get("mgmt-hostnames", []), "controller")

    ver_by_obj = {
        str(v.get("object-name", "")).strip().lower(): copy.deepcopy(v)
        for v in cfg_cmd.get("versions", [])
        if isinstance(v, dict)
    }
    if "controller-a-versions" not in ver_by_obj or "controller-b-versions" not in ver_by_obj:
        raise ValueError("P71558-001: missing controller-a-versions or controller-b-versions in 'show configuration'")
    cfg_cmd["versions"] = [ver_by_obj["controller-a-versions"], ver_by_obj["controller-b-versions"]]

    fru_versions = cfg_cmd.get("fru-versions", [])
    if not fru_versions:
        raise ValueError("P71558-001: missing fru-versions in 'show configuration'")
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
        raise ValueError("P71558-001: missing midplane-versions in 'show configuration'")
    if not {"A", "B"}.issubset(exp_ctrls):
        raise ValueError("P71558-001: missing expander-versions for Controller A or B")
    if not has_psus:
        raise ValueError("P71558-001: missing psu-versions in 'show configuration'")

    ports = copy.deepcopy(cfg_cmd.get("port", []))
    if not ports:
        for ctrl in ordered_ctrls:
            ports.extend(copy.deepcopy(ctrl.get("port", [])))
    ports = _order_by_controller(ports, "controller")
    port_ctrls = {str(p.get("controller", "")).strip().upper() for p in ports}
    if not {"A", "B"}.issubset(port_ctrls):
        raise ValueError("P71558-001: missing ports for Controller A or B")
    cfg_cmd["port"] = ports

    if not cfg_cmd.get("enclosures"):
        raise ValueError("P71558-001: missing enclosures in 'show configuration'")
    if not cfg_cmd.get("enclosure-sku") or not cfg_cmd.get("enclosure-fru"):
        raise ValueError("P71558-001: missing enclosure-sku or enclosure-fru in 'show configuration'")

    cert_cmd = copy.deepcopy(raw_commands["show certificates"])
    certs = _order_by_controller(cert_cmd.get("certificates", []), "certificate-controller")
    cert_ctrls = {str(c.get("certificate-controller", "")).strip().upper() for c in certs}
    if not {"A", "B"}.issubset(cert_ctrls):
        raise ValueError("P71558-001: missing certificate for Controller A or B")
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


def render_p71558_cli_report(data, target_sn):
    """Render FW.txt in MSA CLI format matching Section 5 (pages 4-16) of the P71558-001 FAIR PDF."""
    return render_s3t80_cli_report(data, target_sn)


def render_p71558_raw_report(data, target_sn, ctrl_letter):
    """Render FW_RAW.md with clean Markdown tables and complete key:value dumps."""
    ctrl_up = ctrl_letter.strip().upper()
    role = "ctrla" if ctrl_up == "A" else "ctrlb"
    lines = [
        f"# Raw MSA CLI Data — {P71558_PART_NUMBER}",
        "",
        f"- **Part Number**: `{P71558_PART_NUMBER}`",
        f"- **Target SN**: `{target_sn}`",
        f"- **Unit Type**: Controller (`{P71558_UNIT_TYPE}` / HPE MSA 2070 32G FC Controller)",
        f"- **Controller**: Controller {ctrl_up} (`{role}`)",
        "- **Commands**: 7 (`show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets`, `show configuration`, `show certificates`)",
        "",
    ]

    for cmd in P71558_ALL_COMMANDS:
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


def extract_p71558_logs(test_results_dir, target_sn):
    """Extract FW.txt (MSA CLI) and FW_RAW.md (complete raw key:value) for a P71558-001 controller SN."""
    mfg_log_path = find_p71558_mfg_default_log(test_results_dir)
    cert_log_path = find_p71558_certificates_log(test_results_dir)

    raw_commands = parse_p71558_mfg_default_commands(mfg_log_path)
    raw_commands["show certificates"] = parse_p71558_certificates(cert_log_path)

    prepared, controller_role, ctrl_letter = prepare_p71558_data(raw_commands, target_sn)
    cli_lines = render_p71558_cli_report(prepared, target_sn)
    raw_lines = render_p71558_raw_report(prepared, target_sn, ctrl_letter)
    return cli_lines, raw_lines, controller_role
