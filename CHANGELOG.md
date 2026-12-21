# Nhật ký thay đổi (CHANGELOG)

Tất cả các thay đổi đáng chú ý của dự án **JA_MFG_Log_Extractor** sẽ được ghi chép tại tài liệu này.

Định dạng dựa trên [Keep a Changelog](https://keepachangelog.com/vi/1.0.0/),
và tuân thủ chuẩn [Semantic Versioning](https://semver.org/lang/vi/).

---

## [v1.9.5] - 2026-12-21

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Bản đồ trạm BFT Line 6 (`bft-line-map`, 40 hosts)**:
  - Backend ([module/ip_utils.py](module/ip_utils.py), [module/web_handlers_system.py](module/web_handlers_system.py), [module/fleet_engine.py](module/fleet_engine.py)): giữ nguyên 82 trạm CTP mặc định; bổ sung `BFT_ABSENT_OCTETS` (`.47 / fvnmbft37`, `.49 / fvnmbft39`), `BFT_STATION_LINES` (2 khối `R01–R11` [21] & `R12–R22` [19], tổng **40 trạm** `.11–.55`), `get_bft_station_lookup()`, `get_station_lookup(..., include_bft=True)` và mở rộng `get_station_line_info()` tra cứu cả CTP lẫn BFT.
  - Sửa `parse_testhost_to_ip()` áp dụng quy tắc `+10` cho hostname BFT ngắn (`fvnmbft01 -> .11`, `fvnmbft11 -> .21`, `fvnmbft45 -> .55`, `bft25 -> .35`), giữ nguyên `fvnmbft11611 -> .11`.
  - Mở rộng `GET /api/system/stations` thêm `bft_lines` / `bft_total_stations` / `bft_active_stations` (`40`/`40`).
  - Bổ sung scope `bft` / `bft6` / `line6` / `l6` / `bft-line6` trong `resolve_fleet_target_ips()` (40 IP, tự bỏ qua `.18/.19/.20`, `.47`, `.49`) và badge `BFT .NN` trong `_short_line_code()`.
  - Web UI ([api.ts](web/src/services/api.ts), [translations.ts](web/src/i18n/translations.ts), [chrome.css](web/src/styles/chrome.css), [StationMapGrid.tsx](web/src/ui/StationMapGrid.tsx), [RemoteTab.tsx](web/src/ui/RemoteTab.tsx), [FleetTab.tsx](web/src/ui/FleetTab.tsx)): thêm bộ chuyển tab **`CTP (L1–4) | BFT Line 6`** (lưu `localStorage`, hiện chấm đếm IP ở tab còn lại), Click / `Ctrl+Click` / `Shift+Click`, nút chọn nhanh scope **`BFT (Line 6)`**, legend riêng và đầy đủ key `VI / EN / ZH`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- Cập nhật [tests/test_fleet_scanner.py](tests/test_fleet_scanner.py), [tests/test_mes_client.py](tests/test_mes_client.py), [tests/test_smart_features.py](tests/test_smart_features.py), [tests/test_web_api.py](tests/test_web_api.py); toàn bộ 183 unit tests đạt 100% OK, `vite build` sạch.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.5` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.9.4] - 2026-12-21

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Lọc kết quả Search tức thì & Tự động tick dòng đầu ([web/src/ui/RemoteTab.tsx](web/src/ui/RemoteTab.tsx), [web/src/ui/FleetTab.tsx](web/src/ui/FleetTab.tsx))**:
  - Thêm thanh lọc client-side đa từ khóa AND (`matchesTokens`) kèm bộ đếm `X / Y`, nút xóa nhanh `×` (`Esc`), gợi ý `Enter`, ẩn nhóm không khớp khi đang lọc và `Select all` chỉ chọn các dòng đang hiển thị.
  - Xử lý tường minh trong `handleResultFilterChange` / `handleToggleShowHidden` (không dùng `useEffect` ghi đè `selectedKeys`): gõ lọc có kết quả → tự tick **dòng đầu tiên**; 0 khớp → xóa chọn; xóa lọc → khôi phục dòng mới nhất mỗi host/item; nhấn `Enter` trong ô lọc → gọi Extract trực tiếp.
- **Hệ thống phím tắt nhanh & Modal tra cứu ([web/src/utils/shortcuts.ts](web/src/utils/shortcuts.ts), [web/src/ui/ShortcutsModal.tsx](web/src/ui/ShortcutsModal.tsx), [web/src/App.tsx](web/src/App.tsx), [web/src/ui/CommandPaletteModal.tsx](web/src/ui/CommandPaletteModal.tsx), [web/src/ui/HeaderBar.tsx](web/src/ui/HeaderBar.tsx), [web/src/ui/ReportsTab.tsx](web/src/ui/ReportsTab.tsx))**:
  - Toàn cục: `Ctrl+K` (nâng cấp `↑`/`↓`/`Enter` + mục MES & Shortcuts), `Alt+1..5` (đổi tab), `Alt+M` (CloudMES), `Alt+,` (Settings), `Alt+L` (VI/EN/ZH), `Alt+T` (Sáng/Tối), `Alt+P` (Smooth/Lite), `?` (Shortcuts modal), `Esc` (chỉ chặn khi có modal đang mở).
  - Tab Remote/Fleet: `Ctrl+Enter` (Search/Scan), `Alt+Enter` (Extract), `/` hoặc `Alt+F` (focus ô lọc/SN), `Alt+D` (Download All `.zip`); riêng Remote có `Alt+I`, `Alt+N`, `Alt+X`, `Alt+V`; tab Reports có `/` hoặc `Alt+F` và `Alt+R`.
  - Bổ sung đầy đủ key đa ngôn ngữ `VI / EN / ZH` trong [web/src/i18n/translations.ts](web/src/i18n/translations.ts) và styling trong [web/src/styles/chrome.css](web/src/styles/chrome.css).

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.4` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.9.3] - 2026-12-19

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Bridge-Safe IP-Only Recent Log Scan (`--recent [N]`)**:
  - Thêm `build_linux_recent_command()` và `build_windows_recent_command()` trong [module/remote_commands.py](module/remote_commands.py): cắt giới hạn số lượng log ngay trên máy trạm **trước khi** đọc metadata PASS/FAIL/RUN để tránh tràn Jump-Host Bridge.
  - Thêm `find_recent_entries()` ([module/remote_fetcher.py](module/remote_fetcher.py)), `search_remote_recent_runs()` ([module/remote_workflow.py](module/remote_workflow.py)), hỗ trợ tự tách SN thật từ tên gói / nội dung log khi `sn_query="*"` ở cả Extract và Download Raw ZIP.
  - Bổ sung cờ CLI `--recent [N]` (mặc định `10`) trong [extract_mfg_logs.py](extract_mfg_logs.py).
  - Bảo vệ an toàn Bridge ([module/web_handlers_work.py](module/web_handlers_work.py)): mặc định `10` log mới nhất / trạm (`5/10/15/20/30`, trần cứng `30`), tối đa `10` trạm / lượt khi để trống SN (vượt → HTTP 400), và `max_workers <= 4` khi đi qua Bridge.
  - Cập nhật Web UI ([web/src/ui/RemoteTab.tsx](web/src/ui/RemoteTab.tsx), [web/src/i18n/translations.ts](web/src/i18n/translations.ts), [web/src/services/api.ts](web/src/services/api.ts)): cho phép để trống ô SN khi đã nhập IP, thêm dropdown `Recent: 5/10/15/20/30` (lưu `localStorage`), hiển thị badge `Recent Station Logs (N)`, tự tick **1 log mới nhất**.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Bộ Kiểm Thử Toàn Diện (183 Unit Tests Pass + Vite Build)**:
  - Bổ sung [tests/test_remote_recent_scan.py](tests/test_remote_recent_scan.py) và `test_remote_batch_search_ip_only_recent_and_bridge_guard` ([tests/test_web_api.py](tests/test_web_api.py)); toàn bộ 183 unit tests đạt 100% OK, `vite build` sạch.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.3` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.9.2] - 2026-12-19

### 🛡 Bảo mật & Độ tin cậy (Security & Reliability)
- **Gia cố Bảo mật & Độ tin cậy CloudMES (`module/mes_client.py`, `module/web_handlers_reports.py`)**:
  - Di chuyển tệp phiên mặc định sang `%LOCALAPPDATA%\JA_MFG_Log_Extractor\mes_session.json` (tự động migrate & xóa file `reports/.mes_session.json` cũ), mã hóa DPAPI cho cả `token_enc` và `cookie_enc` (không còn plaintext trên đĩa).
  - Chặn liệt kê và đọc (HTTP 403) mọi file/thư mục bắt đầu bằng `.` trong `/api/reports` & `/api/reports/read`.
  - Bật xác thực TLS mặc định (`CERT_REQUIRED` + `check_hostname=True`), hỗ trợ `JA_MES_CA_BUNDLE` cho CA nội bộ và chỉ tắt khi opt-in `JA_MES_INSECURE_SSL=1`.
  - Chuẩn hóa 1 mốc thời gian hiệu lực duy nhất (`_extract_effective_ts()` + `_record_sort_key()`), bổ sung `matched_criteria`/`latest_other_note` và chống ghi đè thao tác đang nhập trong [RemoteTab.tsx](web/src/ui/RemoteTab.tsx).

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Sơ đồ 82 Trạm (`ctp-line-map` v2.2.0) & Dán nhanh SN tại từng hàng (`📋`)**:
  - Cập nhật `STATION_LINES` ([module/ip_utils.py](module/ip_utils.py), [module/fleet_engine.py](module/fleet_engine.py), [StationMapGrid.tsx](web/src/ui/StationMapGrid.tsx), [FleetTab.tsx](web/src/ui/FleetTab.tsx)) sang 4 cột (`Line 1–4` + `JUNO` đặt dưới `Line 4`), mặc định `all` quét 54 trạm active (`Line 1–3 + JUNO`), thêm phạm vi `line4`, `juno`, `line1-4`, `all82`.
  - Thêm nút dán nhanh `📋` tại từng hàng IP–SN (`[📋] [+] [-]`) trong [RemoteTab.tsx](web/src/ui/RemoteTab.tsx) hỗ trợ `Click`/`Ctrl+Click`/`Shift+Click` và chuẩn hóa danh sách SN dán từ Excel.
- **Tải nhanh & Tải hàng loạt Báo cáo `.zip`, Cuộn mượt & Đa ngôn ngữ VI / EN / ZH**:
  - Thêm `GET /api/reports/download` và `POST /api/reports/download-batch` ([module/web_handlers_reports.py](module/web_handlers_reports.py), [module/web_server.py](module/web_server.py)) cùng nút `[⬇]` và **`Download All (.zip)`** trên `RemoteTab`, `FleetTab`, `LocalBatchTab`.
  - Thêm [web/src/utils/smoothScroll.ts](web/src/utils/smoothScroll.ts) cuộn mượt `720ms` kèm `.results-highlight` khi SSE trích xuất xong, và phủ 100% đa ngôn ngữ `VI/EN/ZH` trong [translations.ts](web/src/i18n/translations.ts).

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Bộ Kiểm Thử Toàn Diện (176 Unit Tests Pass + Vite Build)**:
  - Toàn bộ 176 unit tests (bao gồm 16 tests Web API & tải ZIP) đạt 100% OK, `vite build` sạch.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.2` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.9.1] - 2026-12-19

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Tích hợp CloudMES Login & Tự động Tra IP Máy Test**:
  - Thêm [module/mes_client.py](module/mes_client.py) (0 dependency ngoài): hỗ trợ đăng nhập `SSO` / `CLOUDMES` (+ Captcha) / `BROWSER`, lưu phiên an toàn tại `reports/.mes_session.json` (mã hóa DPAPI Windows cho `saved_password`, không lộ token/password qua API), tự động đăng nhập lại ngầm khi HTTP 401.
  - Thêm `parse_testhost_to_ip()` ([module/ip_utils.py](module/ip_utils.py)) ánh xạ hostname xưởng (`vnmctp116188` -> `172.19.116.188`, `vnmctp188`, `fvnmbft11611`, `vnmctp11699`, IPv4, UNC path) và `resolve_sn_test_host()` ưu tiên bản ghi `PASS` mới nhất khớp stage mặc định (`jbod_cto`/`rbod_fin2`).
  - Thêm [module/mes_browser.py](module/mes_browser.py) tự mở Chrome/Edge hoặc bắt tab `vncmes.ces.myfiinet.com` qua CDP + WebSocket RFC-6455 stdlib để lấy token.
  - Thêm [module/web_handlers_mes.py](module/web_handlers_mes.py), mở rộng [module/web_handlers_work.py](module/web_handlers_work.py) và [module/web_server.py](module/web_server.py): hỗ trợ 2 pha SSE `mes_resolve -> search` cho các hàng trống IP; chia sẻ phiên MES trong LAN (chỉ Localhost/Admin mới được đăng nhập/đăng xuất/browser-sync).
  - Cập nhật Web Frontend ([HeaderBar.tsx](web/src/ui/HeaderBar.tsx), [MesLoginModal.tsx](web/src/ui/MesLoginModal.tsx), [RemoteTab.tsx](web/src/ui/RemoteTab.tsx), [App.tsx](web/src/App.tsx), [api.ts](web/src/services/api.ts), [translations.ts](web/src/i18n/translations.ts)): nút `MES` trên HeaderBar, modal đăng nhập MES, hỗ trợ bỏ trống IP + nút **Tra IP MES** + badge `MES: <host> • <stage> • <result>`.
  - Cập nhật Headless CLI ([extract_mfg_logs.py](extract_mfg_logs.py)): bổ sung `--mes-auto` (tự kích hoạt khi truyền `--sn` không kèm `--ip`/local flags) và `--mes-login-browser`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (175 Unit Tests Pass + Vite Build)**:
  - Bổ sung [tests/test_mes_client.py](tests/test_mes_client.py) và 3 integration tests MES trong [tests/test_web_api.py](tests/test_web_api.py).
  - Toàn bộ 175 unit tests đạt 100% OK, `vite build` sạch.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.1` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.9.0] - 2026-12-19

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Giao diện Web UI Mặc định (`web/`) & Python Web Backend Stdlib (0 Dependency)**:
  - Xây dựng giao diện React 18 + Vite 5 + TypeScript (`web/`) với 5 phân hệ (**Remote**, **Fleet**, **Local/Batch**, **Reports**, **Cycle Time**), Light/Dark theme, chế độ hiệu năng `lite`, đa ngôn ngữ `VI/EN/ZH`, `Ctrl+K` Command Palette, header 1 hàng cố định co icon mượt khi thu hẹp và bản đồ trạm tương tác.
  - Bổ sung bộ tô màu cú pháp log kiểu VS Code (`logHighlighter.ts`, 0 dependency) trong **Reports** hỗ trợ Log/FW/VPD/Hex-dump, Markdown/YAML, JSON, CSV và highlight từ khóa lọc `Ctrl+F` với cột số dòng không dính khi copy.
  - Xây dựng Web Backend stdlib ([module/web_server.py](module/web_server.py), [module/web_jobs.py](module/web_jobs.py), [module/web_auth.py](module/web_auth.py), [module/web_handlers_system.py](module/web_handlers_system.py), [module/web_handlers_reports.py](module/web_handlers_reports.py), [module/web_handlers_work.py](module/web_handlers_work.py)) hỗ trợ SSE streaming tiến độ thời gian thực, phân quyền Admin (`FT`/`123`, PBKDF2-HMAC-SHA256), Public LAN (`0.0.0.0:8765`, cờ `--local-only`) và tự động chặn `403` Explorer/Clipboard/Browse ở `lan_mode`.
  - Chế độ mặc định khi mở [Chay_Tool_Log.bat](Chay_Tool_Log.bat) (tự kiểm tra `Lib\http\server.py`, truyền `--web` mặc định và `-B`) hoặc `extract_mfg_logs.py` (không cờ) là khởi chạy Web UI; toàn bộ cờ Headless CLI vẫn được bảo toàn 100%.
- **Nhiều hàng IP–SN (`+`/`-`) & Bộ phân tích danh sách/dải IP, SN**:
  - Thêm `expand_ip_list()` ([module/ip_utils.py](module/ip_utils.py)), nâng cấp `parse_sn_list()` ([module/log_finder.py](module/log_finder.py)), [web/src/utils/rangeParser.ts](web/src/utils/rangeParser.ts) và endpoint `POST /api/remote/batch-search` hỗ trợ cú pháp `,`, `;`, `~`, `..`, ` - ` cùng tương tác bản đồ trạm (`Click`/`Ctrl+Click`/`Shift+Click`).

### 🏗 Kiến trúc & Tái cấu trúc (Architecture & Refactoring)
- **Tái cấu trúc Module Phẳng & Gỡ bỏ `module/cli_ui.py`**:
  - Phá vòng import chéo 10 module MSA 2070 qua `msa2070_common.py`, `msa2070_cli_render.py`, `msa2070_raw_render.py`.
  - Tách `parser_registry.py`, `remote_workflow.py`, `batch_workflow.py`, `fleet_engine.py`, `remote_commands.py`, `log_table_format.py`, `extract_chassis_5u_f8jvr.py`; rút gọn `extract_mfg_logs.py` còn `319` LOC và gỡ bỏ hoàn toàn `module/cli_ui.py`.
  - Tạo [docs/FEATURE_MAP.md](docs/FEATURE_MAP.md) và cập nhật [build.bat](build.bat) tự đóng gói `web/dist/` kèm bổ sung stdlib `http/` và `html/` cho `python_runtime`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (158 Unit Tests Pass + Vite Build)**:
  - Bổ sung [tests/test_parser_registry.py](tests/test_parser_registry.py) (5), [tests/test_range_parsing.py](tests/test_range_parsing.py) (6), [tests/test_web_api.py](tests/test_web_api.py) (8).
  - Toàn bộ 158 unit tests đạt 100% OK, `vite build` sạch.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.9.0` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.8] - 2026-12-19

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hoàn thiện 4 Dòng Controller / IOM HPE MSA 2070 (Chuẩn 7 Lệnh FAIR Rev J)**:
  - Nâng cấp [module/extract_p61070.py](module/extract_p61070.py) (`P61070-001` 16G FC) từ 5 lệnh lên đủ 7 lệnh FAIR giữ cả Controller A & B, Midplane, PSU, Slots, Ports 16G và `show certificates` A & B.
  - Bổ sung [module/extract_p61071.py](module/extract_p61071.py) (`P61071-001` 10/25GbE iSCSI kèm khối `Port Details` 11 trường), [module/extract_p61073.py](module/extract_p61073.py) (`P61073-001` 12Gb SAS kèm Lanes) và [module/extract_p71558.py](module/extract_p71558.py) (`P71558-001` 32G FC). Tất cả đều xác thực chéo SN theo `RAID_IOM`.
