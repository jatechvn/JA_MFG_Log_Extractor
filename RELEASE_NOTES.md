TAG=v1.9.2
TITLE=JA_MFG_Log_Extractor v1.9.2 — Bảo mật CloudMES (DPAPI + TLS), Sơ đồ 82 trạm (Line 1–4 + JUNO), Dán nhanh SN & Tải Báo cáo ZIP
BODY=
## JA_MFG_Log_Extractor v1.9.2 — Bảo mật CloudMES, Sơ đồ 82 Trạm & Tải Báo cáo ZIP

Bản phát hành **v1.9.2** gia cố toàn diện **bảo mật & độ tin cậy CloudMES** (DPAPI token/cookie, tách file phiên ra `%LOCALAPPDATA%`, bật TLS mặc định, chuẩn hóa mốc thời gian hiệu lực), cập nhật **Sơ đồ 82 trạm (`ctp-line-map` v2.2.0)**, bổ sung **nút dán nhanh SN `📋`**, **cuộn mượt xuống kết quả**, **tải nhanh & tải hàng loạt báo cáo `.zip`**, và hoàn thiện **đa ngôn ngữ VI/EN/ZH**.

### 🌟 Điểm nổi bật trong v1.9.2:
- **Bảo mật & Độ tin cậy CloudMES (`module/mes_client.py`, `module/web_handlers_reports.py`)**:
  - Di chuyển tệp phiên mặc định sang `%LOCALAPPDATA%\JA_MFG_Log_Extractor\mes_session.json` (tự động migrate & xóa file cũ), mã hóa DPAPI cho cả `token_enc` và `cookie_enc`, chặn đọc/liệt kê mọi file/thư mục ẩn (`.` prefix, HTTP 403) trong `/api/reports`.
  - Bật xác thực TLS mặc định (`CERT_REQUIRED` + `check_hostname=True`), hỗ trợ `JA_MES_CA_BUNDLE` cho CA nội bộ.
  - Chuẩn hóa 1 mốc thời gian hiệu lực duy nhất (`_extract_effective_ts()`), hiển thị `matched_criteria` / `latest_other_note`, và chống ghi đè thao tác đang nhập khi tra MES.
- **Sơ đồ 82 Trạm (`ctp-line-map` v2.2.0) & Dán nhanh SN (`📋`)**:
  - Cập nhật `STATION_LINES` 4 cột (`Line 1–4` + `JUNO` đặt dưới `Line 4`), mặc định `all` quét 54 trạm active (`Line 1–3 + JUNO`), bổ sung phạm vi `line4`, `juno`, `line1-4`, `all82`.
  - Nút dán nhanh `📋` tại từng hàng IP–SN (`Click` thay thế, `Ctrl+Click`/`Shift+Click` nối thêm), tự chuẩn hóa danh sách SN dán từ Excel.
- **Tải nhanh & Tải toàn bộ Báo cáo `.zip` + Cuộn mượt + Đa ngôn ngữ VI/EN/ZH**:
  - Thêm `GET /api/reports/download` & `POST /api/reports/download-batch` (stdlib `zipfile`, giới hạn 100 MB, chặn dotfile/traversal 403) cùng nút `[⬇]` và **`Download All (.zip)`** trên `RemoteTab`, `FleetTab`, `LocalBatchTab`.
  - Cuộn mượt ease-out quartic `720ms` kèm `.results-highlight` khi trích xuất SSE hoàn tất; chuyển 100% chuỗi giao diện sang `t(lang, ...)`.
- **Bộ Kiểm Thử Toàn Diện (176/176 Unit Tests Pass + Vite Build)**:
  - Toàn bộ 176 unit tests (bao gồm 16 tests Web API & tải ZIP) đạt 100% OK.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.2_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI qua dòng lệnh.
