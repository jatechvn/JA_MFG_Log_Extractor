# -*- coding: utf-8 -*-
"""Reports browsing, safe file reading, Explorer launcher, and Golden Sample diff handlers."""

import hashlib
import os
from pathlib import Path
from typing import Any, Dict, List

from .log_io import get_default_reports_dir, to_long_path
from .reporting import compare_with_golden_sample_structured
from .smart_actions import open_output_target

_READABLE_EXTS = {".txt", ".md", ".csv", ".log", ".json"}
_MAX_READ_BYTES = 5 * 1024 * 1024


def _assert_inside(base_dir: Path, target: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_target = target.resolve()
    if resolved_target == resolved_base:
        return resolved_target
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise PermissionError("Truy cập đường dẫn ngoài thư mục báo cáo không được phép.") from exc
    return resolved_target


def _resolve_reports_root(query_params: Dict[str, List[str]], lan_mode: bool) -> Path:
    default_root = Path(get_default_reports_dir())
    custom = (query_params.get("base_dir") or [""])[0].strip()
    if not custom:
        return default_root
    if lan_mode:
        raise PermissionError("Không được đổi thư mục gốc báo cáo trong chế độ --lan.")
    cand = Path(custom)
    if not cand.is_dir():
        raise FileNotFoundError(f"Thư mục báo cáo không tồn tại: {custom}")
    return cand


def handle_list_reports(query_params: Dict[str, List[str]], lan_mode: bool = False) -> Dict[str, Any]:
    root = _resolve_reports_root(query_params, lan_mode)
    search = (query_params.get("q") or [""])[0].strip().lower()

    if not root.exists():
        return {"base_dir": str(root), "folders": [], "root_files": []}

    folders = []
    root_files = []
    with os.scandir(to_long_path(root)) as it:
        for entry in it:
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if search and search not in entry.name.lower():
                    continue
                files = []
                latest_mtime = 0.0
                try:
                    with os.scandir(entry.path) as sub_it:
                        for sub in sub_it:
                            if not sub.is_file():
                                continue
                            st = sub.stat()
                            latest_mtime = max(latest_mtime, st.st_mtime)
                            files.append({
                                "name": sub.name,
                                "size": st.st_size,
                                "mtime": st.st_mtime,
                                "ext": os.path.splitext(sub.name)[1].lower(),
                            })
                except OSError:
                    continue
                files.sort(key=lambda f: f["name"].lower())
                if not latest_mtime:
                    try:
                        latest_mtime = entry.stat().st_mtime
                    except OSError:
                        latest_mtime = 0.0
                folders.append({
                    "name": entry.name,
                    "path": str(root / entry.name),
                    "file_count": len(files),
                    "mtime": latest_mtime,
                    "files": files,
                })
            elif entry.is_file():
                ext = os.path.splitext(entry.name)[1].lower()
                if ext in _READABLE_EXTS:
                    if search and search not in entry.name.lower():
                        continue
                    st = entry.stat()
                    root_files.append({
                        "name": entry.name,
                        "size": st.st_size,
                        "mtime": st.st_mtime,
                        "ext": ext,
                    })

    folders.sort(key=lambda f: f["mtime"], reverse=True)
    root_files.sort(key=lambda f: f["name"].lower())
    return {
        "base_dir": str(root),
        "folders": folders,
        "root_files": root_files,
    }


def handle_read_report(query_params: Dict[str, List[str]], lan_mode: bool = False) -> Dict[str, Any]:
    root = _resolve_reports_root(query_params, lan_mode)
    folder = (query_params.get("folder") or [""])[0].strip()
    filename = (query_params.get("file") or [""])[0].strip()
    if not filename:
        raise ValueError("Thiếu tên file báo cáo cần đọc.")

    # Reject obvious traversal components before resolving
    if ".." in Path(folder).parts or ".." in Path(filename).parts or os.path.isabs(filename):
        raise PermissionError("Tên file hoặc thư mục không hợp lệ.")

    target = (root / folder / filename) if folder else (root / filename)
    resolved = _assert_inside(root, target)
    if not resolved.is_file():
        raise FileNotFoundError(f"Không tìm thấy file báo cáo: {filename}")

    ext = resolved.suffix.lower()
    if ext not in _READABLE_EXTS:
        raise PermissionError(f"Định dạng file '{ext}' không được phép xem trước.")

    data = resolved.read_bytes()
    truncated = len(data) > _MAX_READ_BYTES
    if truncated:
        data_view = data[:_MAX_READ_BYTES]
    else:
        data_view = data
    sha256 = hashlib.sha256(data).hexdigest()
    text = data_view.decode("utf-8", errors="replace")
    return {
        "folder": folder,
        "file": filename,
        "path": str(resolved),
        "size": len(data),
        "lines": len(text.splitlines()),
        "sha256": sha256,
        "truncated": truncated,
        "content": text,
    }


def handle_open_explorer(body: Dict[str, Any], lan_mode: bool) -> Dict[str, Any]:
    if lan_mode:
        raise PermissionError("Mở Windows Explorer bị tắt trong chế độ --lan.")
    raw_path = str(body.get("path", "") or "").strip()
    if not raw_path:
        raw_path = get_default_reports_dir()
    p = Path(raw_path)
    if not p.exists():
        raise FileNotFoundError(f"Đường dẫn không tồn tại: {raw_path}")
    ok = open_output_target(p, select_file=p.is_file())
    return {"ok": bool(ok), "path": str(p)}


def handle_verify_sample(body: Dict[str, Any], lan_mode: bool = False) -> Dict[str, Any]:
    gen_dir = str(body.get("generated_dir", "") or "").strip()
    sample_dir = str(body.get("sample_dir", "") or "").strip()
    if not gen_dir or not sample_dir:
        raise ValueError("Vui lòng nhập đầy đủ thư mục báo cáo và thư mục mẫu (sample).")
    if lan_mode:
        root = Path(get_default_reports_dir())
        _assert_inside(root, Path(gen_dir))
        _assert_inside(root, Path(sample_dir))
    return compare_with_golden_sample_structured(gen_dir, sample_dir)
