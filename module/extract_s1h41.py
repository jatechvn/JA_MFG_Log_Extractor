"""HPE MSA 2070 16Gb FC LFF Storage Chassis (PN S1H41-62001) FW & Raw CLI log extraction."""

import copy

from .log_io import get_log_package_pn, to_long_path
from .msa2070_cli_render import (
    _render_controller_chassis,
    _render_fru_versions_chassis,
    _render_ports_chassis,
    _render_sku_and_frus_chassis,
    _render_storage_and_enclosure_tables,
    _render_system_info_chassis,
    _render_two_column_kv_table,
    render_msa_7cmd_cli_report,
)
from .msa2070_common import (
    MSA_ALL_COMMANDS,
    MSA_MFG_COMMANDS,
    S1H41_FRU_SECRETS_FIELDS,
    S1H41_LICENSE_FIELDS,
    S1H41_PSU_VERSION_FIELDS,
    _get_sku_serial,
    _has_valid_status,
    _order_by_controller,
    _parse_last_xml_command,
    _parse_last_xml_command_safe,
    _require_controllers_a_and_b,
    extract_msa_mfg_command,
    find_msa_certificates_log,
    find_msa_mfg_default_log,
    parse_msa_certificates,
)
from .msa2070_raw_render import (
    _render_raw_psu_versions_md_table,
    render_msa_raw_markdown,
)

S1H41_PART_NUMBER = "S1H41-62001"
S1H41_CLI_REPORT_NAME = "FW.txt"
S1H41_RAW_REPORT_NAME = "FW_RAW.md"

S1H41_MFG_COMMANDS = MSA_MFG_COMMANDS
S1H41_ALL_COMMANDS = MSA_ALL_COMMANDS


def check_is_s1h41(folder_name="", part_number=""):
    """Return True when the package or metadata PN is exactly S1H41-62001."""
    pn = (part_number or "").strip().upper()
    if not pn or pn == "-":
        pn = get_log_package_pn(folder_name or "")
    return pn == S1H41_PART_NUMBER


def find_s1h41_mfg_default_log(test_results_dir):
    """Locate the mfg restore default debug.log containing MSA show commands."""
    return find_msa_mfg_default_log(test_results_dir, S1H41_PART_NUMBER)


def find_s1h41_certificates_log(test_results_dir):
    """Locate the post-remove-certs restore_default debug.log containing show certificates XML."""
    return find_msa_certificates_log(test_results_dir, S1H41_PART_NUMBER)


def _extract_mfg_command(text, cmd):
    """Parse one mfg command block from Step 62 text (dict line first, XML response fallback)."""
    return extract_msa_mfg_command(text, cmd, S1H41_PART_NUMBER)


