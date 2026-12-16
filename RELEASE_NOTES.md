TAG=v1.8.6
TITLE=JA_MFG_Log_Extractor v1.8.6 — Hỗ trợ Dell 2U24 (TYNP0/W7DDK), Chuẩn hóa thư mục <PN>_<SN> & Tên tệp Type-A (104 Unit Tests)
BODY=
## JA_MFG_Log_Extractor v1.8.6 — Dell 2U24 (TYNP0/W7DDK), Chuẩn hóa `<PN>_<SN>` & Tên tệp Type-A

Bản cập nhật **v1.8.6** bổ sung hỗ trợ cho **Dell Chassis 2U24 (`TYNP0` / `W7DDK`)**, đồng thời chuẩn hóa toàn diện cấu trúc thư mục xuất báo cáo **`<PN>_<SN>`** và quy tắc đặt tên tệp **Type-A** trên toàn bộ hệ sinh thái thiết bị, nâng tổng số bài kiểm thử tự động lên **104 Unit Tests** đạt 100% tỷ lệ vượt qua.

### 🌟 Điểm nổi bật trong v1.8.6:
- **Hỗ trợ Dell Chassis 2U24 (`TYNP0` / `W7DDK`)**:
  - Mở rộng `module/extract_chassis_2u12.py` tái sử dụng bộ phân tích VPD 18 dùng chung, xuất `<SN>.txt` (126 dòng, CRLF, không có dòng trống cuối file) từ Step 07 `vpd_validation` kèm đối chiếu chéo `serial_number`.
- **Chuẩn hóa Thư mục `<PN>_<SN>` & Tên tệp Báo cáo Type-A**:
  - Toàn bộ chế độ xuất báo cáo mặc định lưu vào `<App_Dir>/reports/<PN>_<Target_SN>/` (tự động fallback `<Target_SN>/` nếu không xác định được PN).
  - Tên tệp báo cáo gắn liền Serial Number theo chuẩn Type-A:
    - Nhóm 1 tệp: `<SN>.txt` (2U, 2U12, 2U24, Fan 5U, IOM RPC73/9D57G/6GHWJ/XR0PC, PSU)
    - Nhóm 2 tệp: `FW_<SN>.txt`, `VPD_<SN>.txt` (IO chuẩn, Chassis 5U)
    - Nhóm HPE MSA: `FW_<SN>.txt`, `FW_RAW_<SN>.md`
    - Nhóm Juno 4U: `FW_<SN>.txt`, `VPD_<SN>.txt`, `GETVPD_<SN>.txt`, `VER_<SN>.txt`, `Restore_Default_<SN>.txt`, `Provisioning_State_<SN>.txt`
  - `compare_with_golden_sample()` hỗ trợ đối chiếu trực tiếp Type-A và tự động ánh xạ ngược với các thư mục Golden Sample đặt tên kiểu cũ.
- **Bộ Kiểm Thử Tự Động Toàn Diện (104/104 Unit Tests Pass)**:
  - Bổ sung `tests/test_chassis_2u24_tynp0.py` (4 tests) và `tests/test_naming_conventions.py` (4 tests), cập nhật các assertion đường dẫn/tên tệp trên toàn bộ 13 test suites liên quan.

### 🌐 Phân hệ Kế thừa Toàn vẹn:
- Trích xuất từ xa trực tiếp hoặc qua Indirect Bridge `172.21.168.241` -> `172.19.*.*`.
- Selective Fast Fetch hoàn tất trong 1–3 giây.
- Bảng lọc PASS/FAIL, phân tích Cycle Time, đối soát Golden Sample, và xử lý batch đa luồng.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.8.6_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có (điền thông tin xác thực SSH/Bridge nếu dùng tính năng Remote), và nhấp đúp vào `Chay_Tool_Log.bat` hoặc thực thi qua dòng lệnh. Giữ lại cấu hình và dữ liệu `reports/` và `downloads/` đang dùng khi cập nhật. Xem chi tiết tại `USERGUIDE.md` và `README.md`.