- **Lọc Log Thông minh, Đọc Trạng thái Trong `.zip` & Tải Gói Gốc (Gói A + Gói B)**:
  - Bổ sung cấu hình `log_filter` ([module/config.py](module/config.py), [module/local_config.py](module/local_config.py), [config_sample.json](config_sample.json)) và bộ lọc trong [module/log_finder.py](module/log_finder.py), [module/remote_fetcher.py](module/remote_fetcher.py): mặc định ưu tiên `rbod_fin2`/`jbod_cto` và `PASS` mới nhất, tự động đọc `PASS`/`FAIL`/`RUN` bên trong `.zip` từ xa (Linux & Windows), cột `Công đoạn`, phím `S` hiện gói ẩn, cờ `--stage`, `--status`, `--all-logs`, `--download-only`.
  - Tối ưu Selective Fast Fetch theo công đoạn và khử trùng `--batch-dir` theo SN trong [extract_mfg_logs.py](extract_mfg_logs.py) và [module/extraction_workflows.py](module/extraction_workflows.py).
- **Quét Đa Trạm Tự Động (`--fleet-scan` / Menu `[8]`) & `BridgeSessionPool` (Gói C)**:
  - Thêm [module/fleet_scanner.py](module/fleet_scanner.py) và `BridgeSessionPool` trong [module/bridge.py](module/bridge.py) cho phép quét tìm SN đồng thời qua nhiều trạm (Line 1–3, theo Line hoặc dải IP) kèm tự động quét bù lỗi kênh thoáng qua.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (145 Unit Tests Pass)**:
  - Bổ sung 35 tests mới: [tests/test_p71558_reports.py](tests/test_p71558_reports.py) (5), [tests/test_p61071_reports.py](tests/test_p61071_reports.py) (5), [tests/test_p61073_reports.py](tests/test_p61073_reports.py) (5), [tests/test_remote_log_filter.py](tests/test_remote_log_filter.py) (10), [tests/test_package_b_features.py](tests/test_package_b_features.py) (5), [tests/test_fleet_scanner.py](tests/test_fleet_scanner.py) (6), và cập nhật [tests/test_p61070_reports.py](tests/test_p61070_reports.py).
  - Toàn bộ 145 unit tests đều vượt qua 100%.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.8` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.7] - 2026-12-18

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ HPE MSA 2U 12d Drive Enclosure (`S1H54-62001` & `S1H55-62001`)**:
  - Thêm module [module/extract_s1h54.py](module/extract_s1h54.py) (`check_is_s1h54()`, `check_is_s1h55()`, `detect_s1h54_family_pn()`, `extract_s1h54_logs()`, `extract_s1h55_logs()`) và đấu nối ưu tiên trước `is_psu` / `is_chassis_2u` trên [module/extraction_workflows.py](module/extraction_workflows.py), [module/reporting.py](module/reporting.py), [module/cli_ui.py](module/cli_ui.py) và [extract_mfg_logs.py](extract_mfg_logs.py).
  - Xuất 1 tệp `<SN>.txt` (181 dòng, CRLF, không có CRLF cuối file) vào `<PN>_<SN>/` đúng thứ tự 12 khối Section 4 Mini FAIR: tóm tắt FW 23 dòng từ Step 07 (`Canister firmware`..`Battery 2 firmware`), `VPD 16` (`AFTER` + `BEFORE` diff `0000..00b0`) từ Step 06, `VPD 18` & `VPD 19` (`0000..00a0` + `0300..0370`), 2× `VPD 49` (`0000..00a0` + `0360..0370`), `VPD 60` & `VPD 61` (`0000..00a0` + `0360..0380`) từ Step 07, cùng `VPD 40`, `VPD 41` (`0000..0060`) và 2× `VPD 48` (`0000..0050`) cắt cột trái từ Step 06, đối chiếu chéo `customer_sn`/`tla_sn` trước khi ghi.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (110 Unit Tests Pass)**:
  - Bổ sung [tests/test_s1h54_reports.py](tests/test_s1h54_reports.py) (6 tests cho `S1H54-62001` và `S1H55-62001`).
  - Toàn bộ 110 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.7` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.6] - 2026-12-16

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ Dell Chassis 2U24 (`TYNP0` / `W7DDK`)**:
  - Mở rộng [module/extract_chassis_2u12.py](module/extract_chassis_2u12.py) (`detect_chassis_2u24_pn()`, `check_is_chassis_2u24()`, `extract_chassis_2u24_vpd()`, `extract_chassis_2u24_logs()`) tái sử dụng bộ phân tích VPD 18 dùng chung.
  - Xuất `<SN>.txt` (126 dòng, CRLF, không có dòng trống cuối file) từ Step 07 `vpd_validation` kèm đối chiếu chéo `serial_number`.