def parse_s1h41_mfg_default_commands(log_path):
    """Parse all 6 required MSA commands from the mfg_restore_default_setting debug.log."""
    with open(to_long_path(log_path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return {cmd: _extract_mfg_command(text, cmd) for cmd in S1H41_MFG_COMMANDS}


def parse_s1h41_certificates(log_path):
    """Parse the LAST valid post-reset <RESPONSE REQUEST='show certificates'> XML block."""
    return parse_msa_certificates(log_path, S1H41_PART_NUMBER)


def validate_s1h41_target_sn(raw_commands, target_sn):
    """Verify target_sn matches the chassis midplane/SKU serial across MSA commands."""
    sn_up = (target_sn or "").strip().upper()
    if not sn_up:
        raise ValueError("S1H41-62001: empty target serial number")

    sys_list = raw_commands.get("show system", {}).get("system", [])
    if not sys_list:
        raise ValueError("S1H41-62001: missing system list in 'show system'")
    sys_midplane_sn = str(sys_list[0].get("midplane-serial-number", "")).strip().upper()
    if sys_midplane_sn != sn_up:
        raise ValueError(
            f"S1H41-62001: 'show system' midplane-serial-number '{sys_midplane_sn}' does not match target SN '{sn_up}'"
        )

    frus_cmd = raw_commands.get("show frus detail", {})
    midplane_frus = [
        f for f in frus_cmd.get("enclosure-fru", [])
        if isinstance(f, dict) and str(f.get("name", "")).strip().upper() == "CHASSIS_MIDPLANE"
    ]
    if len(midplane_frus) != 1:
        raise ValueError(
            f"S1H41-62001: expected exactly 1 CHASSIS_MIDPLANE FRU in 'show frus detail', found {len(midplane_frus)}"
        )
    fru_sn = str(midplane_frus[0].get("serial-number", "")).strip().upper()
    if fru_sn != sn_up:
        raise ValueError(
            f"S1H41-62001: CHASSIS_MIDPLANE serial '{fru_sn}' does not match target SN '{sn_up}'"
        )

    checks = []
    for sku in frus_cmd.get("enclosure-sku", []):
        sku_sn = _get_sku_serial(sku)
        if sku_sn:
            checks.append(("show frus detail -> enclosure-sku", sku_sn))

    cfg_cmd = raw_commands.get("show configuration", {})
    for sys_item in cfg_cmd.get("system", []):
        val = str(sys_item.get("midplane-serial-number", "")).strip().upper()
        if val:
            checks.append(("show configuration -> system.midplane-serial-number", val))
    for fv in cfg_cmd.get("fru-versions", []):
        for mpv in fv.get("midplane-versions", []) if isinstance(fv, dict) else []:
            val = str(mpv.get("midplane-serial-number", "")).strip().upper()
            if val:
                checks.append(("show configuration -> midplane-versions.midplane-serial-number", val))
    for enc in cfg_cmd.get("enclosures", []):
        val = str(enc.get("midplane-serial-number", "")).strip().upper()
        if val:
            checks.append(("show configuration -> enclosures.midplane-serial-number", val))
    for sku in cfg_cmd.get("enclosure-sku", []):
        sku_sn = _get_sku_serial(sku)
        if sku_sn:
            checks.append(("show configuration -> enclosure-sku", sku_sn))
    for fru in cfg_cmd.get("enclosure-fru", []):
        if isinstance(fru, dict) and str(fru.get("name", "")).strip().upper() == "CHASSIS_MIDPLANE":
            val = str(fru.get("serial-number", "")).strip().upper()
            if val:
                checks.append(("show configuration -> CHASSIS_MIDPLANE", val))
    secrets_cmd = raw_commands.get("show frus secrets")
    if isinstance(secrets_cmd, dict):
        for sec in secrets_cmd.get("enclosure-fru-secrets", []):
            if not isinstance(sec, dict):
                continue
            for key in ("fru-tlasn", "fru-oemsn"):
                val = str(sec.get(key, "")).strip().upper()
                if val:
                    checks.append((f"show frus secrets -> {key}", val))

    for source_label, found_sn in checks:
        if found_sn != sn_up:
            raise ValueError(
                f"S1H41-62001: {source_label} '{found_sn}' contradicts target SN '{sn_up}'"
            )


def prepare_s1h41_data(raw_commands, target_sn):
    """Validate and canonically order all 7 MSA commands for chassis S1H41-62001."""
    for cmd in S1H41_ALL_COMMANDS:
        if cmd not in raw_commands or not _has_valid_status(raw_commands[cmd]):
            raise ValueError(f"S1H41-62001: missing required command or status for '{cmd}'")

    validate_s1h41_target_sn(raw_commands, target_sn)

    fw_cmd = copy.deepcopy(raw_commands["show firmware-bundles"])
    if not fw_cmd.get("firmware-bundles"):
        raise ValueError("S1H41-62001: empty firmware-bundles in 'show firmware-bundles'")

    sys_cmd = copy.deepcopy(raw_commands["show system"])
    if not sys_cmd.get("system"):
        raise ValueError("S1H41-62001: empty system list in 'show system'")

    lic_cmd = copy.deepcopy(raw_commands["show license"])
    if not lic_cmd.get("license"):
        raise ValueError("S1H41-62001: empty license list in 'show license'")

    frus_cmd = copy.deepcopy(raw_commands["show frus detail"])
    if not frus_cmd.get("enclosure-sku") or not frus_cmd.get("enclosure-fru"):
        raise ValueError("S1H41-62001: missing enclosure-sku or enclosure-fru in 'show frus detail'")

    secrets_cmd = copy.deepcopy(raw_commands["show frus secrets"])
    secrets_list = secrets_cmd.get("enclosure-fru-secrets", [])
    if not secrets_list:
        raise ValueError("S1H41-62001: empty enclosure-fru-secrets in 'show frus secrets'")
    sn_up = (target_sn or "").strip().upper()
    if not any(
        isinstance(sec, dict)
        and (
            str(sec.get("fru-tlasn", "")).strip().upper() == sn_up
            or str(sec.get("fru-oemsn", "")).strip().upper() == sn_up
        )
        for sec in secrets_list
    ):
        raise ValueError(
            f"S1H41-62001: missing matching fru-tlasn/fru-oemsn for target SN '{sn_up}' in 'show frus secrets'"
        )

    cfg_cmd = copy.deepcopy(raw_commands["show configuration"])
    if not cfg_cmd.get("system"):
        raise ValueError("S1H41-62001: empty system list in 'show configuration'")

    ordered_ctrls = _require_controllers_a_and_b(cfg_cmd.get("controllers", []), pn_label=S1H41_PART_NUMBER)
    cfg_cmd["controllers"] = ordered_ctrls
    cfg_cmd["dns-parameters"] = _order_by_controller(cfg_cmd.get("dns-parameters", []), "controller")
    cfg_cmd["mgmt-hostnames"] = _order_by_controller(cfg_cmd.get("mgmt-hostnames", []), "controller")

    ver_by_obj = {
        str(v.get("object-name", "")).strip().lower(): copy.deepcopy(v)
        for v in cfg_cmd.get("versions", [])
        if isinstance(v, dict)
    }
    if "controller-a-versions" not in ver_by_obj or "controller-b-versions" not in ver_by_obj:
        raise ValueError("S1H41-62001: missing controller-a-versions or controller-b-versions in 'show configuration'")
    cfg_cmd["versions"] = [ver_by_obj["controller-a-versions"], ver_by_obj["controller-b-versions"]]

    fru_versions = cfg_cmd.get("fru-versions", [])
    if not fru_versions:
        raise ValueError("S1H41-62001: missing fru-versions in 'show configuration'")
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
        raise ValueError("S1H41-62001: missing midplane-versions in 'show configuration'")
    if not {"A", "B"}.issubset(exp_ctrls):
        raise ValueError("S1H41-62001: missing expander-versions for Controller A or B")
    if not has_psus:
        raise ValueError("S1H41-62001: missing psu-versions in 'show configuration'")

    ports = copy.deepcopy(cfg_cmd.get("port", []))
    if not ports:
        for ctrl in ordered_ctrls:
            ports.extend(copy.deepcopy(ctrl.get("port", [])))
    ports = _order_by_controller(ports, "controller")
    port_ctrls = {str(p.get("controller", "")).strip().upper() for p in ports}
    if not {"A", "B"}.issubset(port_ctrls):
        raise ValueError("S1H41-62001: missing ports for Controller A or B")
    cfg_cmd["port"] = ports

    if not cfg_cmd.get("enclosures"):
        raise ValueError("S1H41-62001: missing enclosures in 'show configuration'")
    if not cfg_cmd.get("enclosure-sku") or not cfg_cmd.get("enclosure-fru"):
        raise ValueError("S1H41-62001: missing enclosure-sku or enclosure-fru in 'show configuration'")

    cert_cmd = copy.deepcopy(raw_commands["show certificates"])
    certs = _order_by_controller(cert_cmd.get("certificates", []), "certificate-controller")
    cert_ctrls = {str(c.get("certificate-controller", "")).strip().upper() for c in certs}
    if not {"A", "B"}.issubset(cert_ctrls):
        raise ValueError("S1H41-62001: missing certificate for Controller A or B")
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


def render_s1h41_cli_report(data, target_sn):
    """Render FW.txt in MSA CLI format matching Section 4 (pages 2-10) of the S1H41-62001 Rev D PDF."""
    del target_sn
    return render_msa_7cmd_cli_report(data, fru_secrets_fields=S1H41_FRU_SECRETS_FIELDS)


def render_s1h41_raw_report(data, target_sn):
    """Render FW_RAW.md with clean Markdown tables and complete key:value dumps."""
    return render_msa_raw_markdown(
        S1H41_PART_NUMBER,
        target_sn,
        "Chassis (`Chas S1H41` / HPE MSA 2070 16Gb FC LFF Storage)",
        S1H41_ALL_COMMANDS,
        data,
    )


def extract_s1h41_logs(test_results_dir, target_sn):
    """Extract FW.txt (MSA CLI) and FW_RAW.md (complete raw key:value) for S1H41-62001 chassis."""
    mfg_log_path = find_s1h41_mfg_default_log(test_results_dir)
    cert_log_path = find_s1h41_certificates_log(test_results_dir)

    raw_commands = parse_s1h41_mfg_default_commands(mfg_log_path)
    raw_commands["show certificates"] = parse_s1h41_certificates(cert_log_path)

    prepared = prepare_s1h41_data(raw_commands, target_sn)
    cli_lines = render_s1h41_cli_report(prepared, target_sn)
    raw_lines = render_s1h41_raw_report(prepared, target_sn)
    return cli_lines, raw_lines
