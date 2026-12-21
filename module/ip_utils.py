"""Tiện ích chuẩn hoá IP nhập từ người dùng và sơ đồ IP các Line trạm test (Line 3, Line 2, Line 1).

Cho phép:
- Chọn từ sơ đồ 3 Line (`172.19.116.121` .. `172.19.116.199`)
- Gõ tắt 1 octet cuối theo sơ đồ (VD: '.174' hoặc '174' -> '172.19.116.174')
- Gõ tắt 2 octet cuối (VD: '116.174' hoặc '116174' -> '172.19.116.174')
- Gõ IP đầy đủ bất kỳ (VD: '172.19.116.174', '172.21.168.241', ...)
"""
import ipaddress
import re
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_STATION_OCTET3 = "116"

# Sơ đồ 4 Line + JUNO theo chuẩn thực tế tại xưởng (ctp-line-map v2.2.0 — 82 trạm):
# Thứ tự hiển thị trái -> phải: Line 4 (Waiting) | Line 3 | Line 2 | Line 1; JUNO (.161/.162) đặt dưới Line 4.
# Mỗi phần tử là (octet_4, style)
# style: "pink" | "green" | "blue" | "amber" | "dim" (inactive/waiting)
STATION_LINES: List[Dict[str, Any]] = [
    {
        "code": "L4",
        "name": "Line 4",
        "waiting": True,
        "standalone": False,
        "active_Summary": "Wait 20",
        "rows": [
            ((120, "dim"), (119, "dim")),
            ((118, "dim"), (117, "dim")),
            ((116, "dim"), (115, "dim")),
            ((114, "dim"), (113, "dim")),
            ((112, "dim"), (111, "dim")),
            ((110, "dim"), (109, "dim")),
            ((108, "dim"), (107, "dim")),
            ((106, "dim"), (105, "dim")),
            ((104, "dim"), (103, "dim")),
            ((102, "dim"), (101, "dim")),
        ],
    },
    {
        "code": "L3",
        "name": "Line 3",
        "waiting": False,
        "standalone": False,
        "baseline_octet": 188,
        "active_Summary": "20/20",
        "rows": [
            ((188, "pink"), (189, "pink")),
            ((199, "pink"), (198, "green")),
            ((187, "blue"), (197, "green")),
            ((191, "pink"), (190, "green")),
            ((180, "green"), (181, "green")),
            ((174, "green"), (184, "green")),
            ((185, "pink"), (186, "green")),
            ((172, "green"), (182, "green")),
            ((192, "green"), (194, "green")),
            ((193, "green"), (195, "green")),
        ],
    },
    {
        "code": "L2",
        "name": "Line 2",
        "waiting": False,
        "standalone": False,
        "active_Summary": "16/22",
        "rows": [
            ((160, "amber"), (159, "amber")),
            ((158, "amber"), (157, "amber")),
            ((156, "amber"), (155, "dim")),
            ((154, "dim"), (153, "dim")),
            ((152, "amber"), (151, "amber")),
            ((150, "pink"), (149, "amber")),
            ((148, "amber"), (147, "dim")),
            ((146, "amber"), (145, "amber")),
            ((144, "amber"), (143, "blue")),
            ((142, "pink"), (141, "green")),
            ((140, "dim"), (139, "dim")),
        ],
    },
    {
        "code": "L1",
        "name": "Line 1",
        "waiting": False,
        "standalone": False,
        "active_Summary": "16/18",
        "rows": [
            ((136, "amber"), (135, "amber")),
            ((134, "amber"), (133, "amber")),
            ((132, "amber"), (131, "amber")),
            ((130, "amber"), (129, "amber")),
            ((128, "amber"), (127, "amber")),
            ((126, "amber"), (125, "amber")),
            ((124, "amber"), (123, "amber")),
            ((122, "amber"), (121, "amber")),
            ((138, "dim"), (137, "dim")),
        ],
    },
    {
        "code": "JUNO",
        "name": "JUNO",
        "waiting": False,
        "standalone": True,
        "active_Summary": "2/2",
        "rows": [
            ((161, "blue"), (162, "blue")),
        ],
    },
]


