# -*- coding: utf-8 -*-
"""Terminal ANSI table rendering helpers for remote/local log discovery results."""

import shutil
import sys
import unicodedata
from typing import Callable, List, Optional, Sequence, Tuple

from .console_style import Color


class _TableColor:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    GRAY = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_CYAN = "\033[96m"
    WHITE = "\033[97m"


_ENTRIES_COLUMNS = [
    ("STT", 3),
    ("Công đoạn", 9),
    ("Kết quả", 7),
    ("Bắt đầu ghi log", 19),
    ("Kết thúc (Đẩy MES)", 19),
    ("Tên gói log (Thư mục / Tệp tin)", 72),
]

_STAGE_DISPLAY_LABELS = {
    "rbod_fin2": "RBOD FIN2",
    "jbod_cto": "JBOD CTO",
    "rbod_fin1": "RBOD FIN1",
    "rbod_bft": "RBOD BFT",
    "rbod_fqa": "RBOD FQA",
    "jbod_bft": "JBOD BFT",
    "jbod_fin2": "JBOD FIN2",
    "jbod_fin1": "JBOD FIN1",
    "chassis_generic": "GENERIC",
    "psu": "PSU",
}


def _display_width(text: str) -> int:
    """Estimate terminal display width of text without ANSI escape sequences."""
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        eaw = unicodedata.east_asian_width(ch)
        width += 2 if eaw in ("W", "F") else 1
    return width


def _pad_display(text: str, width: int) -> str:
    """Right-pad text to terminal display width."""
    return text + " " * max(0, width - _display_width(text))


def _truncate_display(text: str, width: int, keep_tail: bool = False) -> str:
    """Truncate text to display width with '...'."""
    if _display_width(text) <= width:
        return text
    budget = max(0, width - 3)
    if keep_tail:
        out = ""
        for ch in reversed(text):
            if _display_width(ch + out) > budget:
                break
            out = ch + out
        return "..." + out
    out = ""
    for ch in text:
        if _display_width(out + ch) > budget:
            break
        out += ch
    return out + "..."


def _build_border(widths: Sequence[int], left: str, mid: str, right: str) -> str:
    segments = ["─" * (w + 2) for w in widths]
    return f"{_TableColor.BRIGHT_CYAN}{left}" + mid.join(segments) + f"{right}{_TableColor.RESET}"


def _build_row(cells: Sequence[Tuple[str, int]], colors: Optional[Sequence[Optional[str]]] = None) -> str:
    colors = colors or [None] * len(cells)
    parts = []
    for (raw, width), color in zip(cells, colors):
        padded = _pad_display(raw, width)
        parts.append(f"{color}{padded}{_TableColor.RESET}" if color else padded)
    sep = f" {_TableColor.BRIGHT_CYAN}│{_TableColor.RESET} "
    return f"{_TableColor.BRIGHT_CYAN}│{_TableColor.RESET} " + sep.join(parts) + f" {_TableColor.BRIGHT_CYAN}│{_TableColor.RESET}"


def _wrap_display(text: str, width: int) -> List[str]:
    """Wrap narrow-terminal output by display cells, preserving all text."""
    lines = []
    current = ""
    for ch in text:
        if current and _display_width(current + ch) > width:
            lines.append(current)
            current = ""
        current += ch
    if current:
        lines.append(current)
    return lines


def format_stage_label(stage: str) -> str:
    """Return short <=9-char label for the Stage column."""
    return _STAGE_DISPLAY_LABELS.get((stage or "").strip().lower(), "-")


def _stage_color(stage: str) -> str:
    st = (stage or "").strip().lower()
    if st in ("rbod_fin2", "jbod_cto"):
        return f"{_TableColor.BOLD}{_TableColor.BRIGHT_CYAN}"
    if st in ("psu", "chassis_generic"):
        return _TableColor.BRIGHT_YELLOW
    return _TableColor.GRAY


