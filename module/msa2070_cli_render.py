"""Shared CLI report formatting and section renderers for HPE MSA 2070 parsers."""

from .msa2070_common import (
    P61070_VERSION_FIELDS,
    S1H41_LICENSE_FIELDS,
    S1H41_PSU_VERSION_FIELDS,
    S3T80_FRU_SECRETS_FIELDS,
    _get_sku_serial,
)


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


def _version_value(ver_dict, key):
    """Extract display value for a version row, matching CLI Help Version fallback."""
    val = str(ver_dict.get(key, "")).strip()
    if key == "pubs-version" and not val:
        return "No Help Version"
    return val


def _render_two_column_kv_table(columns, field_specs):
    """Render a 2-column aligned key/value table (Versions or PSU Versions) without collisions."""
    lbl_w = max(len(lbl) for lbl, _ in field_specs) + 3
    row_values = [
        (lbl, [_version_value(obj, key) for _, obj in columns])
        for lbl, key in field_specs
    ]
    col_widths = []
    for idx, (header, _) in enumerate(columns):
        max_len = max([len(header)] + [len(vals[idx]) for _, vals in row_values])
        col_widths.append(max_len + 4)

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

    lines = [
        "".join(header_parts).rstrip(),
        "".join(dash_parts).rstrip(),
    ]
    for lbl, vals in row_values:
        parts = [lbl.ljust(lbl_w)]
        for idx, val in enumerate(vals):
            parts.append(val if idx == len(vals) - 1 else val.ljust(col_widths[idx]))
        lines.append("".join(parts).rstrip())
    return lines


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


def _render_system_info_chassis(sys_obj, *, include_scsi=False):
    """Render MSA System Information block including Midplane Serial Number."""
    fields = [
        ("System Name", sys_obj.get("system-name", "")),
        ("System Contact", sys_obj.get("system-contact", "")),
        ("System Location", sys_obj.get("system-location", "")),
        ("System Information", sys_obj.get("system-information", "")),
        ("Midplane Serial Number", sys_obj.get("midplane-serial-number", "")),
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
    lines = ["System Information", "------------------"]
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


def _render_sku_and_frus_chassis(sku_list, fru_list):
    """Render SKU and full Enclosure FRU blocks (with Configuration SN and PSU Original SN/PN/Rev)."""
    lines = []
    for idx, sku in enumerate(sku_list):
        if idx > 0:
            lines.append("")
        lines.extend([
            "SKU",
            "---",
            _kv("Part Number", sku.get("sku-partnumber", "")),
            _kv("Serial Number", _get_sku_serial(sku)),
            _kv("Revision", sku.get("sku-revision", "")),
            _kv("Enclosure ID", sku.get("enclosure-id", "")),
        ])

    for fru in fru_list:
        if lines:
            lines.append("")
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
            ("Configuration SN", fru.get("configuration-serialnumber", "")),
            ("FRU Status", fru.get("fru-status", "")),
        ]
        orig_sn = fru.get("original-serialnumber", "")
        orig_pn = fru.get("original-partnumber", "")
        orig_rev = fru.get("original-revision", "")
        if str(fru.get("name", "")).strip().upper() == "POWER_SUPPLY" or any((orig_sn, orig_pn, orig_rev)):
            fields.extend([
                ("Original SN", orig_sn),
                ("Original PN", orig_pn),
                ("Original Rev", orig_rev),
            ])
        fields.append(("Enclosure ID", fru.get("enclosure-id", "")))
        lines.extend(["FRU", "---"])
        lines.extend(_kv(lbl, val) for lbl, val in fields)

    return lines


