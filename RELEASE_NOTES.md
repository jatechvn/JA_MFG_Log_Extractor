TAG=v1.8.7
TITLE=JA_MFG_Log_Extractor v1.8.7 — Hỗ trợ HPE MSA 2U Drive Enclosure (S1H54-62001 & S1H55-62001) & 110 Unit Tests
BODY=
## JA_MFG_Log_Extractor v1.8.7 — HPE MSA 2U Drive Enclosure (`S1H54-62001` & `S1H55-62001`)

Bản cập nhật **v1.8.7** bổ sung hỗ trợ cho dòng **HPE MSA 2U 12d Drive Enclosure (`S1H54-62001` / `S1H54A` & `S1H55-62001` / `S1H55A`)**, khắc phục tình trạng gói log JBOD CTO bị nhận nhầm sang nhánh PSU và nâng tổng số bài kiểm thử tự động lên **110 Unit Tests** đạt 100% tỷ lệ vượt qua.

### 🌟 Điểm nổi bật trong v1.8.7:
- **Hỗ trợ HPE MSA 2U Drive Enclosure (`S1H54-62001` & `S1H55-62001`)**:
  - Thêm module `module/extract_s1h54.py` (`Chas S1H54` & `Chas S1H55`) và đấu nối ưu tiên trước `is_psu` / `is_chassis_2u`.
  - Xuất `<SN>.txt` (181 dòng, CRLF, không có CRLF cuối file) vào `<PN>_<SN>/` đúng thứ tự 12 khối Section 4 Mini FAIR trang 2–4: tóm tắt FW 23 dòng từ Step 07, `VPD 16` (`AFTER` + `BEFORE` diff `0000..00b0`) từ Step 06, `VPD 18` & `VPD 19` (`0000..00a0` + `0300..0370`), 2× `VPD 49` (`0000..00a0` + `0360..0370`), `VPD 60` & `VPD 61` (`0000..00a0` + `0360..0380`) từ Step 07, cùng `VPD 40`, `VPD 41` (`0000..0060`) và 2× `VPD 48` (`0000..0050`) cắt cột trái từ Step 06, đối chiếu chéo `customer_sn`/`tla_sn` trước khi ghi.
- **Bộ Kiểm Thử Tự Động Toàn Diện (110/110 Unit Tests Pass)**:
  - Bổ sung `tests/test_s1h54_reports.py` (6 tests cho `S1H54-62001` và `S1H55-62001`), nâng tổng số lên 110 tests vượt qua 100% byte-for-byte SHA256.
  - Kiểm chứng thực địa trên cả `1VAD59B008` (`S1H54-62001`) và `1VAD59B00M` (`S1H55-62001`) qua folder, auto-SN, `.zip` và `--cycle-time`.

### 🌐 Phân hệ Kế thừa Toàn vẹn:
- Trích xuất từ xa trực tiếp hoặc qua Indirect Bridge `172.21.168.241` -> `172.19.*.*`.
- Selective Fast Fetch hoàn tất trong 1–3 giây.
- Thư mục `<PN>_<SN>`, tên tệp Type-A, bảng lọc PASS/FAIL, phân tích Cycle Time, đối soát Golden Sample, và xử lý batch đa luồng.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.8.7_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có (điền thông tin xác thực SSH/Bridge nếu dùng tính năng Remote), và nhấp đúp vào `Chay_Tool_Log.bat` hoặc thực thi qua dòng lệnh. Giữ lại cấu hình và dữ liệu `reports/` và `downloads/` đang dùng khi cập nhật. Xem chi tiết tại `USERGUIDE.md` và `README.md`.