def format_entries_table_colored(
    entries: Sequence,
    *,
    isatty_fn: Optional[Callable[[], bool]] = None,
    get_term_size_fn: Optional[Callable] = None,
    detect_stage_fn: Optional[Callable[[str], str]] = None,
) -> str:
    """Render a 6-column colored box-drawing table adapted to terminal width."""
    if not entries:
        return f"{_TableColor.BRIGHT_YELLOW}(Không tìm thấy mục nào khớp điều kiện){_TableColor.RESET}"

    check_tty = isatty_fn or sys.stdout.isatty
    get_size = get_term_size_fn or shutil.get_terminal_size

    def _get_stage(entry):
        st = getattr(entry, "stage", None)
        if st is not None:
            return st
        return detect_stage_fn(entry.name) if detect_stage_fn else "-"

    min_name_col = _display_width(_ENTRIES_COLUMNS[5][0])
    max_entry_name = max((_display_width(e.name) for e in entries), default=min_name_col)
    name_col_width = max(min_name_col, min(max_entry_name, 80))

    fixed_columns = list(_ENTRIES_COLUMNS[:5])
    fixed_columns[0] = ("STT", max(3, len(str(len(entries)))))
    fixed_cols_width = sum(w for _, w in fixed_columns) + 19
    name_title = _ENTRIES_COLUMNS[5][0]
    if check_tty():
        term_cols = get_size((140, 30)).columns
        available_width = max(2, term_cols - 1)
        avail_for_name = available_width - fixed_cols_width
        if avail_for_name < min_name_col:
            name_title = "Tên gói log"
            min_name_col = _display_width(name_title)
        if avail_for_name < min_name_col:
            lines = []
            for idx, entry in enumerate(entries, start=1):
                st_lbl = format_stage_label(_get_stage(entry))
                for text in (
                    f"{idx}. [{st_lbl} | {entry.test_result or '-'}] {entry.name}",
                    f"Bắt đầu: {entry.start_time_str}",
                    f"Kết thúc: {entry.end_time_str}",
                ):
                    lines.extend(_wrap_display(text, available_width))
                lines.append("")
            return "\n".join(lines).rstrip()
        name_col_width = min(name_col_width, avail_for_name)

    columns = fixed_columns + [(name_title, name_col_width)]
    widths = [w for _, w in columns]
    lines = [
        _build_border(widths, "┌", "┬", "┐"),
        _build_row([(title, w) for title, w in columns], colors=[_TableColor.BOLD] * len(columns)),
        _build_border(widths, "├", "┼", "┤"),
    ]

    for idx, entry in enumerate(entries, start=1):
        st_key = _get_stage(entry)
        st_raw = format_stage_label(st_key)
        st_col = _stage_color(st_key)

        res_upper = (getattr(entry, "test_result", "-") or "-").strip().upper()
        if res_upper == "PASS":
            res_raw, res_color = " PASS", f"{_TableColor.BOLD}{_TableColor.BRIGHT_GREEN}"
        elif res_upper == "FAIL":
            res_raw, res_color = " FAIL", f"{_TableColor.BOLD}{_TableColor.BRIGHT_RED}"
        elif res_upper == "RUN":
            res_raw, res_color = " RUN", f"{_TableColor.BOLD}{_TableColor.BRIGHT_YELLOW}"
        else:
            res_raw, res_color = "  -", _TableColor.GRAY

        name_color = (
            f"{_TableColor.BOLD}{_TableColor.BRIGHT_CYAN}"
            if entry.entry_type == "dir"
            else f"{_TableColor.BOLD}{_TableColor.WHITE}"
        )
        name_raw = _truncate_display(entry.name, name_col_width, keep_tail=True)
        start_str = getattr(entry, "start_time_str", "-")
        end_str = getattr(entry, "end_time_str", entry.mtime_str)

        lines.append(
            _build_row(
                [
                    (str(idx), widths[0]),
                    (st_raw, widths[1]),
                    (res_raw, widths[2]),
                    (start_str, widths[3]),
                    (end_str, widths[4]),
                    (name_raw, widths[5]),
                ],
                colors=[None, st_col, res_color, _TableColor.WHITE, _TableColor.BRIGHT_YELLOW, name_color],
            )
        )

    lines.append(_build_border(widths, "└", "┴", "┘"))
    return "\n".join(lines)


def format_entries_table(entries: Sequence, *, detect_stage_fn: Optional[Callable[[str], str]] = None) -> str:
    """Render a plain-text numbered entries table."""
    if not entries:
        return "(không có mục nào)"

    lines = [
        f"{'STT':<4} {'Công đoạn':<10} {'Kết quả':<7} {'Bắt đầu ghi log':<20} {'Kết thúc (Đẩy MES)':<20} {'Loại':<7} {'Tên'}"
    ]
    for idx, entry in enumerate(entries, start=1):
        kind = "Thư mục" if entry.entry_type == "dir" else "File"
        st_key = getattr(entry, "stage", None)
        if st_key is None:
            st_key = detect_stage_fn(entry.name) if detect_stage_fn else "-"
        st_lbl = format_stage_label(st_key)
        res = entry.test_result or "-"
        lines.append(
            f"{idx:<4} {st_lbl:<10} {res:<7} {entry.start_time_str:<20} {entry.end_time_str:<20} {kind:<7} {entry.name}"
        )
    return "\n".join(lines)


