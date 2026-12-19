TAG=v1.8.8
TITLE=JA_MFG_Log_Extractor v1.8.8 — Bộ Controller HPE MSA (P61070/P61071/P61073/P71558), Lọc Log Thông minh & Quét Đa Trạm (--fleet-scan)
BODY=
## JA_MFG_Log_Extractor v1.8.8 — Bộ Controller HPE MSA, Lọc Log Thông minh & Quét Đa Trạm

Bản cập nhật lớn **v1.8.8** hoàn thiện trọn bộ 4 dòng **Controller / IOM HPE MSA 2070** theo chuẩn 7 lệnh FAIR Rev J (`P61070-001`, `P61071-001`, `P61073-001`, `P71558-001`), đồng thời bổ sung hệ thống **Lọc Log Thông minh** (đọc `PASS`/`FAIL`/`RUN` trong `.zip` từ xa, `--stage`, `--status`, `--download-only`, cột `Công đoạn`, dedup `--batch-dir`, Selective Fast Fetch theo công đoạn) và **Quét Đa Trạm Tự Động (`--fleet-scan` / Menu `[8]`)** dùng `BridgeSessionPool`, nâng tổng số bài kiểm thử lên **145 Unit Tests** đạt 100%.

### 🌟 Điểm nổi bật trong v1.8.8:
- **Hoàn thiện 4 Dòng Controller / IOM HPE MSA 2070 (Chuẩn 7 Lệnh FAIR)**:
  - `P61070-001` (16G FC): Nâng cấp từ 5 lệnh lên đủ 7 lệnh FAIR Rev J giữ cả Controller A & B, Midplane, PSU, Slots và `show certificates` A & B.
  - `P61071-001` (10/25GbE iSCSI): Hỗ trợ 7 lệnh FAIR kèm khối 11 trường `Port Details` cho cổng iSCSI.
  - `P61073-001` (12Gb SAS): Hỗ trợ 7 lệnh FAIR kèm cổng SAS `Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes`.
  - `P71558-001` (32G FC): Hỗ trợ 7 lệnh FAIR chuẩn layout `S3T80-62001` kèm 32Gb FC ports.
- **Lọc Log Thông minh & Tải Gói Gốc (`--stage`, `--status`, `--all-logs`, `--download-only`)**:
  - Mặc định ưu tiên công đoạn `rbod_fin2`/`jbod_cto` và kết quả `PASS` mới nhất (hỗ trợ cấu hình `log_filter`, phím `S` hiện gói ẩn, cột `Công đoạn`, fallback 2 tầng an toàn).
  - Tự động đọc trạng thái `PASS`/`FAIL`/`RUN` bên trong `.zip` từ xa (Linux `unzip -p` / Windows `ZipFile` read-only).
  - Tối ưu Selective Fast Fetch theo công đoạn và khử trùng `--batch-dir` theo SN.
- **Quét Đa Trạm Tự Động (`--fleet-scan` / Menu `[8]`)**:
  - `module/fleet_scanner.py` + `BridgeSessionPool` thread-safe cho phép quét tìm SN đồng thời qua nhiều trạm (Line 1–3, theo Line hoặc dải IP), tự động quét bù lỗi kênh thoáng qua.
- **Bộ Kiểm Thử Tự Động Toàn Diện (145/145 Unit Tests Pass)**:
  - Bổ sung 35 unit tests mới (`test_p71558_reports.py`, `test_p61071_reports.py`, `test_p61073_reports.py`, `test_remote_log_filter.py`, `test_package_b_features.py`, `test_fleet_scanner.py`).

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.8.8_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có (điền thông tin xác thực SSH/Bridge nếu dùng tính năng Remote), và nhấp đúp vào `Chay_Tool_Log.bat` hoặc thực thi qua dòng lệnh. Giữ lại cấu hình và dữ liệu `reports/` và `downloads/` đang dùng khi cập nhật. Xem chi tiết tại `USERGUIDE.md` và `README.md`.
