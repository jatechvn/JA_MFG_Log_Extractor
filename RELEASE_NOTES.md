TAG=v1.8.5
TITLE=JA_MFG_Log_Extractor v1.8.5 — Chuẩn hóa độc lập Dell IOM XR0PC (`6GHWJ` & `XR0PC`) & 96 Unit Tests
BODY=
## JA_MFG_Log_Extractor v1.8.5 — Chuẩn hóa độc lập Dell IOM XR0PC & 96 Unit Tests

Bản cập nhật **v1.8.5** tách chuẩn và hoàn thiện định dạng báo cáo riêng biệt cho dòng **Dell Controller IOM `XR0PC`** tách biệt với `6GHWJ`, đồng thời mở rộng bộ kiểm thử tự động lên **96 Unit Tests** đạt 100% tỷ lệ vượt qua.

### 🌟 Điểm nổi bật trong v1.8.5:
- **Chuẩn hóa Độc lập cho Dell Controller IOM `XR0PC`**:
  - Phân tách nhận diện `IOM XR0PC` (`XR0PC` / `0XR0PC` / `DH-XR0PC`) với `IOM 6GHWJ` xuyên suốt pipeline (`extract_iom_6ghwj.py`, `extraction_workflows.py`, `reporting.py`, `cli_ui.py`, `extract_mfg_logs.py`).
  - Xuất `FW_VPD.txt` (148 dòng, CRLF, không có dòng trống cuối file) với mapping `/dev/sg1`/`/dev/sg2` -> `ctrla`/`ctrlb`, giữ nguyên timestamp gốc ở các khối `FW match: Component: <ctrl>`, dòng 40 trống sạch (`""`), `VPD 49 (1) - Canister Customer` và đầy đủ bảng `Checking <ctrl> customer VPD (ID = 49)` tới hết `fru_description`.
  - Bảo toàn 100% byte đầu ra của `IOM 6GHWJ` (`SAFVN26468368F9`).
- **Bộ Kiểm Thử Tự Động Toàn Diện (96/96 Unit Tests Pass)**:
  - Bổ sung 3 tests mới trong `tests/test_iom_xr0pc_reports.py`, nâng tổng số lên 96 tests vượt qua 100% byte-for-byte SHA256.

### 🌐 Phân hệ Kế thừa Toàn vẹn:
- Trích xuất từ xa trực tiếp hoặc qua Indirect Bridge `172.21.168.241` -> `172.19.*.*`.
- Selective Fast Fetch hoàn tất trong 1–3 giây.
- Bảng lọc PASS/FAIL, phân tích Cycle Time, đối soát Golden Sample, và xử lý batch đa luồng.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.8.5_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có (điền thông tin xác thực SSH/Bridge nếu dùng tính năng Remote), và nhấp đúp vào `Chay_Tool_Log.bat` hoặc thực thi qua dòng lệnh. Giữ lại cấu hình và dữ liệu `reports/` và `downloads/` đang dùng khi cập nhật. Xem chi tiết tại `USERGUIDE.md` và `README.md`.
