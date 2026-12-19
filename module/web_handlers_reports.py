# -*- coding: utf-8 -*-
"""Reports browsing, safe file reading, Explorer launcher, and Golden Sample diff handlers."""

import hashlib
import io
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .log_io import from_long_path, get_default_reports_dir, to_long_path
from .reporting import compare_with_golden_sample_structured
from .smart_actions import open_output_target

_READABLE_EXTS = {".txt", ".md", ".csv", ".log", ".json"}
_MAX_READ_BYTES = 5 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 100 * 1024 * 1024
_MAX_BATCH_FOLDERS = 200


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
                            if sub.name.startswith(".") or not sub.is_file():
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

    # Reject obvious traversal and hidden dotfile/dotdir components before resolving
    folder_parts = Path(folder).parts if folder else ()
    file_parts = Path(filename).parts
    if ".." in folder_parts or ".." in file_parts or os.path.isabs(filename):
        raise PermissionError("Tên file hoặc thư mục không hợp lệ.")
    if any(p.startswith(".") for p in folder_parts) or any(p.startswith(".") for p in file_parts):
        raise PermissionError("Không được phép đọc file hoặc thư mục ẩn.")

    target = (root / folder / filename) if folder else (root / filename)
    resolved = _assert_inside(root, target)
    rel_parts = resolved.relative_to(root.resolve()).parts
    if any(part.startswith(".") for part in rel_parts):
        raise PermissionError("Không được phép đọc file hoặc thư mục ẩn.")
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


def _sanitize_download_name(name: str, fallback: str = "reports") -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "").strip()).strip("._")
    if not clean:
        return fallback
    return clean[:120]


def _collect_safe_folder_files(root: Path, folder: str) -> Tuple[str, List[Tuple[str, Path]]]:
    raw_folder = (folder or "").strip()
    if not raw_folder:
        raise PermissionError("Thiếu tên thư mục báo cáo cần tải.")
    folder_parts = Path(raw_folder).parts
    if ".." in folder_parts or os.path.isabs(raw_folder) or any(p.startswith(".") for p in folder_parts):
        raise PermissionError("Tên thư mục báo cáo không hợp lệ hoặc bị ẩn.")

    resolved_root = root.resolve()
    resolved_folder = _assert_inside(resolved_root, resolved_root / raw_folder)
    rel_folder_parts = resolved_folder.relative_to(resolved_root).parts
    if not rel_folder_parts or any(part.startswith(".") for part in rel_folder_parts):
        raise PermissionError("Không được phép tải thư mục ẩn hoặc thư mục gốc.")
    if not resolved_folder.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục báo cáo: {raw_folder}")

    clean_label = resolved_folder.name
    entries: List[Tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(to_long_path(resolved_folder)):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        clean_dirpath = from_long_path(dirpath)
        for fname in sorted(filenames):
            if fname.startswith("."):
                continue
            cand = Path(clean_dirpath) / fname
            try:
                resolved_file = _assert_inside(resolved_folder, cand)
                rel_parts = resolved_file.relative_to(resolved_folder).parts
            except (PermissionError, ValueError):
                continue
            if any(p.startswith(".") for p in rel_parts):
                continue
            if not resolved_file.is_file():
                continue
            arcname = f"{clean_label}/{'/'.join(rel_parts)}"
            entries.append((arcname, resolved_file))
    return clean_label, entries


def _build_zip_bytes(entries: List[Tuple[str, Path]]) -> bytes:
    total_size = 0
    for _, fpath in entries:
        try:
            total_size += fpath.stat().st_size
        except OSError:
            continue
        if total_size > _MAX_ZIP_TOTAL_BYTES:
            raise ValueError("Tổng dung lượng báo cáo vượt giới hạn 100 MB.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, fpath in entries:
            zf.write(to_long_path(fpath), arcname=arcname)
    return buf.getvalue()


def handle_download_report_folder(query_params: Dict[str, List[str]], lan_mode: bool = False) -> Tuple[bytes, str]:
    root = _resolve_reports_root(query_params, lan_mode)
    folder = (query_params.get("folder") or [""])[0].strip()
    clean_name, entries = _collect_safe_folder_files(root, folder)
    if not entries:
        raise FileNotFoundError(f"Thư mục báo cáo '{folder}' không có tệp nào để tải.")
    return _build_zip_bytes(entries), f"{_sanitize_download_name(clean_name)}.zip"


def handle_download_reports_batch(body: Dict[str, Any], lan_mode: bool = False) -> Tuple[bytes, str]:
    raw_base = str(body.get("base_dir", "") or "").strip()
    qs = {"base_dir": [raw_base]} if raw_base else {}
    root = _resolve_reports_root(qs, lan_mode)

    raw_folders = body.get("folders")
    if not isinstance(raw_folders, list) or not raw_folders:
        raise ValueError("Danh sách thư mục báo cáo cần tải đang trống.")

    unique_folders: List[str] = []
    for item in raw_folders:
        name = str(item or "").strip()
        if name and name not in unique_folders:
            unique_folders.append(name)
    if not unique_folders:
        raise ValueError("Danh sách thư mục báo cáo cần tải đang trống.")
    if len(unique_folders) > _MAX_BATCH_FOLDERS:
        raise ValueError(f"Số lượng thư mục tải vượt giới hạn ({_MAX_BATCH_FOLDERS}).")

    all_entries: List[Tuple[str, Path]] = []
    for folder in unique_folders:
        try:
            _, entries = _collect_safe_folder_files(root, folder)
        except FileNotFoundError:
            continue
        all_entries.extend(entries)

    if not all_entries:
        raise FileNotFoundError("Không tìm thấy tệp báo cáo hợp lệ nào để tải.")

    custom_name = str(body.get("filename", "") or "").strip()
    if custom_name:
        dl_name = _sanitize_download_name(custom_name, fallback="JA_Reports")
        if not dl_name.lower().endswith(".zip"):
            dl_name = f"{dl_name}.zip"
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        dl_name = f"JA_Reports_{ts}.zip"
    return _build_zip_bytes(all_entries), dl_name
