TAG=v1.8.4
TITLE=JA_MFG_Log_Extractor v1.8.4 — Hỗ trợ Dell F8JVR, Fan 11JVX, 2U12 G1JNY/WTK5R, IOM 6GHWJ & S1H41 Rev D (93 Unit Tests)
BODY=
## JA_MFG_Log_Extractor v1.8.4 — Hỗ trợ Dell F8JVR, Fan 11JVX, 2U12 G1JNY/WTK5R, IOM 6GHWJ & S1H41 Rev D

Bản cập nhật **v1.8.4** mở rộng mạnh mẽ khả năng bóc tách cho hệ sinh thái thiết bị **Dell Chassis, Fan & IOM** (`F8JVR`, `11JVX`, `G1JNY`/`WTK5R`, `6GHWJ`), cập nhật chuẩn **FAIR Rev D** cho HPE MSA `S1H41-62001`, và nâng tổng số bài kiểm thử tự động lên **93 Unit Tests** đạt 100% tỷ lệ vượt qua.

### 🌟 Điểm nổi bật trong v1.8.4:
- **Hỗ trợ Dell 5U84 Chassis (`F8JVR`)**:
  - Tự động nhận diện `PN F8JVR` (`ASSY,CHAS,RKMNT,5U84NPCM`) trong `extract_chassis_5u.py`.
  - Xuất `FW.txt` (36 dòng: 27 dòng Step 07 + 8 dòng `gncli exp:0..7 set_ebodvpd 2 <wwn>`) và `VPD.txt` (290 dòng: VPD 16/18, 8 khối Canister VPD 48, 5 khối `set_midplanevpd`, 15 trường Customer VPD 18, 5 khối Fan VPD 122–126 kèm cột ASCII 16 ký tự).
- **Hỗ trợ Dell Fan 5U (`11JVX`)**:
  - Thêm module `module/extract_fan_5u.py` nhận diện gói 5 quạt (`fan0..fan4`), tự động tách đủ 5 SN khi quét batch và xuất `FW_VPD.txt` (28 dòng) cho từng SN quạt với kiểm tra chéo Step 07.
- **Hỗ trợ Dell Chassis 2U12 (`G1JNY` / `WTK5R`)**:
  - Thêm module `module/extract_chassis_2u12.py` xuất `FW_VPD.txt` (129 dòng với CRLF cuối file) từ Step 07 `vpd_validation`, kiểm tra chéo `serial_number`.
- **Hỗ trợ Dell Controller IOM (`6GHWJ` / `XR0PC`)**:
  - Thêm module `module/extract_iom_6ghwj.py` xuất `FW_VPD.txt` (148 dòng) từ Step 02 (`sg2`/`sg3` -> `ctrla`/`ctrlb` + `FW match`) và Step 07 (`VPD 49` + `Checking <ctrl> customer VPD`).
- **Cập nhật Chuẩn FAIR Rev D cho HPE MSA `S1H41-62001`**:
  - Chuyển sang 7 lệnh Section 4 (`show firmware-bundles` Step 62, `# show fru detail`, `# show fru secrets detail` với 10 trường Midplane Information, `Speed(A)` trống khi Disconnected).
- **Bộ Kiểm Thử Tự Động Toàn Diện (93/93 Unit Tests Pass)**:
  - Bổ sung 18 tests mới (`test_f8jvr_reports.py`, `test_fan_5u_11jvx.py`, `test_chassis_2u12_g1jny.py`, `test_iom_6ghwj_reports.py`), nâng tổng số lên 93 tests vượt qua 100% byte-for-byte SHA256.

### 🌐 Phân hệ Kế thừa Toàn vẹn:
- Trích xuất từ xa trực tiếp hoặc qua Indirect Bridge `172.21.168.241` -> `172.19.*.*`.
- Selective Fast Fetch hoàn tất trong 1–3 giây.
- Bảng lọc PASS/FAIL, phân tích Cycle Time, đối soát Golden Sample, và xử lý batch đa luồng.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.8.4_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có (điền thông tin xác thực SSH/Bridge nếu dùng tính năng Remote), và nhấp đúp vào `Chay_Tool_Log.bat` hoặc thực thi qua dòng lệnh. Giữ lại cấu hình và dữ liệu `reports/` và `downloads/` đang dùng khi cập nhật. Xem chi tiết tại `USERGUIDE.md` và `README.md`.