# Sơ đồ BFT Line 6 (Mainboard Function Test) theo chuẩn thực tế (bft-line-map — 40 trạm):
# Dải IP: 172.19.116.11 ~ .55; công thức hostname: fvnmbft<NN> với NN = octet4 - 10 (2 chữ số).
# Trạm khuyết: .47 (fvnmbft37) và .49 (fvnmbft39); bỏ qua .18/.19/.20 (không tồn tại trong inventory).
BFT_ABSENT_OCTETS: Dict[int, str] = {
    47: "fvnmbft37",
    49: "fvnmbft39",
}

BFT_STATION_LINES: List[Dict[str, Any]] = [
    {
        "code": "BFT-A",
        "name": "BFT L6 (R01–R11)",
        "line_group": "BFT Line 6",
        "map_group": "bft",
        "waiting": False,
        "standalone": False,
        "active_Summary": "21/21",
        "row_labels": ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11"],
        "rows": [
            ((11, "cyan"), (12, "cyan")),
            ((13, "cyan"), (14, "cyan")),
            ((15, "cyan"), (16, "cyan")),
            ((17, "cyan"), None),
            ((21, "cyan"), (22, "cyan")),
            ((23, "cyan"), (24, "cyan")),
            ((25, "cyan"), (26, "cyan")),
            ((27, "cyan"), (28, "cyan")),
            ((29, "cyan"), (30, "cyan")),
            ((31, "cyan"), (32, "cyan")),
            ((33, "cyan"), (34, "cyan")),
        ],
    },
    {
        "code": "BFT-B",
        "name": "BFT L6 (R12–R22)",
        "line_group": "BFT Line 6",
        "map_group": "bft",
        "waiting": False,
        "standalone": False,
        "active_Summary": "19/19",
        "row_labels": ["R12", "R13", "R14", "R15", "R16", "R17", "R18", "R19", "R20", "R21", "R22"],
        "absent_notes": {
            "R18-A": ".47 (fvnmbft37) absent",
            "R19-B": ".49 (fvnmbft39) absent",
        },
        "rows": [
            ((35, "cyan"), (36, "cyan")),
            ((37, "cyan"), (38, "cyan")),
            ((39, "cyan"), (40, "cyan")),
            ((41, "cyan"), (42, "cyan")),
            ((43, "cyan"), (44, "cyan")),
            ((45, "cyan"), (46, "cyan")),
            (None, (48, "cyan")),
            ((50, "cyan"), None),
            ((51, "cyan"), (52, "cyan")),
            ((53, "cyan"), (54, "cyan")),
            ((55, "cyan"), None),
        ],
    },
]


def get_bft_station_lookup(
    ip_prefix: Optional[str] = None,
    octet3: str = DEFAULT_STATION_OCTET3,
) -> Dict[int, Dict[str, Any]]:
    """Trả về bảng tra cứu nhanh 40 trạm BFT Line 6 theo octet thứ 4 (11..55)."""
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX
    lookup: Dict[int, Dict[str, Any]] = {}
    for block_idx, line_info in enumerate(BFT_STATION_LINES):
        row_labels = line_info.get("row_labels") or []
        for row_idx, pair in enumerate(line_info["rows"]):
            row_label = row_labels[row_idx] if row_idx < len(row_labels) else f"R{row_idx + 1:02d}"
            for sub_col_idx, slot in enumerate(pair):
                if slot is None:
                    continue
                oct4, style = slot
                bft_num = oct4 - 10
                lookup[oct4] = {
                    "octet": oct4,
                    "station_code": f"fvnmbft{bft_num:02d}",
                    "short_name": f"bft{bft_num:02d}",
                    "full_ip": f"{ip_prefix}.{octet3}.{oct4}",
                    "line": "BFT Line 6",
                    "code": "BFT",
                    "map_group": "bft",
                    "row_label": f"{row_label}-{'A' if sub_col_idx == 0 else 'B'}",
                    "waiting": False,
                    "standalone": False,
                    "baseline": False,
                    "line_summary": "40/40",
                    "style": style,
                    "active": style != "dim",
                    "line_idx": block_idx,
                    "row_idx": row_idx,
                    "sub_col_idx": sub_col_idx,
                    "grid_col": block_idx * 2 + sub_col_idx,
                }
    return lookup


