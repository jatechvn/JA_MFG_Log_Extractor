TAG=v1.9.5
TITLE=JA_MFG_Log_Extractor v1.9.5 — Bản đồ trạm BFT Line 6 (40 hosts, CTP | BFT Line 6)
BODY=
## JA_MFG_Log_Extractor v1.9.5 — BFT Line 6 Station Map (40 hosts)

Bản phát hành **v1.9.5** bổ sung **Bản đồ trạm BFT Line 6 (`bft-line-map`, 40 hosts `.11–.55`)** trên cả backend Python, CLI Fleet Scan và giao diện Web UI với bộ chuyển tab **`CTP (L1–4) | BFT Line 6`**.

### 🌟 Điểm nổi bật trong v1.9.5:
- **Backend & CLI (`module/ip_utils.py`, `module/web_handlers_system.py`, `module/fleet_engine.py`)**:
  - Giữ nguyên 82 trạm CTP mặc định; bổ sung `BFT_STATION_LINES` (`R01–R11` [21] & `R12–R22` [19], tổng 40 trạm `.11–.55`, đánh dấu ô khuyết `.47 / fvnmbft37` và `.49 / fvnmbft39`), `get_bft_station_lookup()`.
  - Sửa `parse_testhost_to_ip()` áp dụng quy tắc `+10` cho hostname BFT ngắn (`fvnmbft01 -> .11`, `fvnmbft45 -> .55`, `bft25 -> .35`), giữ nguyên `fvnmbft11611 -> .11`.
  - Mở rộng `GET /api/system/stations` (`bft_lines` / `bft_total_stations` / `bft_active_stations`) và bổ sung scope `bft` / `bft6` / `line6` / `l6` / `bft-line6` (40 IP) trong `resolve_fleet_target_ips()`.
- **Web UI (`StationMapGrid.tsx`, `RemoteTab.tsx`, `FleetTab.tsx`, `translations.ts`, `chrome.css`)**:
  - Bộ chuyển tab **`CTP (L1–4) | BFT Line 6`** (lưu `localStorage`, hiện chấm đếm IP đã chọn ở tab còn lại), Click / `Ctrl+Click` / `Shift+Click`, legend riêng và nút chọn nhanh scope **`BFT (Line 6)`** trong `FleetTab`.
  - Đầy đủ key đa ngôn ngữ `VI / EN / ZH`.
- **Kiểm thử (183/183 Unit Tests Pass + Vite Build)**:
  - Cập nhật `test_fleet_scanner.py`, `test_mes_client.py`, `test_smart_features.py`, `test_web_api.py`; 183 unit tests đạt 100% OK.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.5_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI (`--fleet-scan bft`) qua dòng lệnh.
