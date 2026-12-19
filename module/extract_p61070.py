"""HPE MSA 2070 FC Controller (PN P61070-001) FW & Raw CLI log extraction."""

import copy

from .log_io import get_log_package_pn
from .msa2070_cli_render import (
    _compute_col_widths,
    _format_status_lines,
    _format_table_row,
    _kv,
    _render_certificates_cli,
    _render_controller_lines,
    _render_expanders_cli,
    _render_fru_lines,
    _render_ports_cli,
    _render_system_info_lines,
    _render_versions_table_cli,
    _version_value,
    render_msa_7cmd_cli_report,
)
from .msa2070_common import (
    MSA_ALL_COMMANDS,
    MSA_MFG_COMMANDS,
    P61070_VERSION_FIELDS,
    S3T80_FRU_SECRETS_FIELDS,
    _EXPECTED_FRU_LOCATIONS,
    _find_matching_step_dirs_desc,
    _has_valid_status,
    _order_by_controller,
    _parse_xml_response,
    _require_controllers_a_and_b,
    _xml_object_to_dict,
    extract_msa_mfg_command,
    find_msa_certificates_log,
    find_msa_mfg_default_log,
    parse_msa_certificates,
)
from .msa2070_raw_render import (
    _dump_raw_node,
    _escape_md_cell,
    _render_raw_versions_md_table,
    render_msa_raw_markdown,
)
from .log_io import to_long_path

P61070_PART_NUMBER = "P61070-001"
P61070_CLI_REPORT_NAME = "FW.txt"
P61070_RAW_REPORT_NAME = "FW_RAW.md"

P61070_MFG_COMMANDS = MSA_MFG_COMMANDS
P61070_ALL_COMMANDS = MSA_ALL_COMMANDS


def check_is_p61070(folder_name="", part_number=""):
    """Return True when the package or metadata PN is exactly P61070-001."""
    pn = (part_number or "").strip().upper()
    if not pn or pn == "-":
        pn = get_log_package_pn(folder_name or "")
    return pn == P61070_PART_NUMBER


def find_p61070_mfg_default_log(test_results_dir):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    return find_msa_mfg_default_log(test_results_dir, P61070_PART_NUMBER)


def find_p61070_certificates_log(test_results_dir):
    """Locate the post-remove-certs restore_default debug.log containing show certificates XML."""
    return find_msa_certificates_log(test_results_dir, P61070_PART_NUMBER)


def _extract_command_from_mfg_text(text, cmd):
    """Parse one command block from Step 62 text (dict line first, XML response fallback)."""
    return extract_msa_mfg_command(text, cmd, P61070_PART_NUMBER)


def parse_p61070_mfg_default_commands(log_path):
    """Parse all 6 required MSA commands from the mfg_restore_default_setting debug.log."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return {cmd: _extract_command_from_mfg_text(text, cmd) for cmd in P61070_MFG_COMMANDS}


def parse_p61070_certificates(log_path):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    return parse_msa_certificates(log_path, P61070_PART_NUMBER)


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

    ordered_ctrls = _require_controllers_a_and_b(cfg_cmd.get("controllers", []), pn_label=P61070_PART_NUMBER)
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


def render_p61070_cli_report(data, target_sn, ctrl_letter=None):
    """Render FW.txt in MSA CLI format matching Section 4 (pages 4-12) of the P61070-001 FAIR PDF."""
    del target_sn, ctrl_letter
    return render_msa_7cmd_cli_report(data, fru_secrets_fields=S3T80_FRU_SECRETS_FIELDS)


def render_p61070_raw_report(data, target_sn, ctrl_letter):
    """Render FW_RAW.md with clean Markdown sections, Versions/PSU tables, and full key:value dumps."""
    ctrl_up = ctrl_letter.strip().upper()
    role = "ctrla" if ctrl_up == "A" else "ctrlb"
    return render_msa_raw_markdown(
        P61070_PART_NUMBER,
        target_sn,
        "Controller (`IO P61070` / HPE MSA 2070 16G FC Controller)",
        P61070_ALL_COMMANDS,
        data,
        extra_meta_lines=[f"- **Controller**: Controller {ctrl_up} (`{role}`)"],
    )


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
