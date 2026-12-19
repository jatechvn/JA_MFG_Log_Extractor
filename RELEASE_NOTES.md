TAG=v1.9.1
TITLE=JA_MFG_Log_Extractor v1.9.1 — Tích hợp CloudMES Login & Tự động Tra IP Máy Test từ SN (Web UI + Headless CLI)
BODY=
## JA_MFG_Log_Extractor v1.9.1 — Tích hợp CloudMES Login & Tự động Tra IP Máy Test

Bản phát hành **v1.9.1** tích hợp hoàn chỉnh **CloudMES Login & Auto-IP Resolution** (0 dependency ngoài) vào cả Web UI và Headless CLI, cho phép tra cứu tự động IP máy test từ Serial Number mà không cần nhớ địa chỉ trạm.

### 🌟 Điểm nổi bật trong v1.9.1:
- **Tích hợp CloudMES Backend Stdlib (`module/mes_client.py`, `module/mes_browser.py`, `module/web_handlers_mes.py`)**:
  - Hỗ trợ 3 phương thức đăng nhập: `SSO`, `CLOUDMES` (+ Captcha), và `BROWSER` (tự động mở Chrome/Edge hoặc bắt tab `vncmes.ces.myfiinet.com` qua CDP + WebSocket RFC-6455 stdlib để lấy token).
  - Lưu phiên an toàn tại `reports/.mes_session.json` (mã hóa DPAPI Windows cho `saved_password`, không lộ token/password qua API), tự động đăng nhập lại ngầm khi gặp HTTP 401.
  - `parse_testhost_to_ip()` ánh xạ chính xác hostname xưởng (`vnmctp116188` -> `172.19.116.188`, `vnmctp188`, `fvnmbft11611`, `vnmctp11699`, IPv4, UNC path).
  - `resolve_sn_test_host()` ưu tiên bản ghi `PASS` mới nhất khớp stage mặc định (`jbod_cto` / `rbod_fin2`), sau đó fallback PASS mới nhất / bản mới nhất.
  - Phân quyền LAN: Mọi máy trong LAN dùng chung phiên MES để tra IP và tìm log; chỉ Localhost hoặc Admin mới được đăng nhập/đăng xuất/browser-sync MES.
- **Web UI (`RemoteTab`, `HeaderBar`, `MesLoginModal`)**:
  - Nút `MES` trên `HeaderBar` mở modal đăng nhập & quản lý phiên MES.
  - Hỗ trợ **bỏ trống ô IP** trên `RemoteTab` (chạy 2 pha SSE: `mes_resolve` -> `search`) hoặc bấm nút **Tra IP MES**, hiển thị badge `MES: <host> • <stage> • <result>`.
- **Headless CLI (`--mes-auto`, `--mes-login-browser`)**:
  - Bổ sung `--mes-auto` (tự động kích hoạt khi truyền `--sn` không kèm `--ip`/local flags) và `--mes-login-browser`.
- **Bộ Kiểm Thử Toàn Diện (175/175 Unit Tests Pass + Vite Build)**:
  - Bổ sung `tests/test_mes_client.py` (14 tests) và 3 tests MES trong `tests/test_web_api.py`, đạt 175/175 OK.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.1_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI qua dòng lệnh.