- **Chuẩn hóa Thư mục `<PN>_<SN>` & Quy tắc Tên Tệp Type-A**:
  - Thêm `format_unit_folder_name()`, `format_report_filename()` và cập nhật `resolve_output_paths(..., part_number="")` trong [module/log_io.py](module/log_io.py).
  - Áp dụng đồng bộ tên tệp Type-A: `<SN>.txt` (1-file), `FW_<SN>.txt` / `VPD_<SN>.txt` (2-file), `FW_<SN>.txt` / `FW_RAW_<SN>.md` (HPE MSA), và 6 tệp `<Kind>_<SN>.txt` (Juno 4U).
  - Nâng cấp `compare_with_golden_sample()` trong [module/reporting.py](module/reporting.py) hỗ trợ đối soát trực tiếp Type-A và tự động ánh xạ ngược với các thư mục Golden Sample đặt tên kiểu cũ (`FW.txt`, `VPD.txt`, `FW_VPD.txt`...).

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (104 Unit Tests Pass)**:
  - Bổ sung [tests/test_chassis_2u24_tynp0.py](tests/test_chassis_2u24_tynp0.py) (4 tests) và [tests/test_naming_conventions.py](tests/test_naming_conventions.py) (4 tests), cập nhật các assertion trên 13 test suites liên quan.
  - Toàn bộ 104 unit tests đều vượt qua (100% byte-for-byte SHA256 verified).

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.6` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.5] - 2026-12-13

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Chuẩn hóa Độc lập Dell Controller IOM `XR0PC`**:
  - Phân tách nhận diện `IOM XR0PC` (`XR0PC` / `0XR0PC` / `DH-XR0PC`) với `IOM 6GHWJ` trong [module/extract_iom_6ghwj.py](module/extract_iom_6ghwj.py), [module/extraction_workflows.py](module/extraction_workflows.py), [module/reporting.py](module/reporting.py), [module/cli_ui.py](module/cli_ui.py) và [extract_mfg_logs.py](extract_mfg_logs.py).
  - Xuất `FW_VPD.txt` (148 dòng, CRLF, không có dòng trống cuối file) chuẩn xác cho `XR0PC`: gán `ctrla`/`ctrlb` qua `/dev/sg1`/`/dev/sg2`, giữ nguyên timestamp gốc ở các khối `FW match: Component: <ctrl>`, dòng 40 trống sạch (`""`), `VPD 49 (1) - Canister Customer` và đầy đủ bảng `Checking <ctrl> customer VPD (ID = 49)` tới hết `fru_description`.
  - Bảo toàn 100% đầu ra và hành vi của `IOM 6GHWJ`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (96 Unit Tests Pass)**:
  - Bổ sung [tests/test_iom_xr0pc_reports.py](tests/test_iom_xr0pc_reports.py) (3 unit tests).
  - Toàn bộ 96 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy cũ.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.5` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.4] - 2026-12-12

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ Dell 5U84 Chassis (`F8JVR`)**:
  - Thêm logic nhận diện và bóc tách `PN F8JVR` (`ASSY,CHAS,RKMNT,5U84NPCM`) trong [module/extract_chassis_5u.py](module/extract_chassis_5u.py).
  - Xuất `FW.txt` (36 dòng: 27 dòng Step 07 + 8 dòng `gncli exp:0..7 set_ebodvpd 2 <wwn>`) và `VPD.txt` (290 dòng: VPD 16/18, 8 khối Canister VPD 48, 5 khối `set_midplanevpd`, 15 trường Customer VPD 18, 5 khối Fan VPD 122–126 kèm fallback `enc_logs/*gem_info.log`).
