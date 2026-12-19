TAG=v1.9.0
TITLE=JA_MFG_Log_Extractor v1.9.0 — Giao diện Web UI Mặc định (React + Stdlib SSE), Phân quyền Admin/LAN, Parser Dải IP/SN & Tái cấu trúc Module Phẳng
BODY=
## JA_MFG_Log_Extractor v1.9.0 — Web UI Mặc định, Python Web Backend & Kiến trúc Module Phẳng

Bản phát hành **v1.9.0** là cột mốc nâng cấp kiến trúc toàn diện của **JA_MFG_Log_Extractor**, chuyển đổi từ giao diện console sang **Web UI hiện đại mặc định** (React 18 + Vite 5 + TypeScript) kết nối **Python Web Backend stdlib (0 dependency, SSE)**, đồng thời bảo toàn 100% chế độ Headless CLI và toàn bộ bộ trích xuất thiết bị.

### 🌟 Điểm nổi bật trong v1.9.0:
- **Giao diện Web UI Hiện đại Mặc định (`web/`)**:
  - Chạy `Chay_Tool_Log.bat` hoặc `extract_mfg_logs.py` (không cờ) tự động mở Web UI tại `http://127.0.0.1:8765` (mặc định bind `0.0.0.0:8765` chia sẻ LAN kèm badge copy nhanh IP LAN, hoặc truyền `--local-only`).
  - Đầy đủ 5 phân hệ: **Remote** (nhiều hàng IP–SN `+`/`-`, bản đồ trạm tương tác `Click`/`Ctrl+Click`/`Shift+Click`), **Fleet Scan** (quét đa trạm), **Local / Batch**, **Reports** (xem tệp, tô màu cú pháp log kiểu VS Code, Golden Sample Diff cấu trúc `+`/`-`), **Cycle Time**.
  - Hỗ trợ header 1 hàng cố định co icon mượt khi thu hẹp, Light/Dark theme, chế độ `lite`, đa ngôn ngữ `VI / EN / ZH`, `Ctrl+K` Command Palette.
- **Python Web Backend 0 Dependency (`module/web_*.py`) & Phân quyền Admin/LAN**:
  - `module/web_server.py`, `web_jobs.py`, `web_auth.py`, `web_handlers_system.py`, `web_handlers_reports.py`, `web_handlers_work.py` sử dụng hoàn toàn thư viện chuẩn Python (`ThreadingHTTPServer` + SSE pub/sub + PBKDF2-HMAC-SHA256).
  - Bảo vệ Admin (`FT`/`123`) khi xem/chỉnh sửa `config.json`, che rỗng mật khẩu ở API, tự động bật `lan_mode` chặn `403` Explorer/Clipboard/Browse đối với máy khách từ xa.
- **Bộ Phân tích Dải IP & SN Thông minh**:
  - Hỗ trợ cú pháp danh sách (`,`, `;`) và dải (`~`, `..`, ` - `) cho cả IP (`188 ~ 190`, `116.188..190`) và SN (`1VAD4YB005 ~ 008`, `SAFVN26468368EA ~ EC`).
- **Tái Cấu trúc Module Phẳng & Gỡ `cli_ui.py` (Đợt 0–4)**:
  - Phá vòng import chéo 10 module MSA 2070 (`msa2070_common`, `msa2070_cli_render`, `msa2070_raw_render`), tách `parser_registry`, `remote_workflow`, `batch_workflow`, `fleet_engine`, `remote_commands`, `log_table_format`, `extract_chassis_5u_f8jvr`.
  - Rút gọn `extract_mfg_logs.py` còn `319` LOC, bổ sung `docs/FEATURE_MAP.md`, tự động đóng gói `web/dist/` + stdlib `http/` & `html/` vào Portable ZIP.
- **Bộ Kiểm Thử Toàn Diện (158/158 Unit Tests Pass + Vite Build)**:
  - Bổ sung `tests/test_parser_registry.py` (5), `tests/test_range_parsing.py` (6), `tests/test_web_api.py` (8), đạt 158/158 OK.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.0_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI qua dòng lệnh.