def print_batch_summary_table(results):
    """
    Print nicely formatted ANSI summary table of batch extraction results including Cycle Time.
    """
    title_text = "BẢNG TỔNG HỢP KẾT QUẢ TRÍCH XUẤT & CYCLE TIME".center(109)
    print(f"\n{Color.BRIGHT_CYAN}┌─────────────────────────────────────────────────────────────────────────────────────────────────────────────┐{Color.RESET}")
    print(f"{Color.BRIGHT_CYAN}│{Color.RESET}{Color.BOLD}{Color.WHITE}{title_text}{Color.RESET}{Color.BRIGHT_CYAN}│{Color.RESET}")
    print(f"{Color.BRIGHT_CYAN}├─────┬──────────────────┬────────────┬────────────┬─────────────┬────────────┬───────────────────────────────┤{Color.RESET}")
    print(
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'STT':<3}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Target SN':<16}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Dòng SP':<10}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Controller':<10}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Cycle Time':<11}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Trạng thái':<10}{Color.RESET} "
        f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{'Thư mục lưu':<29}{Color.RESET} {Color.BRIGHT_CYAN}│{Color.RESET}"
    )
    print(f"{Color.BRIGHT_CYAN}├─────┼──────────────────┼────────────┼────────────┼─────────────┼────────────┼───────────────────────────────┤{Color.RESET}")

    success_count = 0
    warn_count = 0
    fail_count = 0

    for idx, item in enumerate(results, 1):
        sn = str(item.get("sn", "UNKNOWN"))
        unit_type = str(item.get("unit_type", "-"))
        controller = str(item.get("controller", "-"))
        cycle_time = str(item.get("cycle_time", "N/A"))
        status = item.get("status", "FAIL")
        out_dir = str(item.get("out_dir", "-"))
        warnings = item.get("warnings", [])

        if len(out_dir) > 29:
            out_dir_disp = "..." + out_dir[-26:]
        else:
            out_dir_disp = out_dir.ljust(29)

        if status == "SUCCESS":
            success_count += 1
            if warnings:
                warn_count += 1
                status_disp = f"{Color.BRIGHT_YELLOW}{'WARN (OK)':<10}{Color.RESET}"
            else:
                status_disp = f"{Color.BRIGHT_GREEN}{'SUCCESS':<10}{Color.RESET}"
        else:
            fail_count += 1
            status_disp = f"{Color.BRIGHT_RED}{'FAIL':<10}{Color.RESET}"

        idx_disp = str(idx)[:3].ljust(3)
        sn_disp = sn[:16].ljust(16)
        unit_disp = unit_type[:10].ljust(10)
        ctrl_disp = controller[:10].ljust(10)
        ct_disp = cycle_time[:11].ljust(11)

        print(
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {idx_disp} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BOLD}{Color.WHITE}{sn_disp}{Color.RESET} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.MAGENTA}{unit_disp}{Color.RESET} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.YELLOW}{ctrl_disp}{Color.RESET} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.BRIGHT_CYAN}{ct_disp}{Color.RESET} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {status_disp} "
            f"{Color.BRIGHT_CYAN}│{Color.RESET} {Color.GRAY}{out_dir_disp}{Color.RESET} {Color.BRIGHT_CYAN}│{Color.RESET}"
        )

    print(f"{Color.BRIGHT_CYAN}└─────┴──────────────────┴────────────┴────────────┴─────────────┴────────────┴───────────────────────────────┘{Color.RESET}")
    warn_str = f" │ {Color.BRIGHT_YELLOW}Cảnh báo: {warn_count}{Color.RESET}" if warn_count > 0 else ""
    print(f"\n{Color.BOLD}Thống kê:{Color.RESET} Tổng số: {len(results)} │ {Color.BRIGHT_GREEN}Thành công: {success_count}{Color.RESET}{warn_str} │ {Color.BRIGHT_RED}Thất bại: {fail_count}{Color.RESET}\n")