def get_station_lookup(
    ip_prefix: Optional[str] = None,
    octet3: str = DEFAULT_STATION_OCTET3,
    include_bft: bool = False,
) -> Dict[int, Dict[str, Any]]:
    """Trả về bảng tra cứu nhanh theo octet thứ 4 (101..199 CTP; tùy chọn gộp 11..55 BFT)."""
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX
    lookup: Dict[int, Dict[str, Any]] = {}
    for line_idx, line_info in enumerate(STATION_LINES):
        line_name = line_info["name"]
        line_code = line_info.get("code", "")
        waiting = bool(line_info.get("waiting", False))
        standalone = bool(line_info.get("standalone", False))
        summary = line_info["active_Summary"]
        for row_idx, pair in enumerate(line_info["rows"]):
            for sub_col_idx, (oct4, style) in enumerate(pair):
                lookup[oct4] = {
                    "octet": oct4,
                    "station_code": f"vnmctp{oct4}",
                    "full_ip": f"{ip_prefix}.{octet3}.{oct4}",
                    "line": line_name,
                    "code": line_code,
                    "map_group": "ctp",
                    "waiting": waiting,
                    "standalone": standalone,
                    "baseline": oct4 == 188,
                    "line_summary": summary,
                    "style": style,
                    "active": (not waiting) and (style != "dim"),
                    "line_idx": line_idx,
                    "row_idx": row_idx,
                    "sub_col_idx": sub_col_idx,
                    "grid_col": line_idx * 2 + sub_col_idx,
                }
    if include_bft:
        lookup.update(get_bft_station_lookup(ip_prefix=ip_prefix, octet3=octet3))
    return lookup