- **Hỗ trợ Dell Fan 5U (`11JVX`)**:
  - Thêm module [module/extract_fan_5u.py](module/extract_fan_5u.py) hỗ trợ nhận diện `PN 11JVX`, tự động tách 5 SN quạt (`fan0..fan4`) khi quét batch và xuất `FW_VPD.txt` (28 dòng) cho từng quạt kèm kiểm tra chéo Step 07.
- **Hỗ trợ Dell Chassis 2U12 (`G1JNY` / `WTK5R`)**:
  - Thêm module [module/extract_chassis_2u12.py](module/extract_chassis_2u12.py) bóc tách `FW_VPD.txt` (129 dòng với CRLF cuối file) từ Step 07 `vpd_validation` kèm đối chiếu `serial_number`.
- **Hỗ trợ Dell Controller IOM (`6GHWJ` / `XR0PC`)**:
  - Thêm module [module/extract_iom_6ghwj.py](module/extract_iom_6ghwj.py) bóc tách `FW_VPD.txt` (148 dòng) từ Step 02 (`sg2`/`sg3` -> `ctrla`/`ctrlb` + `FW match`) và Step 07 (`VPD 49` + `Checking <ctrl> customer VPD`).
- **Cập nhật Chuẩn FAIR Rev D cho HPE MSA `S1H41-62001`**:
  - Cập nhật [module/extract_s1h41.py](module/extract_s1h41.py) sang 7 lệnh Section 4 (`show firmware-bundles` Step 62, `# show fru detail`, `# show fru secrets detail` với 10 trường Midplane Information, `Speed(A)` trống khi Disconnected).

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (93 Unit Tests Pass)**:
  - Bổ sung [tests/test_f8jvr_reports.py](tests/test_f8jvr_reports.py) (5 tests), [tests/test_fan_5u_11jvx.py](tests/test_fan_5u_11jvx.py) (4 tests), [tests/test_chassis_2u12_g1jny.py](tests/test_chassis_2u12_g1jny.py) (5 tests), [tests/test_iom_6ghwj_reports.py](tests/test_iom_6ghwj_reports.py) (4 tests), và cập nhật [tests/test_s1h41_reports.py](tests/test_s1h41_reports.py).
  - Toàn bộ 93 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy cũ.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.4` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.3] - 2026-11-28

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ Dòng Sản phẩm HPE MSA 2070 10/25GbE iSCSI SFF Chassis (`S1H44-62001`)**:
  - Thêm module phân tích chuyên biệt [module/extract_s1h44.py](module/extract_s1h44.py) hỗ trợ bóc tách trọn vẹn 8 lệnh FAIR Section-4 (trang 5–25).
  - Tự động nhận diện PN `S1H44-62001` (`Chas S1H44`, `Product ID: MSA 2070 iSCSI`, controller `P61071-001`), sử dụng bộ dựng cổng iSCSI chuyên biệt `_render_ports_iscsi_s1h44()` (`Speed(A)`/`Speed(C)` + khối 11 trường `Port Details` cho từng cổng) và 24 SFF drive slots.
  - Neo dòng `<RESPONSE ...>` trong `_parse_last_xml_command_s1h44()` để phân tách chuẩn xác khối XML `show certificates` sau reset.
- **Hỗ trợ Dòng Sản phẩm HPE MSA 2070 12Gb SAS LFF Chassis (`S1H47-62001`)**:
  - Thêm module phân tích chuyên biệt [module/extract_s1h47.py](module/extract_s1h47.py) hỗ trợ bóc tách trọn vẹn 8 lệnh FAIR Section-4 (trang 6–22).
  - Tự động nhận diện PN `S1H47-62001` (`Chas S1H47`, `Product ID: MSA 2070 SAS`, midplane `P62783-001`, controller `P61073-001`), hỗ trợ cổng SAS 12Gb kèm Lanes (`Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes`) và 12 LFF drive slots (`MSA2070-ENCL-LFF`/`2U12-12Gv3`).
- Cả 2 dòng đều xuất cặp báo cáo chuẩn `FW.txt` và `FW_RAW.md` (bảng Markdown `Versions` 2 cột & dump YAML), xác thực chéo target SN qua `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, và `fru-oemsn`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (75 Unit Tests Pass)**:
  - Bổ sung [tests/test_s1h44_reports.py](tests/test_s1h44_reports.py) (8 tests) và [tests/test_s1h47_reports.py](tests/test_s1h47_reports.py) (8 tests).
  - Toàn bộ 75 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy cũ (`P61070-001`, `S1H41-62001`, `S1H42-62001`, `S1H48-62001`, `S3T80-62001`).

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.3` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.2] - 2026-11-25

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ Dòng Sản phẩm HPE MSA 2070 12Gb SAS SFF Chassis (`S1H48-62001`)**:
  - Thêm module phân tích chuyên biệt [module/extract_s1h48.py](module/extract_s1h48.py) hỗ trợ bóc tách trọn vẹn 8 lệnh FAIR Section-4 (trang 6–23).
  - Tự động nhận diện PN `S1H48-62001` (`Chas S1H48`) qua metadata hoặc tên gói log, bóc tách `show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets` (render `# show frus secrets detail` với 10 trường Midplane Information), `show configuration` (bộ dựng cổng SAS chuyên biệt: `Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes` không có `Speed(C)`/SFP, 24 SFF slots), `show advanced-settings` (26 thuộc tính chuẩn, hỗ trợ định dạng dict `Advanced Settings:` hoặc XML fallback), và `show certificates` sau reset cuối cùng (cả 2 controller A & B).
  - Xuất bộ đôi báo cáo tiêu chuẩn: `FW.txt` (định dạng MSA CLI sạch) và `FW_RAW.md` (bảng Markdown `Versions` 2 cột & dump YAML).
  - Xác thực chéo target SN với `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, và `fru-oemsn` trước khi ghi báo cáo.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (59 Unit Tests Pass)**:
  - Bổ sung [tests/test_s1h48_reports.py](tests/test_s1h48_reports.py) với 8 bài unit test bao phủ toàn diện các ca kiểm thử cho S1H48-62001.
  - Toàn bộ 59 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy cũ (`P61070-001`, `S1H41-62001`, `S1H42-62001`, `S3T80-62001`).

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.2` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.1] - 2026-11-25

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ Dòng Sản phẩm HPE MSA 2070 16Gb FC SFF Chassis (`S1H42-62001`)**:
  - Thêm module phân tích chuyên biệt [module/extract_s1h42.py](module/extract_s1h42.py) hỗ trợ bóc tách trọn vẹn 8 lệnh FAIR Section-4 (trang 6–24).
  - Tự động nhận diện PN `S1H42-62001` (`Chas S1H42`) qua metadata hoặc tên gói log, bóc tách `show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets` (render `# show frus secrets detail` với 10 trường Midplane Information), `show configuration` (24 SFF slots, ports 16Gb kèm `Speed(A)`/`Speed(C)`), `show advanced-settings` (26 thuộc tính chuẩn, hỗ trợ định dạng dict `Advanced Settings:` hoặc XML fallback), và `show certificates` sau reset cuối cùng (cả 2 controller A & B).
  - Xuất bộ đôi báo cáo tiêu chuẩn: `FW.txt` (định dạng MSA CLI sạch) và `FW_RAW.md` (bảng Markdown `Versions` 2 cột & dump YAML).
  - Xác thực chéo target SN với `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, và `fru-oemsn` trước khi ghi báo cáo.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (51 Unit Tests Pass)**:
  - Bổ sung [tests/test_s1h42_reports.py](tests/test_s1h42_reports.py) với 8 bài unit test bao phủ toàn diện các ca kiểm thử cho S1H42-62001.
  - Toàn bộ 51 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy cũ (`P61070-001`, `S1H41-62001`, `S3T80-62001`).

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.1` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành `dist/`.

