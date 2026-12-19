"""Shared Markdown / YAML raw report rendering for HPE MSA 2070 parsers."""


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


def _render_raw_psu_versions_md_table(fru_versions):
    """Render PSU 1 vs PSU 2 version properties as a clean 2-column Markdown table."""
    psus = []
    for fv in fru_versions:
        if isinstance(fv, dict):
            psus.extend(fv.get("psu-versions", []))
    if not psus:
        return []

    psu1 = psus[0] if len(psus) > 0 else {}
    psu2 = psus[1] if len(psus) > 1 else {}
    seen_keys = []
    for src in (psu1, psu2):
        for k in src:
            if k != "object-name" and k not in seen_keys:
                seen_keys.append(k)

    lines = [
        "### PSU Versions (PSU 1 vs PSU 2)",
        "",
        "| Field Key | PSU 1, Left | PSU 2, Right |",
        "| --- | --- | --- |",
    ]
    for k in seen_keys:
        v1 = _escape_md_cell(psu1.get(k, ""))
        v2 = _escape_md_cell(psu2.get(k, ""))
        lines.append(f"| `{k}` | {v1} | {v2} |")
    lines.append("")
    return lines


def render_msa_raw_markdown(part_number, target_sn, unit_type_line, commands, data, extra_meta_lines=None):
    """Render FW_RAW.md with clean Markdown tables and complete key:value dumps."""
    cmd_desc = ", ".join(f"`{cmd}`" for cmd in commands)
    lines = [
        f"# Raw MSA CLI Data — {part_number}",
        "",
        f"- **Part Number**: `{part_number}`",
        f"- **Target SN**: `{target_sn}`",
        f"- **Unit Type**: {unit_type_line}",
    ]
    if extra_meta_lines:
        lines.extend(extra_meta_lines)
    lines.extend([
        f"- **Commands**: {len(commands)} ({cmd_desc})",
        "",
    ])

    for cmd in commands:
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