def get_station_line_info(ip_or_raw: str, ip_prefix: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Tra cứu thông tin Line (CTP Line 1–4 / JUNO / BFT Line 6) của một địa chỉ IP nếu thuộc sơ đồ."""
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX
    try:
        full_ip = expand_ip(ip_or_raw, ip_prefix=ip_prefix)
    except Exception:
        return None
    parts = full_ip.split(".")
    if len(parts) == 4 and f"{parts[0]}.{parts[1]}" == ip_prefix and parts[2] == DEFAULT_STATION_OCTET3:
        try:
            oct4 = int(parts[3])
            return get_station_lookup(ip_prefix=ip_prefix, include_bft=True).get(oct4)
        except ValueError:
            return None
    return None


def normalize_ip(raw_ip: str, prefix: str, default_octet3: str = DEFAULT_STATION_OCTET3) -> str:
    """Tự hoàn thiện IP rút gọn thành IP đầy đủ dựa trên `prefix` (vd '172.19').

    Hỗ trợ 3 kiểu gõ tắt:
    - '.174' hoặc '174' (1 octet cuối trên sơ đồ Line 1/2/3) -> '172.19.116.174'
    - '116.174' (2 octet cuối, có dấu chấm) -> '172.19.116.174'
    - '116191' hoặc '11624' (gõ liền không dấu chấm) -> hiểu 3 ký tự đầu là
      octet thứ 3, phần còn lại là octet thứ 4 -> '172.19.116.191' /
      '172.19.116.24'.

    Đã nhập đủ 4 octet hoặc định dạng khác (hostname, IP mạng khác...) thì
    giữ nguyên, không đoán thêm.
    """
    raw_ip = raw_ip.strip()

    # Kiểu 1: '.174' hoặc '174' (1 octet cuối của dải 172.19.116.xxx)
    single_octet_candidate = raw_ip[1:] if raw_ip.startswith(".") else raw_ip
    if single_octet_candidate.isdigit() and 1 <= len(single_octet_candidate) <= 3:
        oct_val = int(single_octet_candidate)
        if 1 <= oct_val <= 254:
            return f"{prefix}.{default_octet3}.{oct_val}"

    parts = raw_ip.split(".")

    # Kiểu 2: '116.174' (2 octet cuối)
    if len(parts) == 2 and all(part.isdigit() for part in parts):
        return f"{prefix}.{raw_ip}"

    # Kiểu 3: '116174' (4-6 chữ số liền)
    if raw_ip.isdigit() and 4 <= len(raw_ip) <= 6:
        octet3, octet4 = raw_ip[:3], raw_ip[3:]
        if octet4 and 0 <= int(octet3) <= 255 and 0 <= int(octet4) <= 255:
            return f"{prefix}.{octet3}.{octet4}"

    return raw_ip


def expand_ip(raw_ip: str, ip_prefix: Optional[str] = None) -> str:
    """Chuẩn hoá IP rút gọn (1 octet cuối, 2 octet cuối hoặc 4-6 chữ số liền) và kiểm tra tính hợp lệ IPv4."""
    if not raw_ip or not raw_ip.strip():
        raise ValueError("Địa chỉ IP không được để trống.")
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX
    candidate = normalize_ip(raw_ip, ip_prefix)
    try:
        addr = ipaddress.ip_address(candidate)
        if addr.version != 4:
            raise ValueError(f"Địa chỉ IP không phải IPv4 hợp lệ: '{raw_ip}'")
        return str(addr)
    except ValueError as exc:
        raise ValueError(
            f"Địa chỉ IP không hợp lệ: '{raw_ip}' (sau chuẩn hoá: '{candidate}'). "
            f"Hãy nhập theo sơ đồ (VD: .174, 174), 2 octet cuối (VD: 116.174, 116174) hoặc IP đầy đủ (VD: 172.19.116.174)."
        ) from exc


def expand_ip_list(
    raw_ips: str,
    ip_prefix: Optional[str] = None,
    max_hosts: int = 128,
) -> List[str]:
    """Chuẩn hóa danh sách & dải IP (VD: '188, 189, 190', '188 ~ 190', '116.188 - 190', '172.19.116.188..190')."""
    if not raw_ips or not raw_ips.strip():
        raise ValueError("Địa chỉ IP không được để trống.")
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX

    norm = re.sub(r"\s*(?:~|\.\.)\s*", "~", raw_ips.strip())
    norm = re.sub(r"\s*-\s*", "~", norm)
    tokens = [t.strip(' "\'\t\r\n') for t in re.split(r"[,;\r\n\s]+", norm) if t.strip(' "\'\t\r\n')]
    if not tokens:
        raise ValueError("Địa chỉ IP không được để trống.")

    result: List[str] = []
    seen = set()

    def _add(ip_str: str) -> None:
        if ip_str not in seen:
            seen.add(ip_str)
            result.append(ip_str)

    for tok in tokens:
        if "~" in tok:
            left_raw, right_raw = [p.strip() for p in tok.split("~", 1)]
            if not left_raw or not right_raw or "~" in right_raw:
                raise ValueError(f"Dải IP không hợp lệ: '{tok}'")
            left_ip = expand_ip(left_raw, ip_prefix=ip_prefix)
            right_stripped = right_raw.lstrip(".")
            if right_stripped.isdigit() and 1 <= len(right_stripped) <= 3:
                right_oct = int(right_stripped)
                if not (1 <= right_oct <= 254):
                    raise ValueError(f"Dải IP vượt giới hạn 1..254: '{tok}'")
                right_ip = f"{left_ip.rsplit('.', 1)[0]}.{right_oct}"
            else:
                right_ip = expand_ip(right_raw, ip_prefix=ip_prefix)

            l_parts = [int(p) for p in left_ip.split(".")]
            r_parts = [int(p) for p in right_ip.split(".")]
            if l_parts[:3] != r_parts[:3]:
                raise ValueError(f"Dải IP phải cùng /24 subnet: '{tok}'")
            start_o, end_o = l_parts[3], r_parts[3]
            if start_o > end_o:
                start_o, end_o = end_o, start_o
            base = ".".join(str(p) for p in l_parts[:3])
            for oct_val in range(start_o, end_o + 1):
                _add(f"{base}.{oct_val}")
        else:
            _add(expand_ip(tok, ip_prefix=ip_prefix))

    if len(result) > max_hosts:
        raise ValueError(f"Số lượng IP vượt giới hạn tối đa ({max_hosts} trạm/ô).")
    return result


_IPV4_EXTRACT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:\.\d{1,3}){3})(?!\d)")
_HOST_FULL_OCTETS_RE = re.compile(r"^[a-z_-]+(\d{4,6})$")
_BFT_SHORT_HOST_RE = re.compile(r"^(?:fvnmbft|bft)[a-z_-]*(\d{1,2})$")
_HOST_SHORT_OCTET_RE = re.compile(
    r"^(?:vnmctp|fvnmbft|ctp|bft|host|stn|station)[a-z_-]*(\d{1,3})$"
)


def parse_testhost_to_ip(
    raw_host: str,
    ip_prefix: Optional[str] = None,
    default_octet3: str = DEFAULT_STATION_OCTET3,
) -> Optional[str]:
    """Chuyển đổi tên máy Test Host / Loc / đường dẫn log từ MES sang địa chỉ IPv4 hợp lệ.

    Hỗ trợ:
    - IPv4 trực tiếp hoặc trong đường dẫn UNC/URL (VD: '172.19.116.188', '\\\\172.19.116.188\\logs\\a.zip')
    - Hostname xưởng kèm 4-6 chữ số cuối (VD: 'vnmctp116188' -> '172.19.116.188', 'fvnmbft11611' -> '172.19.116.11', 'vnmctp11699' -> '172.19.116.99')
    - Hostname BFT ngắn quy tắc +10 (VD: 'fvnmbft01' -> '172.19.116.11', 'fvnmbft11' -> '172.19.116.21', 'fvnmbft45' -> '172.19.116.55')
    - Hostname CTP/khác kèm 1-3 chữ số cuối (VD: 'vnmctp188' -> '172.19.116.188')
    - Chuỗi số rút gọn ('116.188', '116188', '.188', '188')
    """
    if not raw_host or not str(raw_host).strip():
        return None
    if ip_prefix is None:
        from . import config
        ip_prefix = config.DEFAULT_IP_PREFIX

    text = str(raw_host).strip()

    # 1. Tìm IPv4 trực tiếp trong chuỗi (hỗ trợ cả đường dẫn UNC / URL)
    for match in _IPV4_EXTRACT_RE.finditer(text):
        cand = match.group(1)
        try:
            addr = ipaddress.ip_address(cand)
            if addr.version == 4:
                return str(addr)
        except ValueError:
            continue

    # 2. Lấy token host đầu tiên (cắt path/port/khoảng trắng)
    token = text.strip("\\/ ")
    token = re.split(r"[\\/\s:;,]+", token, maxsplit=1)[0].strip().lower()
    if not token:
        return None
    # Loại domain suffix nếu có mà không phải chuỗi IPv4 rút gọn dạng số.số
    if "." in token and not re.fullmatch(r"\.?\d{1,3}(?:\.\d{1,3})?", token):
        token = token.split(".", 1)[0]

    # 3. Hostname chữ + 4..6 chữ số (vd vnmctp116188, fvnmbft11611, vnmctp11699)
    m_full = _HOST_FULL_OCTETS_RE.match(token)
    if m_full:
        digits = m_full.group(1)
        o3_str, o4_str = digits[:3], digits[3:]
        if o4_str:
            o3, o4 = int(o3_str), int(o4_str)
            if 0 <= o3 <= 255 and 1 <= o4 <= 254:
                return f"{ip_prefix}.{o3}.{o4}"

    # 4a. Hostname BFT ngắn fvnmbft01..45 / bft01..45 -> octet4 = NN + 10 (bft-line-map)
    m_bft = _BFT_SHORT_HOST_RE.match(token)
    if m_bft:
        bft_num = int(m_bft.group(1))
        o4 = bft_num + 10
        if 1 <= o4 <= 254:
            return f"{ip_prefix}.{default_octet3}.{o4}"

    # 4b. Hostname tiền tố xưởng + 1..3 chữ số cuối (vd vnmctp188)
    m_short = _HOST_SHORT_OCTET_RE.match(token)
    if m_short:
        o4 = int(m_short.group(1))
        if 1 <= o4 <= 254:
            return f"{ip_prefix}.{default_octet3}.{o4}"

    # 5. Dạng số rút gọn ('116.188', '116188', '.188', '188')
    if re.fullmatch(r"\.?\d{1,3}(?:\.\d{1,3})?|\d{4,6}", token):
        candidate = normalize_ip(token, ip_prefix, default_octet3=default_octet3)
        try:
            addr = ipaddress.ip_address(candidate)
            if addr.version == 4:
                return str(addr)
        except ValueError:
            return None

    return None