---

## [v1.8.0] - 2026-11-20

### 🚀 Nâng cấp & Tính năng mới (Features & Enhancements)
- **Hỗ trợ 3 Dòng Thiết bị HPE MSA 2070 (Chuẩn FAIR)**:
  - **IO Controller `P61070-001`**: Nhận diện theo PN metadata hoặc tên gói log, bóc tách 5 lệnh FAIR Section 4 (`show firmware-bundles`, `show system`, `show frus detail`, `show configuration` giữ bảng `Versions` 2 cột A & B độc lập, lọc riêng target SN, và `show certificates` sau reset cuối). Sinh bộ đôi `FW.txt` (định dạng CLI sạch) và `FW_RAW.md` (bảng Markdown `Versions` 2 cột kèm dump YAML).
  - **Chassis FC LFF `S1H41-62001`**: Bóc tách 6 lệnh FAIR Section 5 gồm `show firmware-bundles all` (XML cuối có trạng thái `Active/Default`), `show system`, `show license`, `show frus detail`, `show configuration` (giữ đủ 2 controller A & B, bảng `Versions` và `PSU Versions` 2 cột, Ports A & B kèm `Speed(C)`, Disks/Slots/Pools/FRUs), và `show certificates` (cả A & B). Sinh `FW.txt` và `FW_RAW.md`.
  - **Chassis 32Gb FC SFF `S3T80-62001`**: Bóc tách 7 lệnh FAIR Section 4 gồm `show firmware-bundles`, `show system`, `show license`, `show fru detail`, `show fru secrets detail` (`Midplane Information`), `show configuration` (24 drive slots SFF, Ports 32Gb kèm `Speed(A)`/`Speed(C)`), và `show certificates`. Sinh `FW.txt` và `FW_RAW.md`.
- **Hỗ trợ Dell 5U PN `7PNTN`**:
  - Tự động nhận diện PN `7PNTN` qua metadata hoặc tên gói. Trích xuất `FW.txt` (31 dòng: bổ sung 5 cặp Fan Controller từ Step 07 trước Sled) và `VPD.txt` (260 dòng: VPD 16 đến 0090, VPD 18 đến 00a0 + 0360/0370, WWN, Customer VPD 18, Fan VPD 122–126 và Canister VPD 48 từ Step 06).
- **Chuẩn hóa IOM `9D57G` & RPC73**:
  - Nhận diện canister qua VPD 49; với log mã `|3898|`, chọn canister theo SN trong VPD 49, PN `RPC73` và `9D57G` lấy bảng validation đến hết dấu phân cách sau `fru_description` (140 dòng), bảo toàn CRLF cuối file.
  - Hiển thị nhãn dòng sản phẩm `IOM 9D57G` trong banner, bảng kết quả và CSV khi tên gói mang mã `9D57G`.

### 🏗 Kiến trúc & Tái cấu trúc (Architecture & Refactoring)
- **Tách Kiến Trúc Module Hóa (`module/`)**:
  - Tách mã nguồn nguyên khối thành 10 module độc lập chuyên trách:
    - `module/log_io.py`: Quản lý stream nén, I/O file an toàn, chuẩn hóa đường dẫn.
    - `module/extract_basic.py`: Bộ bóc tách cho IO Controller chuẩn (`SAF...`) và Chassis 2U.
    - `module/extract_chassis_5u.py`: Bộ bóc tách cho Dell 5U (`W47DG`, `7PNTN`).
    - `module/extract_rpc73.py`: Bộ bóc tách cho IOM RPC73 và 9D57G.
    - `module/extract_psu.py`: Bộ bóc tách cho PSU 2U (`DYJW5`) và 5U (`0R4C4`).
    - `module/extract_juno.py`: Bộ bóc tách cho Chassis 4U Juno/Oracle.
    - `module/extract_p61070.py`: Bộ bóc tách chuyên biệt cho HPE MSA P61070-001.
    - `module/extract_s1h41.py`: Bộ bóc tách chuyên biệt cho HPE MSA S1H41-62001.
    - `module/extract_s3t80.py`: Bộ bóc tách chuyên biệt cho HPE MSA S3T80-62001.
    - `module/extraction_workflows.py`: Điều phối quy trình trích xuất (Local, Remote qua Bridge, Batch).
    - `module/reporting.py`: Tổng hợp báo cáo, đối soát Golden Sample, xuất Cycle Time & chẩn đoán lỗi.
    - `module/cli_ui.py`: Điều hướng console UI, menu tương tác và hộp thoại native Windows.
    - `module/console_style.py`: Quản lý màu sắc ANSI console dùng chung.
  - Giữ vững 100% khả năng tương thích ngược hoàn toàn cho launcher và CLI entrypoint `extract_mfg_logs.py`.

### 🧪 Kiểm thử Tự động & Chất lượng (Testing & Quality)
- **Mở rộng Bộ Kiểm Thử (43 Unit Tests Pass)**:
  - Bổ sung các bộ test độc lập: `tests/test_7pntn_reports.py`, `tests/test_p61070_reports.py`, `tests/test_rpc73_reports.py`, `tests/test_s1h41_reports.py`, `tests/test_s3t80_reports.py`.
  - Toàn bộ 43 unit tests đều vượt qua (100% byte-for-byte SHA256 verified) đối chiếu mẫu chuẩn và các ca hồi quy.
