# -*- coding: utf-8 -*-
"""Business logic thuần: mô hình hoá kết quả tìm log, bảng 5 cột chống vỡ và xử lý lựa chọn của người dùng.

Không phụ thuộc paramiko/SSH -> dễ test độc lập.
"""
import json
import os
import re
import shutil
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple, Union

from .log_table_format import (
    _ENTRIES_COLUMNS,
    _STAGE_DISPLAY_LABELS,
    _TableColor,
    _build_border,
    _build_row,
    _display_width,
    _pad_display,
    _stage_color,
    _truncate_display,
    _wrap_display,
    format_entries_table as _format_entries_table_impl,
    format_entries_table_colored as _format_entries_table_colored_impl,
    format_stage_label,
)


_START_TS_IN_NAME_RE = re.compile(r"(?:^|[_-])(20\d{6})[-_](\d{6})(?:\.[A-Za-z0-9]+)?$")
DEFAULT_PRIMARY_STAGES: Tuple[str, ...] = ("rbod_fin2", "jbod_cto")

_STAGE_ALIASES = {
    "fin2": "rbod_fin2",
    "cto": "jbod_cto",
    "fin1": "rbod_fin1",
    "bft": "rbod_bft",
    "fqa": "rbod_fqa",
    "psu_test": "psu",
    "generic": "chassis_generic",
}

_ARCHIVE_SUFFIXES = (".tar.gz", ".tar.xz", ".tgz", ".txz", ".zip", ".tar")

_META_FAIL_RE = re.compile(r"FAIL_CODE:|TEST_STATUS:\s*(?:ERROR|STOPPED|FAIL)")
_META_PASS_RE = re.compile(r"TEST_STATUS:\s*COMPLETED")
_META_RUN_RE = re.compile(r"TEST_STATUS:\s*RUNNING")
_LOG_FAIL_RE = re.compile(r"Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL")
_LOG_PASS_RE = re.compile(r"Script .* passed|updated test PASS successfully|FIS .PUT. PASS")


def extract_start_time_from_name(name: str) -> Optional[str]:
    """Trích xuất chuỗi thời gian bắt đầu 'YYYY-MM-DD HH:MM:SS' từ hậu tố tên gói log
    (ví dụ: '..._20261007-134726' -> '2026-10-07 13:47:26').
    """
    if not name:
        return None
    m = _START_TS_IN_NAME_RE.search(name.strip())
    if not m:
        return None
    d_part, t_part = m.group(1), m.group(2)
    try:
        dt = datetime.strptime(f"{d_part}{t_part}", "%Y%m%d%H%M%S")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def extract_start_epoch_from_name(name: str) -> Optional[float]:
    """Trích xuất epoch thời gian bắt đầu từ tên gói log nếu có."""
    if not name:
        return None
    m = _START_TS_IN_NAME_RE.search(name.strip())
    if not m:
        return None
    d_part, t_part = m.group(1), m.group(2)
    try:
        dt = datetime.strptime(f"{d_part}{t_part}", "%Y%m%d%H%M%S")
        return dt.timestamp()
    except (ValueError, OSError):
        return None


def detect_log_stage(name: str) -> str:
    """Phân loại công đoạn test từ tên thư mục hoặc file archive log."""
    if not name:
        return "other"
    low = name.strip().lower()
    for suf in _ARCHIVE_SUFFIXES:
        if low.endswith(suf):
            low = low[: -len(suf)]
            break
    for token in (
        "rbod_fin2",
        "jbod_cto",
        "rbod_fin1",
        "rbod_bft",
        "rbod_fqa",
        "jbod_bft",
        "jbod_fin2",
        "jbod_fin1",
        "chassis_generic",
    ):
        if token in low:
            return token
    if low.startswith(("psu_test", "psu_")):
        return "psu"
    return "other"


def normalize_stage_filter(raw_stages: Optional[Union[str, Sequence[str]]]) -> Optional[Tuple[str, ...]]:
    """Chuẩn hóa danh sách công đoạn lọc; trả về None nếu không giới hạn ('all'/'*')."""
    if raw_stages is None:
        return None
    if isinstance(raw_stages, str):
        parts = re.split(r"[,;]+", raw_stages)
    else:
        parts = list(raw_stages)
    result: List[str] = []
    seen = set()
    for item in parts:
        tok = str(item or "").strip().lower()
        if not tok:
            continue
        if tok in ("all", "*"):
            return None
        tok = _STAGE_ALIASES.get(tok, tok)
        if tok not in seen:
            seen.add(tok)
            result.append(tok)
    return tuple(result) if result else None