def _controller_fields(ctrl):
    return [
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


def _render_controller_lines(ctrl):
    """Render MSA Controller properties block matching OFAIR Section 4 pages 5-6."""
    lines = ["Controller", "-------------"]
    lines.extend(_kv(lbl, val) for lbl, val in _controller_fields(ctrl))
    return lines


def _render_controller_chassis(ctrl):
    """Render one Controller properties block matching OFAIR Section 5 pages 9-10."""
    lines = ["Controller", "----------"]
    lines.extend(_kv(lbl, val) for lbl, val in _controller_fields(ctrl))
    return lines


def _render_versions_table_cli(versions_list):
    """Render 2-column Controller A & Controller B Versions table with non-colliding padding."""
    ver_by_obj = {str(v.get("object-name", "")).lower(): v for v in versions_list}
    columns = []
    if "controller-a-versions" in ver_by_obj:
        columns.append(("Controller A Versions", ver_by_obj["controller-a-versions"]))
    if "controller-b-versions" in ver_by_obj:
        columns.append(("Controller B Versions", ver_by_obj["controller-b-versions"]))
    return ["Versions", "--------"] + _render_two_column_kv_table(columns, P61070_VERSION_FIELDS)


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
        r2_rows.append((exp.get("fw-revision", ""), exp.get("fw-revision-full", ""), exp.get("vpd-format-version", ""), exp.get("vpd-crc", "")))
        r3_rows.append((exp.get("cfg-format-version", ""), exp.get("cfg-crc", ""), exp.get("bootloader-version", ""), exp.get("cpld-version", ""), exp.get("part-number", "")))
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


def _render_fru_versions_chassis(fru_versions):
    """Render FRU Versions (Midplane Versions, Root Expanders A & B, PSU Versions 2-col table)."""
    lines = ["FRU Versions", "------------"]
    for idx, fv in enumerate(fru_versions):
        if idx > 0:
            lines.append("")
        if "enclosure-id" in fv:
            lines.append(_kv("Enclosure ID", fv.get("enclosure-id", "")))
            lines.append("")

        for mpv in fv.get("midplane-versions", []):
            lines.extend([
                "  Midplane Versions",
                "  -----------------",
                "  " + _kv("VPD Format Version", mpv.get("vpd-format-version", "")),
                "  " + _kv("VPD CRC", mpv.get("vpd-crc", "")),
                "  " + _kv("Config Mismatch Version", mpv.get("cfg-mismatch-version", "")),
                "  " + _kv("CPLD Version", mpv.get("cpld-version", "")),
                "  " + _kv("FRU Descriptor", mpv.get("fru-descriptor", "")),
                "  " + _kv("Part Number", mpv.get("part-number", "")),
                "  " + _kv("Midplane Serial Number", mpv.get("midplane-serial-number", "")),
            ])

        exps = fv.get("expander-versions", [])
        if exps:
            lines.append("")
            r1_rows = [("Name", "Location", "Ctlr")]
            r2_rows = [("Firmware Version", "Firmware Version (full)", "VPD Format Version", "VPD CRC")]
            r3_rows = [("CFG Format Version", "CFG CRC", "Boot Loader Version", "CPLD Version", "Part Number")]
            r4_rows = [("Serial Number",)]
            for exp in exps:
                r1_rows.append((exp.get("name", ""), exp.get("location", ""), exp.get("controller", "")))
                r2_rows.append((exp.get("fw-revision", ""), exp.get("fw-revision-full", ""), exp.get("vpd-format-version", ""), exp.get("vpd-crc", "")))
                r3_rows.append((exp.get("cfg-format-version", ""), exp.get("cfg-crc", ""), exp.get("bootloader-version", ""), exp.get("cpld-version", ""), exp.get("part-number", "")))
                r4_rows.append((exp.get("serial-number", ""),))

            w1 = _compute_col_widths(r1_rows, [17, 41, 4])
            w2 = _compute_col_widths(r2_rows, [17, 24, 19, 10])
            w3 = _compute_col_widths(r3_rows, [19, 10, 20, 13, 12])
            rule_len = max(sum(w1[:-1]) + len(r1_rows[0][-1]), sum(w2[:-1]) + len(r2_rows[0][-1]), sum(w3[:-1]) + len(r3_rows[0][-1]), 76)
            lines.extend([
                "  " + _format_table_row(r1_rows[0], w1),
                "    " + _format_table_row(r2_rows[0], w2),
                "    " + _format_table_row(r3_rows[0], w3),
                "    " + r4_rows[0][0],
                "    " + ("-" * rule_len),
            ])
            for i in range(1, len(r1_rows)):
                lines.append("  " + _format_table_row(r1_rows[i], w1))
                lines.append("    " + _format_table_row(r2_rows[i], w2))
                lines.append("    " + _format_table_row(r3_rows[i], w3))
                lines.append("    " + r4_rows[i][0])

        psus = fv.get("psu-versions", [])
        if psus:
            lines.append("")
            lines.extend(_render_two_column_kv_table([("PSU Versions", p) for p in psus], S1H41_PSU_VERSION_FIELDS))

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
        main_rows.append((p.get("port", ""), p.get("media", ""), p.get("target-id", ""), p.get("status", ""), speed_disp, p.get("health", ""), p.get("health-reason", ""), ""))
        fc = (p.get("fc-port") or [{}])[0]
        sfp_present = str(fc.get("sfp-present", "")).strip().lower() == "present"
        sub_rows.append((
            fc.get("configured-topology", "PTP"),
            fc.get("primary-loop-id", "N/A"),
            fc.get("sfp-status", "OK") if sfp_present else "Not present",
            fc.get("sfp-part-number", "") if sfp_present else "",
            fc.get("sfp-supported-speeds", "N/A") if sfp_present else "N/A",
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


def _render_ports_chassis(ports):
    """Render Ports tables grouped by controller (A1-A4 then B1-B4) including Speed(C)."""
    lines = []
    groups = [
        [p for p in ports if str(p.get("controller", "")).strip().upper() == "A"],
        [p for p in ports if str(p.get("controller", "")).strip().upper() == "B"],
    ]
    groups = [g for g in groups if g]

    for g_idx, group in enumerate(groups):
        if g_idx > 0:
            lines.append("")
        main_header = ("Ports", "Media", "Target ID", "Status", "Speed(A)", "Speed(C)", "Health", "Reason", "Action")
        main_rows = [main_header]
        sub_header = ("Topo(C)", "PID", "SFP Status", "Part Number", "Supported Speeds")
        sub_rows = [sub_header]

        for p in group:
            actual_spd = str(p.get("actual-speed", "")).strip()
            cfg_spd = str(p.get("configured-speed", "")).strip()
            speed_a = "" if (not actual_spd or actual_spd.upper() == "N/A") else actual_spd
            main_rows.append((p.get("port", ""), p.get("media", ""), p.get("target-id", ""), p.get("status", ""), speed_a, cfg_spd, p.get("health", ""), p.get("health-reason", ""), ""))
            fc = (p.get("fc-port") or [{}])[0]
            sfp_present = str(fc.get("sfp-present", "")).strip().lower() == "present"
            sub_rows.append((
                fc.get("configured-topology", "PTP"),
                fc.get("primary-loop-id", "N/A"),
                fc.get("sfp-status", "OK") if sfp_present else "Not present",
                fc.get("sfp-part-number", "") if sfp_present else "",
                fc.get("sfp-supported-speeds", "N/A") if sfp_present else "N/A",
            ))

        mw = _compute_col_widths(main_rows, [8, 8, 19, 15, 10, 10, 9, 8, 6])
        sw = _compute_col_widths(sub_rows, [10, 6, 13, 21, 16])
        main_rule = max(76, sum(mw[:-1]) + len(main_header[-1]))
        sub_rule = max(66, sum(sw[:-1]) + len(sub_header[-1]))

        lines.extend([_format_table_row(main_header, mw), "-" * main_rule])
        for i in range(1, len(main_rows)):
            lines.append(_format_table_row(main_rows[i], mw))
            lines.append("   " + _format_table_row(sub_header, sw))
            lines.append("   " + ("-" * sub_rule))
            lines.append("   " + _format_table_row(sub_rows[i], sw))
        lines.append("-" * main_rule)

    return lines


def _render_ports_s3t80(ports):
    """Render Ports A & B tables leaving Speed(A) empty when actual-speed is N/A."""
    return _render_ports_chassis(ports)


def _render_storage_and_enclosure_tables(cfg_cmd):
    """Render Disks, Enclosure Slots, Disk Groups, Pools, and Enclosures sections."""
    lines = [
        "Location   Serial Number   Vendor   Rev   Description      Usage   Jobs",
        "   Speed (kr/min)   Size   Sec Fmt   Disk Group   Pool   Tier   Health",
        "-" * 75,
    ]
    for drv in cfg_cmd.get("drives", []):
        lines.append(
            f"{drv.get('location', '')}   {drv.get('serial-number', '')}   "
            f"{drv.get('vendor', '')}   {drv.get('revision', '')}   {drv.get('description', '')}"
        )
    lines.append("-" * 75)
    lines.append("")

    slots = sorted(
        [s for s in cfg_cmd.get("enclosure-list", []) if isinstance(s, dict)],
        key=lambda s: (int(s.get("enclosure-id", 0) or 0), int(s.get("slot", 0) or 0)),
    )
    if slots:
        slot_header = ("Status", "Encl", "Slot", "Vendor", "Model", "Serial Number", "Size")
        slot_rows = [slot_header]
        for s in slots:
            slot_rows.append((s.get("status", ""), s.get("enclosure-id", ""), s.get("slot", ""), s.get("vendor", ""), s.get("model", ""), s.get("serial-number", ""), s.get("size", "")))
        sw = _compute_col_widths(slot_rows, [14, 7, 7, 9, 10, 16, 4])
        slot_rule = max(75, sum(sw[:-1]) + len(slot_header[-1]))
        lines.extend([_format_table_row(slot_header, sw), "-" * slot_rule])
        lines.extend(_format_table_row(row, sw) for row in slot_rows[1:])
        lines.append("-" * slot_rule)
        lines.append("")

    lines.extend([
        "Name   Size   Free   Pool   Tier   % of Pool   Own   RAID   Disks   Chk   Status",
        "   Current Job   Job%   Sec Fmt   Health",
        "-" * 79,
        "-" * 79,
        "",
        "Name   Serial Number   Blocksize   Total Size   Avail   Snap Size",
        "   OverCommit   Disk Groups   Volumes   Low Thresh   Mid Thresh   High Thresh",
        "   Sec Fmt   Health",
        "-" * 79,
        "-" * 79,
        "",
    ])

    enclosures = [e for e in cfg_cmd.get("enclosures", []) if isinstance(e, dict)]
    r1_rows = [("Encl", "Encl WWN", "Name", "Location", "Rack", "Pos")]
    r2_rows = [("Vendor", "Model", "Top Level Assembly Part Number", "EMP A CH:ID Rev")]
    r3_rows = [("EMP B CH:ID Rev", "Midplane Type", "Health", "Reason", "Action")]
    for e in enclosures:
        r1_rows.append((e.get("enclosure-id", ""), e.get("enclosure-wwn", ""), e.get("name", ""), e.get("location", ""), e.get("rack-number", ""), e.get("rack-position", "")))
        r2_rows.append((e.get("vendor", ""), e.get("model", ""), e.get("fru-tlapn", ""), e.get("emp-a-ch-id-rev", "")))
        r3_rows.append((e.get("emp-b-ch-id-rev", ""), e.get("midplane-type", ""), e.get("health", ""), e.get("health-reason", ""), e.get("health-recommendation", "")))

    w1 = _compute_col_widths(r1_rows, [6, 19, 12, 16, 6, 4])
    w2 = _compute_col_widths(r2_rows, [9, 20, 33, 16])
    w3 = _compute_col_widths(r3_rows, [18, 16, 9, 9, 6])
    enc_rule = max(79, sum(w1[:-1]) + len(r1_rows[0][-1]), 2 + sum(w2[:-1]) + len(r2_rows[0][-1]), 2 + sum(w3[:-1]) + len(r3_rows[0][-1]))
    lines.extend([
        _format_table_row(r1_rows[0], w1),
        "  " + _format_table_row(r2_rows[0], w2),
        "  " + _format_table_row(r3_rows[0], w3),
        "-" * enc_rule,
    ])
    for i in range(1, len(r1_rows)):
        lines.append(_format_table_row(r1_rows[i], w1))
        lines.append("  " + _format_table_row(r2_rows[i], w2))
        lines.append("  " + _format_table_row(r3_rows[i], w3))
    lines.append("-" * enc_rule)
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
        r1_rows.append((c.get("certificate-name", ""), c.get("certificate-type", ""), c.get("certificate-controller", ""), c.get("certificate-service-web", "")))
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


def render_msa_7cmd_cli_report(data, *, fru_secrets_fields=S3T80_FRU_SECRETS_FIELDS, ports_renderer=_render_ports_chassis):
    """Render the standard 7-command MSA CLI report shared by P61070, P71558, S1H41, and S3T80."""
    lines = []

    # 1. # show firmware-bundles
    fw_cmd = data["show firmware-bundles"]
    fw_h = ("Bundle Version", "Build Date", "Status", "Health", "Reason", "Action")
    fw_rows = [fw_h]
    for b in fw_cmd["firmware-bundles"]:
        fw_rows.append((b.get("bundle-version", ""), b.get("build-date", ""), b.get("status", ""), b.get("health", ""), b.get("health-reason", ""), b.get("health-recommendation", "")))
    fw_w = _compute_col_widths(fw_rows, [17, 23, 10, 9, 9, 6])
    fw_rule = max(76, sum(fw_w[:-1]) + len(fw_h[-1]))
    lines.extend(["# show firmware-bundles", "", _format_table_row(fw_h, fw_w), "-" * fw_rule])
    lines.extend(_format_table_row(row, fw_w) for row in fw_rows[1:])
    lines.append("-" * fw_rule)
    lines.extend(_format_status_lines(fw_cmd["status"]))
    lines.extend(["", ""])

    # 2. # show system
    sys_cmd = data["show system"]
    lines.extend(["# show system", ""])
    lines.extend(_render_system_info_chassis(sys_cmd["system"][0], include_scsi=False))
    lines.extend(_format_status_lines(sys_cmd["status"]))
    lines.extend(["", ""])

    # 3. # show license
    lic_cmd = data["show license"]
    lic_obj = lic_cmd["license"][0]
    lines.extend(["# show license", ""])
    lines.extend(_kv(lbl, lic_obj.get(key, "")) for lbl, key in S1H41_LICENSE_FIELDS)
    lines.extend(_format_status_lines(lic_cmd["status"]))
    lines.extend(["", ""])

    # 4. # show fru detail
    frus_cmd = data["show frus detail"]
    lines.extend(["# show fru detail", ""])
    lines.extend(_render_sku_and_frus_chassis(frus_cmd["enclosure-sku"], frus_cmd["enclosure-fru"]))
    lines.append("")
    lines.extend(_format_status_lines(frus_cmd["status"]))
    lines.extend(["", ""])

    # 5. # show fru secrets detail
    secrets_cmd = data["show frus secrets"]
    lines.extend(["# show fru secrets detail", ""])
    for idx, sec in enumerate(secrets_cmd["enclosure-fru-secrets"]):
        if idx > 0:
            lines.append("")
        lines.extend(["Midplane Information", "--------------------"])
        lines.extend(_kv(lbl, sec.get(key, "")) for lbl, key in fru_secrets_fields)
    lines.append("")
    lines.extend(_format_status_lines(secrets_cmd["status"]))
    lines.extend(["", ""])

    # 6. # show configuration
    cfg_cmd = data["show configuration"]
    lines.extend(["# show configuration", ""])
    lines.extend(_render_system_info_chassis(cfg_cmd["system"][0], include_scsi=True))

    for ctrl in cfg_cmd["controllers"]:
        lines.append("")
        lines.extend(_render_controller_chassis(ctrl))

    for dns in cfg_cmd.get("dns-parameters", []):
        cid = str(dns.get("controller", "")).strip()
        lines.extend(["", f"Controller {cid}", "------------", _kv("Controller", cid), _kv("Name Servers", dns.get("name-servers", "")), _kv("Search Domains", dns.get("search-domains", ""))])

    for mgmt in cfg_cmd.get("mgmt-hostnames", []):
        lines.extend(["", "Management Hostnames", "--------------------", _kv("Controller", mgmt.get("controller", "")), _kv("DNS management-hostname", mgmt.get("mgmt-hostname", "")), _kv("Domain Name(DNS)", mgmt.get("domain-name", ""))])

    ver_by_obj = {str(v.get("object-name", "")).lower(): v for v in cfg_cmd["versions"]}
    lines.append("")
    lines.extend(_render_two_column_kv_table(
        [("Controller A Versions", ver_by_obj["controller-a-versions"]), ("Controller B Versions", ver_by_obj["controller-b-versions"])],
        P61070_VERSION_FIELDS,
    ))

    lines.append("")
    lines.extend(_render_fru_versions_chassis(cfg_cmd["fru-versions"]))
    lines.append("")
    lines.extend(ports_renderer(cfg_cmd["port"]))
    lines.append("")
    lines.extend(_render_storage_and_enclosure_tables(cfg_cmd))
    lines.append("")
    lines.extend(_render_sku_and_frus_chassis(cfg_cmd["enclosure-sku"], cfg_cmd["enclosure-fru"]))
    lines.append("")
    lines.extend(_format_status_lines(cfg_cmd["status"]))
    lines.extend(["", ""])

    # 7. # show certificates
    lines.extend(_render_certificates_cli(data["show certificates"]))

    return [line.rstrip() + "\n" for line in lines]