- **Tích hợp XML Parser vào Python Runtime Nhúng**:
  - Bổ sung thư viện chuẩn `xml` vào `dist/python_runtime/Lib/xml` đảm bảo parser HPE hoạt động trơn tru trên mọi môi trường độc lập không cần Python ngoài.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.8.0` trên toàn bộ mã nguồn, launcher, tài liệu hướng dẫn và bản đóng gói phát hành.

---

## [v1.7.1] - 2026-11-03

### 🐛 Hiệu chỉnh & Sửa lỗi (Bug Fixes)
- **Hiệu chỉnh nguồn trích xuất Midplane VPD cho Chassis 5U Dell (`W47DG`)**:
  - `FW.txt` đọc 3 dòng `Midplane VPD structure`, `Midplane VPD CRC`, `Midplane CPLD` trực tiếp từ bước kiểm chứng sau ghi Step 07 (`vpd_validation`) thông qua `extract_chassis_5u_midplane_validation()`, thay vì đọc trạng thái trước khi ghi ở Step 02 (`check_and_load_fw_test`).
  - Chủ động kiểm tra tính toàn vẹn của block 3 dòng Midplane ở Step 07 và báo lỗi rõ ràng nếu thiếu dữ liệu; giữ nguyên 8 dòng Sled Element 0..3 Firmware từ Step 02, 8 địa chỉ SAS expander từ Step 07 và toàn bộ `VPD.txt`.
- **Kiểm thử Tự động (`tests/test_w47dg_fw.py`)**:
  - Bổ sung bộ unit test kiểm chứng đọc động giá trị `Midplane VPD structure` / `CRC` / `CPLD` từ Step 07 và từ chối fallback sang Step 02 khi Step 07 thiếu block.

### 📦 Phát hành
- Đồng bộ phiên bản `v1.7.1` trên toàn bộ mã nguồn, launcher, tài liệu và gói Portable ZIP.

---

## [v1.7.0] - 2026-11-02

### Nâng cấp
- Bảng log PASS/FAIL/RUN, thời gian bắt đầu và cập nhật cuối; chọn nhanh P/F/L/A hoặc dải số.
- Sơ đồ 3 Line, gợi ý Clipboard và lịch sử IP/SN; tái sử dụng SSH theo host, fail-fast và xuất `retry_failed.csv`.
- Mở thư mục `[O]`, copy đường dẫn `[C]`, tiếp tục tìm SN trên cùng máy; PSU 2U giữ thêm dòng hex `00a0:` (117 dòng).

### Sửa lỗi
- Yêu cầu chọn lại khi P/F không có gói khớp, không tự chuyển sang gói có kết quả khác.
- Co bảng cho terminal 80 cột và dùng danh sách ở cửa sổ hẹp để tránh xuống dòng sai cột.
- `--list-only` không thay đổi history; unit test sử dụng history tạm riêng.
- Đồng bộ launcher, tài liệu, requirements và metadata package lên v1.7.0.

## [v1.6.0] - 2026-10-15

### 🚀 Nâng cấp & Tính năng mới
- **Chạy Trực tiếp & Trích xuất Từ xa qua Liên kết Gián tiếp (`Indirect Bridge` — Menu `[1]` / `--ip` & `--sn`)**:
  - Tích hợp trọn vẹn phân hệ kết nối từ xa và cầu nối gián tiếp (`module/bridge.py`, `module/remote_fetcher.py`, `module/winrm_socket.py`, `module/winrm_bridge.ps1`, `module/config.py`, `module/ip_utils.py`) từ hệ sinh thái `seagate_log_downloader`.
  - Cho phép chạy trực tiếp trên máy kỹ sư dải mạng văn phòng (`172.21.*.*`), tự động định tuyến trực tiếp hoặc qua trạm cầu nối Jump-Host (`172.21.168.241` / `172.19.208.133`) tới toàn bộ trạm kiểm thử (`172.19.*.*`) qua kênh SSH `direct-tcpip` kèm cơ chế dự phòng tự động sang WinRM TCP Proxy.
  - Hỗ trợ nhập nhanh IP rút gọn 2 octet (`116.174` hoặc `116174` $\rightarrow$ `172.19.116.174`), tìm kiếm 1 hoặc nhiều Serial Number cùng lúc (`SN1, SN2`), và giới hạn số bản test mới nhất (`--latest`).
  - **Cơ chế Selective Fast Fetch**: Chỉ nén và tải các file văn bản nhẹ cần thiết cho phân tích (`debug.log`, `results.json`, `*.log`, `ctp_log_metadata.yaml`, `job.log`, `enc_logs/*`), tự động loại bỏ các thư mục nặng (`serial_logs/`, `sysinfo/`, `.journal.sqlite`, `results.html`), giúp tải và trích xuất hoàn tất chỉ trong **1–3 giây** và tự động dọn sạch thư mục tạm (hỗ trợ đường dẫn dài `\\?\` trên Windows).
  - Hỗ trợ cờ `--keep-raw-zip` để lưu thêm bản `.zip` đầy đủ của thư mục log vào `<App_Dir>/downloads/<IP>/` khi cần lưu trữ nguyên bản.
- **Lưu Báo cáo Tập trung trong Thư mục Ứng dụng (`<App_Dir>/reports/`)**:
  - Quy hoạch toàn bộ đường dẫn xuất mặc định của mọi chế độ (Remote IP+SN, Single Folder/Archive, Batch Subfolders, CSV Import, Cycle Time) về `<App_Dir>/reports/<Target_SN>/` và `<App_Dir>/reports/Cycle_Time_Summary.csv`.
- **Nâng cấp Bóc tách Log Lỗi VPD (`VPD rendering failed`)**:
  - Bổ sung cơ chế nhận diện điểm kết thúc dự phòng trong `extract_vpd()` và `extract_chassis_vpd()` khi bước `vpd_validation` bị dừng sớm bởi lỗi `VPD rendering failed` (ví dụ `EC(30005) VPD rendering failed for chassis FRU-REV`), đảm bảo vẫn xuất được báo cáo phần dữ liệu VPD đã chạy, cảnh báo `WARN` và tự động sinh `ERROR_SUMMARY.txt`.
- **Đóng gói Sẵn sàng Chạy (Self-Contained Portable Runtime)**:
  - Tích hợp sẵn `paramiko`, `cryptography`, `bcrypt`, `pynacl`, `cffi` cùng các thư viện chuẩn cần thiết vào `python_runtime` Portable.

---

## [v1.5.0] - 2026-10-14

### 🚀 Nâng cấp & Tính năng mới (Group 1 & Group 2)
- **Phân tích Cycle Time & Test Metadata Tự động + Xuất `Cycle_Time_Summary.csv` (Menu `[5]` / `--cycle-time`)**:
  - Tự động trích xuất `Test duration` (Wall-clock Cycle Time từ file `<unit>.log`), thời gian chạy Avocado (`results.json`), `Start_Time`, `End_Time`, `Station_ID`, `Employee_ID`, `Part_Number`, `Script_Name` và số lượng bước test (`Total`, `Pass`, `Fail`, `Error`, `Skip`).
  - Hiển thị trực tiếp cột `Cycle Time` trên bảng kết quả console sau mỗi lần trích xuất đơn lẻ hoặc hàng loạt.
  - Tự động xuất bảng tổng hợp `Cycle_Time_Summary.csv` (mã hóa `utf-8-sig` mở trực tiếp bằng Excel) phục vụ báo cáo hiệu suất dây chuyền (PE/IE).
  - Bổ sung chế độ chuyên biệt `[5]` trên Menu và cờ `--cycle-time` để quét nhanh thời gian test hàng loạt mà không cần trích xuất toàn bộ báo cáo FW/VPD.
- **Đọc Trực tiếp File Nén Log (`.zip`, `.tar.gz`, `.tgz`, `.tar.xz`)**:
  - Cho phép truyền trực tiếp đường dẫn file nén log vào cả chế độ đơn lẻ, quét thư mục hàng loạt và file CSV mà không cần giải nén thủ công ra ổ cứng.
  - Cơ chế **Selective Unpacking** chỉ giải nén các file log/metadata cần thiết vào bộ nhớ tạm và tự động bỏ qua các thư mục nặng không dùng đến (`serial_logs/`, `sysinfo/`, `.journal.sqlite`, `results.html`), giúp rút ngắn thời gian đọc file nén xuống chỉ còn 1–3 giây và tự động dọn sạch thư mục tạm sau khi xử lý.
  - Bổ sung thư viện chuẩn `lzma` và `bz2` vào `python_runtime` di động để giải nén trực tiếp các gói `obmcdump_*.tar.xz` của dòng 4U Juno.
- **Kiểm tra Toàn vẹn Báo cáo (Sanity & Completeness Guard)**:
  - Tự động kiểm tra số lượng file báo cáo kỳ vọng theo từng dòng sản phẩm (1 file cho 2U Chassis/PSU/RPC73, 2 file cho IO/5U Dell, 6 file cho 4U Juno) và đảm bảo dung lượng > 0 byte.
  - Tự động quét nội dung báo cáo để cảnh báo sớm (`WARN`) nếu xuất hiện các dòng `result: mismatch`, `-> mismatch`, `| FAIL |`, hoặc `FW mismatch`.
- **Tự động Chẩn đoán Nguyên nhân Lỗi (`ERROR_SUMMARY.txt` & `--diagnose`)**:
  - Khi phát hiện bước kiểm thử bị `FAIL` hoặc `ERROR` trong `results.json` (hoặc khi có cảnh báo mismatch / cờ `--diagnose`), công cụ tự động trích xuất tên bước lỗi, thời gian chạy, `fail_reason` và 15 dòng log lỗi cuối cùng từ `debug.log` của bước đó để ghi ra file `ERROR_SUMMARY.txt`.
- **Hộp thoại Chọn Thư mục/File Windows Gốc (`[B]` / `[F]`) & Phím tắt Sau Trích xuất (`[O]` / `[R]`)**:
  - Tại mọi bước nhập đường dẫn, hỗ trợ gõ `B` (chọn thư mục) hoặc `F` (chọn file nén `.zip`/`.tar.gz`) để mở hộp thoại Windows Explorer gốc thông qua PowerShell `.NET System.Windows.Forms` (hoạt động 100% trên Python Portable không cần `tkinter`).
  - Sau khi trích xuất xong, hiển thị thanh tác vụ nhanh: nhấn `[O]` mở ngay thư mục báo cáo vừa xuất trong Windows Explorer, `[R]` quay lại Menu chính để làm tiếp máy khác, hoặc `[Enter/Q]` để thoát.
- **Công cụ Đối soát Mẫu Chuẩn Golden Sample (Menu `[6]` / `--verify-sample`)**:
  - Đối chiếu tự động 100% Byte-for-Byte giữa thư mục báo cáo vừa trích xuất và thư mục mẫu chuẩn (Golden Sample) theo mã băm `SHA256`, dung lượng byte và số dòng; tự động in `unified_diff` nếu có bất kỳ dòng nào sai khác.
- **Xử lý Hàng loạt Đa luồng (`--workers`, mặc định 4 luồng)**:
  - Tích hợp hàng đợi đa luồng (`queue.Queue` + `threading.Thread`) kèm khóa đồng bộ hiển thị console (`_PRINT_LOCK`), tăng tốc độ trích xuất hàng loạt qua CSV hoặc quét thư mục mẹ lên gấp 3–4 lần.

---

## [v1.4.0] - 2026-10-13

### 🚀 Nâng cấp & Tính năng mới
- **Bổ sung hỗ trợ dòng Chassis Dell 5U84 (Part Number W47DG)**:
  - Tự động nhận diện cấu hình kiểm thử Dell 5U Chassis qua tên thư mục hoặc log chứa `W47DG`, `5U_Dell`, `5U84ENC`, `5U84NPCM`, `ASSY,CHAS,RKMNT,5U`.
  - Phân định thông minh giữa Chassis 2U tiêu chuẩn (`SGF...` xuất ra `<SN>.txt`) và Chassis 5U Dell (`SGF...` xuất ra bộ đôi `FW.txt` và `VPD.txt`).
  - Trích xuất chuẩn xác 100% byte-for-byte theo mẫu xuất xưởng của Dell 5U:
    1. **FW.txt** (21 dòng):
       - Khối 1: Thông tin Midplane VPD structure (`0x13`), CRC (`0xAA7722D1`), CPLD (`0x20`) trích xuất từ Step 02 (`check_and_load_fw_test` với expander firmware `6.0.0.54`).
       - Khối 2: 8 dòng firmware Sled 1 & Sled 2 Element 0..3 (`6.0.0.54`).
       - Khối 3: 8 dòng SAS addresses expander sắp xếp chuẩn từ `exp:0` đến `exp:7` từ Step 07 (`vpd_validation`).
    2. **VPD.txt** (216 dòng):
       - Section 1: VPD 16 (1) Midplane A hex dump (`0000:` đến `00c0:`) từ Step 07 với độ rộng chuẩn 71 ký tự.
       - Section 2: Reading customer VPD ID = 18 hex dump (`0000:` đến `00b0:`) từ Step 07.
       - Sections 3-10: 8 khối bảng hex diff Canister VPD 48 của các expander `exp:0` đến `exp:7` từ Step 06 (`write_vpd`), được chuẩn hóa header và địa chỉ hex (`0000:` đến `0070:` cho exp:0, `0000:` đến `0050:` cho exp:1..7).
       - Sections 11-17: 7 khối kết quả lệnh và so sánh `set_midplanevpd 2` đến `set_midplanevpd 8` từ Step 07.
       - Section 18: Bảng Customer VPD validation table đầy đủ từ `name: part_number` đến dòng `result: match` của `fru_description` (`ASSY,CHAS,RKMNT,5U84NPCM`).
- **Nâng cấp Cơ chế Nhận diện & Trích xuất Hàng loạt**:
  - Tích hợp nhận diện `Chassis 5U` vào bảng thống kê tổng hợp batch kết quả.
  - Cập nhật kịch bản mẫu CSV (`mau_danh_sach_log.csv`) bổ sung cấu hình dòng 5U Dell (`W47DG`).
  - Đảm bảo tính tương thích hồi quy 100% đối với toàn bộ các dòng sản phẩm hiện hữu (IO Controller chuẩn, IOM RPC73, Chassis 2U, Chassis 4U Juno, PSU 2U DYJW5, PSU 5U 0R4C4).

---

## [v1.3.1] - 2026-10-06

### 🚀 Nâng cấp & Tính năng mới
- **Tương thích Thực thi Từ xa & Môi trường Headless (WinRM / SSH / CI)**:
  - Nâng cấp kịch bản khởi chạy `Chay_Tool_Log.bat`: Tự động nhận diện phiên làm việc từ xa (WinRM, SSH, PowerShell Remoting, non-interactive CI), thực thi trực tiếp tại console hiện tại mà không tạo cửa sổ process ngầm bị cô lập (`start ""`).
  - Loại bỏ hoàn toàn sự cố thoát đột ngột (zero output) khi chạy `.\Chay_Tool_Log.bat` qua WinRM/SSH trên máy trạm Windows Server/Windows 10/11 xưởng.
  - Tự động bỏ qua lệnh `pause` khi chạy có tham số CLI hoặc trong phiên remote/không có desktop session (`SESSIONNAME`).
- **Xử lý An toàn Dòng Nhập Stdin & Ngăn ngừa EOFError**:
  - Tích hợp hàm `safe_input` và kiểm tra `sys.stdin.isatty()` cho cơ chế chọn phím nhanh `get_single_key_choice`.
  - Hỗ trợ truyền dữ liệu qua đường ống (piped input, vd: `echo 4 | Chay_Tool_Log.bat`), tự động chọn mặc định khi gặp EOF mà không crash.
- **Tách biệt và Chuẩn hóa Cấu trúc Dự án**:
  - Di chuyển toàn bộ mã nguồn, tài liệu, kịch bản đóng gói và lịch sử Git sang workspace phát triển chuyên dụng (`D:\OS-Software\OneDrive\OpenClaw_Workspace\JA_PROJECT\PROJECT_PY\JA_MFG_Log_Extractor`).
  - Giải phóng thư mục dữ liệu sản xuất `D:\JA_TESTER\LOGS_ANL`, chỉ lưu trữ dữ liệu log thô và báo cáo trích xuất theo đúng nghiệp vụ kiểm thử.

---

## [v1.3.0] - 2026-10-05

### 🚀 Nâng cấp & Tính năng mới
- **Bổ sung hỗ trợ dòng PSU 5U 0R4C4 (Dell ME4)**:
  - Tự động nhận diện dòng nguồn 5U (Part Number `0R4C4`, FRU Description `PWR SPLY,5U,ME4`, bus=32 addr=15h/17h).
  - Trích xuất báo cáo kết hợp hoàn chỉnh `Controller FW, Drive FW, Serial Number Tracking & Test History.txt` (đúng 116 dòng) cho cả `PMV...` psu0 (PCM 1) và psu1 (PCM 2) với độ chính xác 100% byte-for-byte.
  - Phân loại và hiển thị linh hoạt dòng sản phẩm trên giao diện console và bảng tổng hợp: `PSU 5U (0R4C4)` vs `PSU 2U (DYJW5)`.
- **Sửa lỗi quét thư mục hàng loạt (Batch Folder Scan Fix)**:
  - Khắc phục sự cố bộ nhận diện thư mục log trực tiếp khiến `scan_parent_folder_for_logs` nhận nhầm thư mục mẹ là trạm log đơn lẻ do tìm kiếm đệ quy `test-results`.
  - Hỗ trợ quét tự động trơn tru toàn bộ danh mục test log 5U PSU và các dòng thiết bị khác.
- **Cập nhật File CSV Mẫu**:
  - Bổ sung đường dẫn mẫu của cả PSU 5U (`0R4C4`) và PSU 2U (`DYJW5`) vào file CSV mẫu (`mau_danh_sach_log.csv`).

---

## [v1.2.0] - 2026-10-05

### 🚀 Nâng cấp & Tính năng mới
- **Bổ sung hỗ trợ dòng 2U PSU DYJW5 (Dell ME4)**:
  - Tự động nhận diện cấu hình kiểm thử PSU DYJW5 qua tên thư mục chứa `DYJW5` hoặc qua cấu hình `sn_pn_dict` / `psu0` / `PCM 1` trong Step 07.
  - Tự động phân định `psu0` (PCM 1) hoặc `psu1` (PCM 2) tương ứng với từng Serial Number mục tiêu (`PMV1104029G...`).
  - Trích xuất báo cáo kết hợp hoàn chỉnh `Controller FW, Drive FW, Serial Number Tracking & Test History.txt` (116 dòng) khớp 100% byte-for-byte với mẫu xuất xưởng:
    1. **PCM Firmware & VPD CRC** (Step 06 `write_vpd`): 6 dòng thông tin firmware, cấu trúc VPD và mã băm CRC của cả 2 bộ PCM 1 & PCM 2.
    2. **VPD Raw Hex Dump** (Step 06 `write_vpd`): Bóc tách bảng hex dump từ bảng so sánh sau nạp VPD (VPD 40 cho `psu0` hoặc VPD 41 cho `psu1`), trích xuất dải offset `0000:` đến `0050:`.
    3. **Customer VPD Hex Dump** (Step 07 `vpd_validation`): Trích xuất bảng hex dump VPD 60 (cho `psu0`) hoặc VPD 61 (cho `psu1`), trích xuất dải offset `0000:` đến `0090:`, phân cách dòng trắng và dải `0360:` đến `0390:`.
    4. **Customer VPD Validation Table** (Step 07 `vpd_validation`): 84 dòng bảng kiểm thử customer VPD từ `Checking psu0/psu1 customer VPD` đến dòng `result: match` của thuộc tính `fru_description`.
- **Nâng cấp Regex Nhận diện Serial Number**:
  - Bổ sung nhận diện tiền tố Serial Number dòng PSU (`PM[A-Z0-9]{10,}`), cho phép tự động quét và nhận diện đồng thời cả 2 Serial Number PSU (`psu0` và `psu1`) trong tên thư mục log.
  - Hỗ trợ menu chọn nhanh 1-chạm hiển thị rõ `(psu0 / PCM 1)` và `(psu1 / PCM 2)`.

---

## [v1.1.0] - 2026-10-05

### 🚀 Nâng cấp & Tính năng mới
- **Bổ sung hỗ trợ dòng IOM RPC73**:
  - Tự động nhận diện loại log IOM RPC73 khi khối `|0608|VPD 49 (1) - Canister Customer ...` trong bước `vpd_validation` chứa chuỗi `RPC73`.
  - Tự động bóc tách và tạo báo cáo tích hợp `FW_VPD.txt` gồm 4 phần chuẩn:
    1. **Canister Firmware**: Bóc tách 9 dòng thông tin Canister firmware (từ `Canister firmware` đến `Canister CPLD`) trong Step 2 (`check_and_load_fw_test`) theo đúng bộ điều khiển `ctrla` (`/dev/sg1`) hoặc `ctrlb` (`/dev/sg2`).
    2. **FW Match**: Bóc tách 30 dòng (6 khối) đối chiếu firmware PCD trong Step 2 theo đúng component controller tương ứng.
    3. **VPD 49 Hex Dump**: Trích xuất 15 dòng hex dump của Canister Customer VPD trong Step 7 (`vpd_validation`) gồm header, dải offset `0000:` đến `00a0:`, và 2 dòng `0360:` / `0370:`, tự động ánh xạ đúng Serial Number của canister.
    4. **Customer VPD Validation**: Trích xuất 83 dòng bảng kiểm thử customer VPD trong Step 7 kết thúc tại `|3993|result: match` của khối `fru_description`.
- **Cơ chế định vị Step 2 thông minh**:
  - Tự động quét và chọn đúng bước `check_and_load_fw_test` có chứa thông tin `Canister firmware` (Step 02), loại trừ các bước kiểm tra FW phụ không chứa log canister.
- **Tự động nhận diện Controller từ VPD 49**:
  - Cho phép xác định vai trò `ctrla` / `ctrlb` trực tiếp từ dữ liệu Serial Number nhúng trong hex dump của VPD 49, đảm bảo độ chính xác tuyệt đối ngay cả khi cấu trúc tên thư mục bị thay đổi.

---

## [v1.0.0] - 2026-09-29

### 🚀 Nâng cấp & Tính năng mới
- **Hỗ trợ toàn diện 3 dòng sản phẩm**:
  - **IO Controller (`SAF...`)**: Tự động nhận diện vai trò `ctrla` / `ctrlb` dựa theo vị trí SN trong tên thư mục log raw. Trích xuất chính xác `FW.txt` và `VPD.txt`.
  - **Chassis 2U (`SGF...`)**: Trích xuất file báo cáo tổng hợp `<SN>.txt` gồm 4 khối chuẩn (Midplane structure, Midplane VPD, Customer VPD hex dump và fru_description).
  - **Chassis 4U Juno (`FVB...`)**: Trích xuất bộ 6 file báo cáo tiêu chuẩn: `FW.txt`, `GETVPD.txt`, `VER.txt`, `VPD.txt`, `Restore Default.txt`, `Provisioning State.txt`.
- **Đồng bộ hóa Timestamp & Ghép cặp chu kỳ test**:
  - Lệnh `GETVPD` và `VER` trong log 4U được ghép cặp chính xác theo cùng chu kỳ test (sai lệch miligiây) thông qua định danh `gemcli_*__test_<timestamp>`.
  - Tự động bóc tách và giải nén file log tiện ích `uut_list_utility_logs.log` trực tiếp từ file nén `.tar.gz` trong thư mục `enc_logs/obmcdump_*/`.
- **Bảo toàn khối số dòng kiểm toán (`|XXXX|`)**:
  - Hỗ trợ lưu giữ nguyên vẹn tiền tố số dòng ở đầu các file `VPD.txt` và `Restore Default.txt` phục vụ đối soát MES.
- **Định tuyến đường dẫn xuất báo cáo thông minh (Smart Export Routing)**:
  - Tự động lưu file vào thư mục mang tên "SN tương ứng" bên trong thư mục mẹ của log đầu vào (`<Parent_Dir>/<Target_SN>/`).
  - Tích hợp cơ chế phát hiện và chống lồng lặp 2 lần tên SN (`Anti-nesting guard`).
  - Hỗ trợ đường dẫn Windows siêu dài (`\\?\` prefix) vượt qua giới hạn 260 ký tự `MAX_PATH`.
- **Giao diện đa chế độ & Trình khởi chạy 1-chạm**:
  - Cung cấp 4 chế độ làm việc: Xử lý đơn lẻ, Quét tự động cây thư mục cha, Nhập danh sách từ CSV/TXT, và Tạo file CSV mẫu.
  - File khởi chạy `Chay_Tool_Log.bat` thông minh tự động thích ứng: Windows Terminal (`wt.exe`) ➔ PowerShell ➔ CMD.

### 🐛 Sửa lỗi & Tối ưu hóa
- Xử lý tương thích đa dạng cấu trúc thư mục kiểm thử: `latest/test-results`, `job-*/test-results`, hoặc `test-results` trực tiếp.
- Khắc phục triệt để lỗi đường dẫn bị lệch cấp thư mục khi input truyền vào thư mục con `latest` hoặc `job-*`.
- Đảm bảo 100% khớp từng byte đối soát với mẫu tiêu chuẩn xuất xưởng.

### 📦 Phát hành
- Đồng bộ version `1.0.0+1` trên toàn bộ hệ sinh thái: `extract_mfg_logs.py`, `Chay_Tool_Log.bat`, `ABOUT.txt`, `README.md`, `CHANGELOG.md`, `USERGUIDE.md`, `RELEASE_NOTES.md`.