def normalize_status_filter(raw_status: Optional[str]) -> Optional[str]:
    """Chuẩn hóa bộ lọc trạng thái ('PASS'/'FAIL'/'RUN'); trả về None nếu 'all'/'*'."""
    if raw_status is None:
        return None
    cleaned = str(raw_status).strip().lower()
    if not cleaned or cleaned in ("all", "*"):
        return None
    if cleaned in ("p", "pass"):
        return "PASS"
    if cleaned in ("f", "fail"):
        return "FAIL"
    if cleaned in ("run", "running"):
        return "RUN"
    raise ValueError(f"Trạng thái lọc không hợp lệ: '{raw_status}' (hỗ trợ: pass, fail, run, all).")


def inspect_zip_test_result(zip_path) -> str:
    """Đọc chỉ đọc metadata/tail log bên trong file .zip cục bộ để nhận diện PASS/FAIL/RUN."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            meta_member = next(
                (n for n in names if n == "ctp_log_metadata.yaml" or n.endswith("/ctp_log_metadata.yaml")),
                None,
            )
            res = "-"
            if meta_member:
                raw_meta = zf.read(meta_member).decode("utf-8", errors="ignore")
                if _META_FAIL_RE.search(raw_meta):
                    res = "FAIL"
                elif _META_PASS_RE.search(raw_meta):
                    res = "PASS"
                elif _META_RUN_RE.search(raw_meta):
                    res = "RUN"

            if res in ("-", "RUN"):
                base_name = str(zip_path).replace("\\", "/").rsplit("/", 1)[-1]
                stem = base_name[:-4] if base_name.lower().endswith(".zip") else base_name
                log_candidates = (f"{stem}/{stem}.log", f"{stem}.log")
                log_member = next((n for n in names if n in log_candidates), None)
                if log_member is None:
                    log_member = next(
                        (n for n in names if n.lower().endswith(f"/{stem.lower()}.log") or n.lower() == f"{stem.lower()}.log"),
                        None,
                    )
                if log_member:
                    with zf.open(log_member, "r") as stream:
                        tail_buf = b""
                        while True:
                            chunk = stream.read(65536)
                            if not chunk:
                                break
                            tail_buf = (tail_buf + chunk)[-262144:]
                    tail_txt = tail_buf.decode("utf-8", errors="ignore")
                    if _LOG_FAIL_RE.search(tail_txt):
                        res = "FAIL"
                    elif _LOG_PASS_RE.search(tail_txt):
                        res = "PASS"
            return res
    except Exception:
        return "-"


@dataclass(frozen=True)
class RemoteLogEntry:
    """Một thư mục (hoặc file rời) log trên máy đích khớp với SN cần tìm.

    - mtime_epoch: Thời điểm kết thúc ghi log / đẩy lên MES (lấy từ mtime mới nhất của
      file .log / ctp_log_metadata.yaml / mesdetails.log bên trong gói log).
    - start_time_epoch: Thời điểm bắt đầu ghi log (nếu có; tự động trích xuất từ tên
      gói log _YYYYMMDD-HHMMSS nếu không truyền).
    - test_result: Kết quả test ('PASS', 'FAIL', 'RUN', hoặc '-').
    """

    name: str
    remote_path: str
    mtime_epoch: float
    entry_type: str  # "dir" hoặc "file"
    test_result: str = "-"
    start_time_epoch: Optional[float] = None

    @property
    def mtime_str(self) -> str:
        """Chuỗi thời gian kết thúc ghi log (đẩy lên MES)."""
        return datetime.fromtimestamp(self.mtime_epoch).strftime("%Y-%m-%d %H:%M:%S")

    @property
    def end_time_str(self) -> str:
        """Chuỗi thời gian kết thúc ghi log (đẩy lên MES)."""
        return self.mtime_str

    @property
    def start_time_str(self) -> str:
        """Chuỗi thời gian bắt đầu ghi log (ưu tiên start_time_epoch -> hậu tố tên gói -> mtime_str)."""
        if self.start_time_epoch is not None and self.start_time_epoch > 0:
            return datetime.fromtimestamp(self.start_time_epoch).strftime("%Y-%m-%d %H:%M:%S")
        from_name = extract_start_time_from_name(self.name)
        if from_name:
            return from_name
        return self.mtime_str

    @property
    def stage(self) -> str:
        """Công đoạn test được nhận diện từ tên gói log."""
        return detect_log_stage(self.name)


def entry_matches_stages(entry: RemoteLogEntry, allowed_stages: Optional[Sequence[str]]) -> bool:
    """Kiểm tra gói log có thuộc danh sách công đoạn cho phép hay không."""
    if not allowed_stages:
        return True
    entry_stage = entry.stage
    name_low = (entry.name or "").lower()
    return entry_stage in allowed_stages or any(st in name_low for st in allowed_stages)


@dataclass(frozen=True)
class FilteredLogResult:
    """Kết quả lọc thông minh kèm thông tin fallback và danh sách đầy đủ trước khi lọc."""

    entries: List[RemoteLogEntry]
    all_time_entries: List[RemoteLogEntry]
    applied_stages: Optional[Tuple[str, ...]]
    applied_status: Optional[str]
    used_fallback: bool = False
    fallback_reason: str = ""


_BASE36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _int_to_base_str(value: int, alphabet: str, width: int) -> str:
    base = len(alphabet)
    if value == 0:
        out = alphabet[0]
    else:
        chars: List[str] = []
        n = value
        while n > 0:
            n, rem = divmod(n, base)
            chars.append(alphabet[rem])
        out = "".join(reversed(chars))
    if len(out) < width:
        out = alphabet[0] * (width - len(out)) + out
    return out


def _str_to_base_int(text: str, alphabet: str) -> int:
    base = len(alphabet)
    val = 0
    for ch in text:
        val = val * base + alphabet.index(ch)
    return val


def _expand_sn_range(left: str, right: str, max_count: int = 200) -> List[str]:
    """Mở rộng dải SN theo hệ đếm tự nhận diện: Decimal, Hex, Alpha (A-Z), hoặc Base-36."""
    left = left.strip(' "\'\t\r\n')
    right = right.strip(' "\'\t\r\n')
    if not left or not right:
        raise ValueError(f"Dải SN không hợp lệ: '{left} ~ {right}'")
    if left.upper() == right.upper():
        return [left]

    if len(right) < len(left):
        if right.isdigit():
            m = re.search(r"(\d+)$", left)
            if m and len(right) <= len(m.group(1)):
                padded = right.zfill(len(m.group(1)))
                right = left[: len(left) - len(padded)] + padded
            else:
                right = left[: -len(right)] + right
        else:
            right = left[: -len(right)] + right

    if len(left) != len(right):
        raise ValueError(f"Dải SN không cùng độ dài/tiền tố: '{left} ~ {right}'")

    prefix_len = 0
    for ch_l, ch_r in zip(left, right):
        if ch_l.upper() == ch_r.upper():
            prefix_len += 1
        else:
            break

    prefix = left[:prefix_len]
    s_start = left[prefix_len:]
    s_end = right[prefix_len:]
    width = len(s_start)

    if re.fullmatch(r"[0-9]+", s_start) and re.fullmatch(r"[0-9]+", s_end):
        a, b = int(s_start, 10), int(s_end, 10)
        if a > b:
            a, b = b, a
        if (b - a + 1) > max_count:
            raise ValueError(f"Dải SN '{left} ~ {right}' vượt giới hạn tối đa ({max_count} SN).")
        return [f"{prefix}{v:0{width}d}" for v in range(a, b + 1)]

    if re.fullmatch(r"[0-9A-Fa-f]+", s_start) and re.fullmatch(r"[0-9A-Fa-f]+", s_end):
        a, b = int(s_start, 16), int(s_end, 16)
        if a > b:
            a, b = b, a
        if (b - a + 1) > max_count:
            raise ValueError(f"Dải SN '{left} ~ {right}' vượt giới hạn tối đa ({max_count} SN).")
        fmt_lower = s_start.islower() and s_end.islower()
        fmt = f"0{width}x" if fmt_lower else f"0{width}X"
        return [f"{prefix}{format(v, fmt)}" for v in range(a, b + 1)]

    if re.fullmatch(r"[A-Za-z]+", s_start) and re.fullmatch(r"[A-Za-z]+", s_end):
        alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        a, b = _str_to_base_int(s_start.upper(), alpha), _str_to_base_int(s_end.upper(), alpha)
        if a > b:
            a, b = b, a
        if (b - a + 1) > max_count:
            raise ValueError(f"Dải SN '{left} ~ {right}' vượt giới hạn tối đa ({max_count} SN).")
        return [f"{prefix}{_int_to_base_str(v, alpha, width)}" for v in range(a, b + 1)]

    if re.fullmatch(r"[0-9A-Za-z]+", s_start) and re.fullmatch(r"[0-9A-Za-z]+", s_end):
        a, b = _str_to_base_int(s_start.upper(), _BASE36_ALPHABET), _str_to_base_int(s_end.upper(), _BASE36_ALPHABET)
        if a > b:
            a, b = b, a
        if (b - a + 1) > max_count:
            raise ValueError(f"Dải SN '{left} ~ {right}' vượt giới hạn tối đa ({max_count} SN).")
        return [f"{prefix}{_int_to_base_str(v, _BASE36_ALPHABET, width)}" for v in range(a, b + 1)]

    raise ValueError(f"Không thể mở rộng dải SN: '{left} ~ {right}'")


def parse_sn_list(raw_sn: str) -> List[str]:
    """Tách chuỗi nhập nhiều Serial Number (ngăn cách bởi dấu phẩy, chấm phẩy, xuống dòng,
    hoặc khoảng trắng) và mở rộng dải SN ('~', '..', hoặc ' - '). Giữ nguyên dấu '-' nội bộ.
    """
    if not raw_sn:
        return []
    norm = re.sub(r"\s*(?:~|\.\.)\s*", "~", raw_sn)
    norm = re.sub(r"\s+-\s+", "~", norm)
    tokens = re.split(r"[,;\r\n\s]+", norm)
    result: List[str] = []
    seen = set()
    for tok in tokens:
        cleaned = tok.strip(' "\'\t\r\n')
        if not cleaned:
            continue
        if "~" in cleaned:
            parts = cleaned.split("~", 1)
            if "~" in parts[1]:
                raise ValueError(f"Dải SN không hợp lệ: '{cleaned}'")
            for expanded in _expand_sn_range(parts[0], parts[1]):
                if expanded and expanded not in seen:
                    seen.add(expanded)
                    result.append(expanded)
        elif cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def sort_entries_by_time_desc(entries: List[RemoteLogEntry]) -> List[RemoteLogEntry]:
    """Log mới nhất lên đầu để người dùng dễ chọn."""
    return sorted(entries, key=lambda e: e.mtime_epoch, reverse=True)


def filter_entries(
    entries: List[RemoteLogEntry],
    max_days: Optional[float] = None,
    latest_n: Optional[int] = None,
    now_epoch: Optional[float] = None,
    stages: Optional[Union[str, Sequence[str]]] = None,
    status_filter: Optional[str] = None,
) -> List[RemoteLogEntry]:
    """Sắp xếp log mới nhất lên đầu, lọc theo số ngày gần nhất (--days),
    công đoạn (--stage), trạng thái (--status) và giới hạn số bản ghi mới nhất (--latest N).
    """
    sorted_list = sort_entries_by_time_desc(entries)
    if max_days is not None and max_days > 0:
        ref_now = now_epoch if now_epoch is not None else time.time()
        cutoff = ref_now - (max_days * 86400.0)
        sorted_list = [e for e in sorted_list if e.mtime_epoch >= cutoff]
    norm_stages = normalize_stage_filter(stages)
    if norm_stages is not None:
        sorted_list = [e for e in sorted_list if entry_matches_stages(e, norm_stages)]
    norm_status = normalize_status_filter(status_filter)
    if norm_status is not None:
        sorted_list = [e for e in sorted_list if (e.test_result or "-").strip().upper() == norm_status]
    if latest_n is not None and latest_n > 0:
        sorted_list = sorted_list[:latest_n]
    return sorted_list


def apply_smart_log_filter(
    entries: List[RemoteLogEntry],
    max_days: Optional[float] = None,
    latest_n: Optional[int] = None,
    stages: Optional[Union[str, Sequence[str]]] = None,
    status_filter: Optional[str] = None,
    fallback_if_no_match: bool = True,
    allow_status_fallback: bool = True,
    now_epoch: Optional[float] = None,
) -> FilteredLogResult:
    """Áp dụng bộ lọc mặc định theo công đoạn và trạng thái kèm fallback an toàn 2 tầng:
    - Ưu tiên 1: khớp cả công đoạn và trạng thái.
    - Fallback tầng 1: giữ trạng thái, nới lỏng công đoạn (vd: psu_test, chassis_generic, rbod_bft).
    - Fallback tầng 2: chỉ khi allow_status_fallback=True mới nới lỏng cả trạng thái (chế độ tương tác / list-only).
    """
    base_entries = filter_entries(entries, max_days=max_days, latest_n=None, now_epoch=now_epoch)
    norm_stages = normalize_stage_filter(stages)
    norm_status = normalize_status_filter(status_filter)
    if not base_entries:
        return FilteredLogResult([], [], norm_stages, norm_status, False, "")

    strict = filter_entries(base_entries, stages=norm_stages, status_filter=norm_status, latest_n=None)
    if strict:
        final = strict[:latest_n] if (latest_n is not None and latest_n > 0) else strict
        return FilteredLogResult(final, base_entries, norm_stages, norm_status, False, "")

    if not fallback_if_no_match:
        return FilteredLogResult([], base_entries, norm_stages, norm_status, False, "")

    if norm_stages is not None:
        status_only = filter_entries(base_entries, stages=None, status_filter=norm_status, latest_n=None)
        if status_only:
            final = status_only[:latest_n] if (latest_n is not None and latest_n > 0) else status_only
            reason = (
                f"Không có gói {norm_status or 'phù hợp'} thuộc {', '.join(norm_stages)}; "
                f"đang fallback sang công đoạn khác."
            )
            return FilteredLogResult(final, base_entries, norm_stages, norm_status, True, reason)

    if allow_status_fallback:
        final = base_entries[:latest_n] if (latest_n is not None and latest_n > 0) else base_entries
        stage_desc = "/".join(norm_stages) if norm_stages else "tất cả công đoạn"
        status_desc = norm_status or "ALL"
        reason = (
            f"Không có gói khớp bộ lọc mặc định ({stage_desc} + {status_desc}); "
            f"đang hiển thị toàn bộ gói log tìm được."
        )
        return FilteredLogResult(final, base_entries, norm_stages, norm_status, True, reason)

    return FilteredLogResult([], base_entries, norm_stages, norm_status, False, "")


def format_entries_table_colored(entries: Sequence[RemoteLogEntry]) -> str:
    """Trả về bảng box-drawing 6 cột có tô màu Công đoạn, PASS/FAIL và thời gian."""
    return _format_entries_table_colored_impl(
        entries,
        isatty_fn=sys.stdout.isatty,
        get_term_size_fn=shutil.get_terminal_size,
        detect_stage_fn=detect_log_stage,
    )


def format_entries_table(entries: List[RemoteLogEntry]) -> str:
    """Trả về bảng liệt kê có đánh số (văn bản thuần)."""
    return _format_entries_table_impl(entries, detect_stage_fn=detect_log_stage)


def _infer_result_from_filename(name: str) -> str:
    upper = (name or "").upper()
    if re.search(r"(?:^|[_\-\.])PASS(?:$|[_\-\.])", upper):
        return "PASS"
    if re.search(r"(?:^|[_\-\.])FAIL(?:$|[_\-\.])", upper):
        return "FAIL"
    return "-"


def inspect_local_log_test_result(log_path: str) -> str:
    """Đọc nhanh trạng thái PASS/FAIL/RUN của gói log cục bộ (thư mục hoặc .zip)."""
    if not log_path:
        return "-"
    norm_path = str(log_path)
    base_name = os.path.basename(norm_path.rstrip("\\/"))
    if os.path.isfile(norm_path) and base_name.lower().endswith(".zip"):
        res = inspect_zip_test_result(norm_path)
        return res if res != "-" else _infer_result_from_filename(base_name)

    if os.path.isdir(norm_path):
        res = "-"
        meta_path = os.path.join(norm_path, "ctp_log_metadata.yaml")
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8", errors="ignore") as f:
                    raw_meta = f.read(65536)
                if _META_FAIL_RE.search(raw_meta):
                    res = "FAIL"
                elif _META_PASS_RE.search(raw_meta):
                    res = "PASS"
                elif _META_RUN_RE.search(raw_meta):
                    res = "RUN"
            except OSError:
                pass

        if res in ("-", "RUN"):
            log_path_cand = os.path.join(norm_path, f"{base_name}.log")
            if os.path.isfile(log_path_cand):
                try:
                    with open(log_path_cand, "rb") as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - 262144), os.SEEK_SET)
                        tail_txt = f.read(262144).decode("utf-8", errors="ignore")
                    if _LOG_FAIL_RE.search(tail_txt):
                        res = "FAIL"
                    elif _LOG_PASS_RE.search(tail_txt):
                        res = "PASS"
                except OSError:
                    pass

        if res == "-":
            rj_candidates = [
                os.path.join(norm_path, "results.json"),
                os.path.join(norm_path, "latest", "results.json"),
            ]
            try:
                for child in sorted(os.listdir(norm_path)):
                    if child.startswith("job-"):
                        rj_candidates.append(os.path.join(norm_path, child, "results.json"))
                        break
            except OSError:
                pass
            for rj_path in rj_candidates:
                if os.path.isfile(rj_path):
                    try:
                        with open(rj_path, "r", encoding="utf-8", errors="ignore") as f:
                            data = json.load(f)
                        if isinstance(data, dict):
                            fails = int(data.get("failures", 0) or 0) + int(data.get("errors", 0) or 0)
                            passes = int(data.get("pass", 0) or 0)
                            if fails > 0:
                                res = "FAIL"
                            elif passes > 0:
                                res = "PASS"
                            break
                    except (OSError, ValueError, TypeError):
                        pass

        return res if res != "-" else _infer_result_from_filename(base_name)

    return _infer_result_from_filename(base_name)


def get_local_log_timestamp(log_path: str) -> float:
    """Ưu tiên thời điểm chạy từ tên gói (_YYYYMMDD-HHMMSS); fallback mtime file/thư mục."""
    base_name = os.path.basename(str(log_path).rstrip("\\/"))
    from_name = extract_start_epoch_from_name(base_name)
    if from_name is not None and from_name > 0:
        return from_name
    try:
        return float(os.path.getmtime(log_path))
    except OSError:
        return 0.0


def select_best_local_batch_items(
    raw_items: Sequence[Tuple[str, str, str]],
    stages: Optional[Union[str, Sequence[str]]] = None,
    status_filter: Optional[str] = None,
    all_logs: bool = False,
    fallback_if_no_match: bool = True,
) -> Tuple[List[Tuple[str, str, str]], List[Dict[str, str]]]:
    """Lọc & khử trùng theo SN cho danh sách batch cục bộ (--batch-dir).

    - Giữ nguyên toàn bộ SN khi một gói có nhiều SN (2 IOM, 2 PSU, 5 Fan).
    - Với cùng một SN xuất hiện ở nhiều thư mục/file .zip: chọn đúng 1 bản PASS mới nhất
      thuộc công đoạn ưu tiên (mặc định rbod_fin2/jbod_cto); fallback sang công đoạn khác
      nếu vẫn còn PASS; với fixture test cục bộ không có metadata ('-'), vẫn giữ bản mới nhất.
    - Trả về (selected_items, skipped_info).
    """
    if all_logs or not raw_items:
        return list(raw_items), []

    norm_stages = normalize_stage_filter(stages)
    norm_status = normalize_status_filter(status_filter)

    groups: Dict[str, List[Tuple[int, Tuple[str, str, str], RemoteLogEntry]]] = {}
    group_order: List[str] = []
    for idx, item in enumerate(raw_items):
        log_path, target_sn, _ = item
        sn_key = (target_sn or f"__NO_SN_{idx}").strip().upper()
        base_name = os.path.basename(str(log_path).rstrip("\\/"))
        entry = RemoteLogEntry(
            name=base_name,
            remote_path=str(log_path),
            mtime_epoch=get_local_log_timestamp(str(log_path)),
            entry_type="file" if os.path.isfile(str(log_path)) else "dir",
            test_result=inspect_local_log_test_result(str(log_path)),
        )
        if sn_key not in groups:
            groups[sn_key] = []
            group_order.append(sn_key)
        groups[sn_key].append((idx, item, entry))

    selected_pairs: List[Tuple[int, Tuple[str, str, str]]] = []
    skipped: List[Dict[str, str]] = []

    for sn_key in group_order:
        group_rows = groups[sn_key]
        entries = [e for _, _, e in group_rows]
        entry_map = {e.remote_path: (idx, item, e) for idx, item, e in group_rows}

        res = apply_smart_log_filter(
            entries,
            latest_n=1,
            stages=norm_stages,
            status_filter=norm_status,
            fallback_if_no_match=fallback_if_no_match,
            allow_status_fallback=False,
        )
        chosen_entry = res.entries[0] if res.entries else None

        # Safety net for unpacked synthetic/legacy local fixtures without metadata ('-')
        if chosen_entry is None and norm_status == "PASS" and fallback_if_no_match:
            unknowns = [e for e in entries if (e.test_result or "-").strip().upper() == "-"]
            if unknowns:
                unknowns_sorted = sort_entries_by_time_desc(unknowns)
                if norm_stages is not None:
                    stage_matched = [e for e in unknowns_sorted if entry_matches_stages(e, norm_stages)]
                    chosen_entry = stage_matched[0] if stage_matched else unknowns_sorted[0]
                else:
                    chosen_entry = unknowns_sorted[0]

        chosen_path = chosen_entry.remote_path if chosen_entry is not None else None
        for idx, item, entry in group_rows:
            if chosen_path is not None and entry.remote_path == chosen_path:
                selected_pairs.append((idx, item))
                continue
            status_up = (entry.test_result or "-").strip().upper()
            if norm_status is not None and status_up not in (norm_status, "-"):
                reason = f"{status_up} (không phải {norm_status})"
            elif norm_stages is not None and not entry_matches_stages(entry, norm_stages):
                reason = f"Khác công đoạn ({format_stage_label(entry.stage)})"
            else:
                reason = "Cũ hơn / trùng SN"
            skipped.append({
                "sn": item[1],
                "path": item[0],
                "stage": format_stage_label(entry.stage),
                "status": status_up,
                "reason": reason,
            })

    selected_pairs.sort(key=lambda pair: pair[0])
    return [item for _, item in selected_pairs], skipped


def parse_selection(raw_input: str, entries: List[RemoteLogEntry]) -> List[RemoteLogEntry]:
    """Phân giải chuỗi người dùng nhập ("all"/"a", "latest"/"l", "pass"/"p", "fail"/"f",
    "1", "1,3,4", "1-3, 5") thành danh sách entry đã chọn (không trùng lặp, giữ đúng thứ tự chọn).
    """
    cleaned = raw_input.strip().lower()
    if not entries or not cleaned:
        return []
    if cleaned in ("all", "a", "*"):
        return list(entries)
    if cleaned in ("l", "latest"):
        return [entries[0]]
    if cleaned in ("p", "pass"):
        return [e for e in entries if e.test_result.upper() == "PASS"]
    if cleaned in ("f", "fail"):
        return [e for e in entries if e.test_result.upper() == "FAIL"]

    selected: List[RemoteLogEntry] = []
    seen_indices = set()
    for token in cleaned.split(","):
        token = token.strip()
        if not token:
            continue
        if token in ("p", "pass"):
            for idx, entry in enumerate(entries, start=1):
                if entry.test_result.upper() == "PASS" and idx not in seen_indices:
                    seen_indices.add(idx)
                    selected.append(entry)
            continue
        if token in ("f", "fail"):
            for idx, entry in enumerate(entries, start=1):
                if entry.test_result.upper() == "FAIL" and idx not in seen_indices:
                    seen_indices.add(idx)
                    selected.append(entry)
            continue
        if "-" in token:
            parts = token.split("-", 1)
            left, right = parts[0].strip(), parts[1].strip()
            if left.isdigit() and right.isdigit():
                start_idx, end_idx = int(left), int(right)
                if start_idx > end_idx:
                    start_idx, end_idx = end_idx, start_idx
                for idx in range(start_idx, end_idx + 1):
                    if 1 <= idx <= len(entries) and idx not in seen_indices:
                        seen_indices.add(idx)
                        selected.append(entries[idx - 1])
            continue
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(entries) and index not in seen_indices:
                seen_indices.add(index)
                selected.append(entries[index - 1])
    return selected
