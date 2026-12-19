# JA_MFG_Log_Extractor

![Version](https://img.shields.io/badge/version-1.9.2-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-brightgreen)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-Proprietary-orange)

**JA_MFG_Log_Extractor** là công cụ tự động hóa chuyên dụng phục vụ dây chuyền sản xuất công nghiệp, chuyên kết nối trực tiếp hoặc qua cầu nối gián tiếp (Indirect Bridge) tới các trạm kiểm thử để trích xuất, phân tích Cycle Time, chẩn đoán lỗi và chuẩn hóa các tệp tin báo cáo kiểm thử từ hệ thống kiểm thử tự động CTP / Avocado. Toàn bộ báo cáo phân tích được lưu tập trung tại thư mục `<App_Dir>/reports/`.

---

## 🎯 Chủng loại thiết bị hỗ trợ

| Chủng loại | Tiền tố SN / Dấu hiệu | File báo cáo xuất ra (`reports/<SN>/`) | Mô tả |
| :--- | :--- | :--- | :--- |
| **Chassis 5U Dell (W47DG)** | `SGF...` / `W47DG` / `5U84` | `FW.txt`, `VPD.txt` | Dell 5U84 Chassis (PN W47DG). Trích xuất `FW.txt` (21 dòng: Midplane VPD structure/CRC/CPLD từ step 07 `vpd_validation`, 8 firmware Element 0..3, 8 địa chỉ SAS expander) và `VPD.txt` (216 dòng: VPD 16, VPD 18, 8 khối Canister VPD 48 hex diff, 7 khối set_midplanevpd 2..8, Customer VPD validation). |
| **Chassis 5U Dell (7PNTN)** | `SGF...` / `7PNTN` | `FW.txt`, `VPD.txt` | Dell 5U Chassis (PN 7PNTN). Trích xuất `FW.txt` (31 dòng: bổ sung 5 cặp Fan Controller từ step 07 trước Sled) và `VPD.txt` (260 dòng: VPD 16 đến 0090, VPD 18 đến 00a0 + 0360/0370, WWN, Customer VPD 18, cùng Fan VPD 122–126 và Canister VPD 48 từ step 06). |
| **Chassis 5U Dell (F8JVR)** | `SGF...` / `F8JVR` | `FW.txt`, `VPD.txt` | Dell 5U84 Chassis (PN F8JVR). Trích xuất `FW.txt` (36 dòng: 27 dòng Step 07 + 8 dòng `gncli exp:0..7 set_ebodvpd 2`) và `VPD.txt` (290 dòng: VPD 16/18, 8 khối Canister VPD 48, 5 khối `set_midplanevpd`, 15 trường Customer VPD 18, 5 khối Fan VPD 122–126). |
| **Dell Fan 5U (11JVX)** | `FTV...` / `11JVX` | `FW_VPD.txt` | Gói 5 quạt Dell 5U (`fan0..fan4`). Tự tách đủ 5 SN khi quét batch; xuất `FW_VPD.txt` (28 dòng = 10 dòng Fan Controller Step 07 + khối VPD 122–126 Step 06) cho từng SN quạt. |
| **Chassis 2U12 Dell (G1JNY / WTK5R)** | `SGF...` / `G1JNY` / `WTK5R` | `<SN>.txt` | Dell 2U12 Chassis. Xuất `<SN>.txt` (129 dòng: 3 dòng Midplane Step 07, VPD 18 `0000..00d0` + `0340..03a0`, bảng Customer VPD 18 tới hết `fru_description` kèm đối chiếu `serial_number`). |
| **Chassis 2U24 Dell (TYNP0 / W7DDK)** | `SGF...` / `TYNP0` / `W7DDK` | `<SN>.txt` | Dell 2U24 Chassis. Xuất `<SN>.txt` (126 dòng: 3 dòng Midplane Step 07, VPD 18 `0000..00e0` + `0360..0390`, bảng Customer VPD 18 tới hết `fru_description` kèm đối chiếu `serial_number`). |
| **IOM 6GHWJ & XR0PC** | `SAF...` / `6GHWJ` / `XR0PC` | `FW_VPD.txt` | Dell Controller IOM. Xuất `FW_VPD.txt` (148 dòng: 9 dòng Canister FW + `FW match` Step 02, VPD 49 Step 07 + bảng Customer VPD tới hết `fru_description`; `6GHWJ` bỏ timestamp kèm dòng 40 `\t`, `XR0PC` giữ timestamp Step 02 kèm dòng 40 trống sạch). |
| **HPE MSA IO Controller (FC / iSCSI / SAS)** | `P61070-001` (16G FC), `P61071-001` (iSCSI), `P61073-001` (SAS), `P71558-001` (32G FC) | `FW_<SN>.txt`, `FW_RAW_<SN>.md` | Bộ 4 Controller/IOM HPE MSA 2070 chuẩn 7 lệnh FAIR Rev J (giữ đủ Controller A & B, Midplane, PSU, Slots, Ports chuyên biệt theo chuẩn FC/iSCSI/SAS, `show certificates` A & B), xác thực chéo SN theo `RAID_IOM`. |
| **HPE MSA Chassis LFF** | `S1H41-62001` (`1VAD4ZB...`, `ACVD1DW...`) | `FW.txt`, `FW_RAW.md` | HPE MSA 2070 FC LFF Chassis theo Section 4 FAIR Rev D. Xuất `FW.txt` (đầy đủ 7 lệnh chuẩn, `show fru detail`, `show fru secrets detail`, 2 Controller A & B, Ports A & B) và `FW_RAW.md`. |
| **HPE MSA Chassis 16Gb SFF** | `S1H42-62001` (`1VAD4ZB...`, `2MXD3DG...`) | `FW.txt`, `FW_RAW.md` | HPE MSA 2070 16Gb FC SFF Chassis theo Section 4 FAIR. Xuất `FW.txt` (8 lệnh chuẩn gồm `show frus secrets detail`, 24 SFF slots, 16Gb FC ports, `show advanced-settings`) và `FW_RAW.md`. |
| **HPE MSA Chassis 10/25GbE iSCSI SFF** | `S1H44-62001` (`1VAD4ZB...`, `2MXD43G...`) | `FW.txt`, `FW_RAW.md` | HPE MSA 2070 10/25GbE iSCSI SFF Chassis theo Section 4 FAIR. Xuất `FW.txt` (8 lệnh chuẩn, controller `P61071-001`, ports iSCSI kèm `Port Details` 11 trường, 24 SFF slots, `show advanced-settings`) và `FW_RAW.md`. |
| **HPE MSA Chassis 12Gb SAS LFF** | `S1H47-62001` (`1VAD4ZB...`, `2MXD3DG...`) | `FW.txt`, `FW_RAW.md` | HPE MSA 2070 12Gb SAS LFF Chassis theo Section 4 FAIR. Xuất `FW.txt` (8 lệnh chuẩn, midplane `P62783-001`, controller `P61073-001`, ports SAS 12Gb kèm Lanes, 12 LFF slots, `show advanced-settings`) và `FW_RAW.md`. |
| **HPE MSA Chassis 12Gb SAS SFF** | `S1H48-62001` (`1VAD4ZB...`, `2MXD3DG...`) | `FW_<SN>.txt`, `FW_RAW_<SN>.md` | HPE MSA 2070 12Gb SAS SFF Chassis theo Section 4 FAIR. Xuất `FW_<SN>.txt` (8 lệnh chuẩn, controller P61073-001, ports SAS 12Gb kèm Lanes, 24 SFF slots, `show advanced-settings`) và `FW_RAW_<SN>.md`. |
| **HPE MSA 2U Drive Enclosure** | `S1H54-62001` / `S1H55-62001` (`1VAD59B...`, `ACVD38W...`) | `<SN>.txt` | HPE MSA 2U 12d Drive Enclosure (`S1H54A` / `S1H55A`). Xuất `<SN>.txt` (181 dòng, 12 khối Section 4 Mini FAIR: FW 23 dòng + VPD 16/18/19/49×2/60/61/40/41/48×2 từ Step 06 & Step 07). |
| **HPE MSA Chassis 32Gb SFF** | `S3T80-62001` (`1VAD4ZB...`, `ACVD23W...`) | `FW.txt`, `FW_RAW.md` | HPE MSA 2070 32Gb FC SFF Chassis theo Section 4 FAIR. Xuất `FW.txt` (7 lệnh chuẩn gồm `show fru secrets detail` / `Midplane Information`, 24 SFF slots, 32Gb ports) và `FW_RAW.md`. |
| **PSU 2U & 5U** | `PMV...` / `DYJW5` / `0R4C4` | `Controller FW, Drive FW, Serial Number Tracking & Test History.txt` | Bóc tách tích hợp 4 phần từ Step 06 (`PCM firmware`, `VPD 40/41 hex diff`) và Step 07 (`VPD 60/61 hex dump`, `Customer VPD validation`). Tự động nhận diện 2U (`DYJW5` 117 dòng) vs 5U (`0R4C4` 116 dòng), phân định `psu0` (PCM 1) hoặc `psu1` (PCM 2). |
| **IO Controller chuẩn** | `SAF...` | `FW.txt`, `VPD.txt` | Tự động phân tích vai trò `ctrla` / `ctrlb` dựa theo thứ tự xuất hiện của SN trong tên thư mục. |
| **IOM RPC73 / 9D57G** | `SAF...` (VPD 49 chứa `RPC73` / `9D57G`) | `FW_VPD.txt` | Nhận diện Canister ME52XX EBOD. Với log `|3898|`, chọn canister theo SN trong VPD 49; PN `RPC73` và `9D57G` lấy bảng validation đến sau `fru_description` (140 dòng), hiển thị nhãn `IOM 9D57G` theo tên gói log. Log cũ giữ 139 dòng. |
| **Chassis 2U** | `SGF...` | `<Target_SN>.txt` | Tổng hợp 4 khối dữ liệu VPD (Midplane, CPLD, Customer VPD hex dump, fru_description). |
| **Chassis 4U (Juno)** | `FVB...` | `FW.txt`, `GETVPD.txt`, `VER.txt`, `VPD.txt`, `Restore Default.txt`, `Provisioning State.txt` | Bộ 6 báo cáo toàn diện, đồng bộ timestamp mili-giây giữa GETVPD và VER, bảo toàn khối số dòng `\|XXXX\|`. |

---

## 🚀 Tính năng nổi bật (v1.9.2)

- 🛡 **Bảo mật & Độ tin cậy CloudMES (DPAPI + TLS + Effective Timestamp)**:
  - Di chuyển tệp phiên MES ra `%LOCALAPPDATA%\JA_MFG_Log_Extractor\mes_session.json`, mã hóa DPAPI cho cả `token_enc` và `cookie_enc`, chặn HTTP 403 mọi file/thư mục ẩn trong `/api/reports`, bật xác thực TLS mặc định (`JA_MES_CA_BUNDLE`), chuẩn hóa mốc thời gian hiệu lực và chống ghi đè dòng đang nhập khi tra MES.
- 🗺 **Sơ đồ 82 Trạm (`ctp-line-map` v2.2.0) & Dán nhanh SN (`📋`)**:
  - `STATION_LINES` 4 cột (`Line 1–4` + `JUNO`), quét mặc định 54 trạm active (`Line 1–3 + JUNO`), thêm phạm vi `line4`, `juno`, `line1-4`, `all82`; nút dán nhanh `📋` tại từng hàng IP–SN chuẩn hóa danh sách Excel.
- 📦 **Tải Báo cáo `.zip`, Cuộn mượt & Đa ngôn ngữ VI/EN/ZH (`176` Unit Tests Pass)**:
  - Thêm `GET /api/reports/download` & `POST /api/reports/download-batch` (nút `[⬇]` và `Download All (.zip)` trên `RemoteTab`, `FleetTab`, `LocalBatchTab`), cuộn mượt ease-out quartic `720ms` khi trích xuất xong và phủ 100% đa ngôn ngữ `VI/EN/ZH`.
- 🔗 **Tích hợp CloudMES Login & Tự động Tra IP Máy Test (`--mes-auto`, `--mes-login-browser`)**:
  - `module/mes_client.py` & `module/mes_browser.py` (0 dependency): Hỗ trợ đăng nhập `SSO` / `CLOUDMES` (+ Captcha) / `BROWSER` (Chrome/Edge CDP + WebSocket RFC-6455), lưu phiên mã hóa DPAPI tại `reports/.mes_session.json`, tự động gia hạn khi HTTP 401.
  - `parse_testhost_to_ip()` & `resolve_sn_test_host()`: Ánh xạ hostname xưởng (`vnmctp116188` -> `172.19.116.188`) ưu tiên bản `PASS` mới nhất theo stage mặc định; hỗ trợ bỏ trống ô IP trên Web UI (2 pha SSE `mes_resolve -> search`), nút **Tra IP MES**, modal `MesLoginModal` và phân quyền LAN an toàn.
  - Bổ sung `tests/test_mes_client.py` + 3 tests MES trong `tests/test_web_api.py`, nâng tổng số lên **`175/175` unit tests OK**.
- 🖥 **Giao diện Web UI Hiện đại Mặc định (`web/`) & Python Web Backend Stdlib (`module/web_*.py`)**:
  - Mở mặc định khi chạy `Chay_Tool_Log.bat` hoặc `extract_mfg_logs.py` (cổng `8765`, bind LAN `0.0.0.0` kèm phân quyền Admin `FT`/`123`, hoặc `--local-only`).
  - Giao diện React 18 + Vite 5 + TypeScript (0 thư viện UI nặng): **Remote** (nhiều hàng IP–SN `+`/`-`, bản đồ trạm tương tác), **Fleet Scan**, **Local/Batch**, **Reports** (Golden Sample Diff có cấu trúc), **Cycle Time**, đa ngôn ngữ `VI/EN/ZH`, Light/Dark theme, `Ctrl+K` Command Palette.
  - Bộ phân tích dải IP/SN (`188 ~ 190`, `116.188..190`, `1VAD4YB005 ~ 008`, `SAFVN26468368EA ~ EC`) hỗ trợ `batch-search` đa trạm qua SSE.
- 🏗 **Tái Cấu trúc Module Phẳng & Gỡ bỏ `module/cli_ui.py` (`158` Unit Tests Pass)**:
  - Phá vòng import chéo 10 module MSA 2070 (`msa2070_common`, `msa2070_cli_render`, `msa2070_raw_render`), tách `parser_registry`, `remote_workflow`, `batch_workflow`, `fleet_engine`, `remote_commands`, `log_table_format`, `extract_chassis_5u_f8jvr`, rút gọn `extract_mfg_logs.py` xuống `319` LOC nhưng giữ 100% cờ Headless CLI.
  - Bổ sung [docs/FEATURE_MAP.md](docs/FEATURE_MAP.md) (Read-First Routing), đạt `158/158` unit tests OK (`test_parser_registry.py`, `test_range_parsing.py`, `test_web_api.py`).
- 🛰 **Quét Đa Trạm Tự Động (`--fleet-scan`) & `BridgeSessionPool`**:
  - `module/fleet_scanner.py` + `BridgeSessionPool` thread-safe (tối đa 4 kênh/SSH) tự động tìm và trích xuất/tải log hàng loạt trên toàn Line 1–3, theo Line hoặc dải IP mà không cần nhớ IP trạm.
- 🎯 **Lọc Log Thông minh & Tải Gói Gốc (`--stage`, `--status`, `--all-logs`, `--download-only`)**:
  - Mặc định ưu tiên `rbod_fin2`/`jbod_cto` và `PASS` mới nhất (đọc trạng thái `PASS`/`FAIL`/`RUN` trực tiếp bên trong `.zip` từ xa), bổ sung cột `Công đoạn`, phím `S` hiện gói ẩn, khử trùng `--batch-dir` và Selective Fast Fetch theo công đoạn.
- ⚡ **Hoàn thiện Bộ 4 Controller / IOM HPE MSA 2070 (Chuẩn 7 Lệnh FAIR)**:
  - Nâng cấp `P61070-001` (16G FC) lên 7 lệnh FAIR và bổ sung `P61071-001` (iSCSI), `P61073-001` (SAS), `P71558-001` (32G FC).
- 🧪 **Mở rộng Bộ Kiểm Thử Tự Động Toàn Diện (145 Unit Tests)**:
  - Bổ sung 35 tests mới (`test_p71558_reports.py`, `test_p61071_reports.py`, `test_p61073_reports.py`, `test_remote_log_filter.py`, `test_package_b_features.py`, `test_fleet_scanner.py`), đạt 145/145 OK.
- ⚡ **Hỗ trợ HPE MSA 2U 12d Drive Enclosure (`S1H54-62001` & `S1H55-62001`)**:
  - Tạo module chuyên biệt `module/extract_s1h54.py` (`Chas S1H54` & `Chas S1H55`), ưu tiên định tuyến trước nhánh PSU/2U để tránh nhận nhầm gói log JBOD CTO.
  - Xuất `<SN>.txt` (181 dòng, 12 khối FW + VPD từ Step 06 & Step 07) vào `<PN>_<SN>/` với đối chiếu chéo `customer_sn`/`tla_sn`.
- 🧪 **Mở rộng Bộ Kiểm Thử Tự Động Toàn Diện (110 Unit Tests)**:
  - Bổ sung `tests/test_s1h54_reports.py` (6 tests cho `S1H54-62001` & `S1H55-62001`), nâng tổng số lên 110 tests vượt qua 100% byte-for-byte SHA256.
- 📁 **Chuẩn hóa Thư mục `<PN>_<SN>` & Tên Tệp Báo cáo Type-A**:
  - Toàn bộ báo cáo được lưu tại `<App_Dir>/reports/<PN>_<Target_SN>/` (fallback `<Target_SN>/` nếu thiếu PN) với tên tệp gắn Serial Number: `<SN>.txt` (1-file), `FW_<SN>.txt` / `VPD_<SN>.txt` (2-file), `FW_<SN>.txt` / `FW_RAW_<SN>.md` (HPE MSA), và 6 tệp `<Kind>_<SN>.txt` (Juno 4U).
  - `compare_with_golden_sample()` hỗ trợ đối soát trực tiếp Type-A và tự động ánh xạ ngược với các thư mục Golden Sample chuẩn cũ.
- ⚡ **Hỗ trợ Dell Chassis 2U24 (`TYNP0` / `W7DDK`)**:
  - Mở rộng `module/extract_chassis_2u12.py` tái sử dụng bộ phân tích VPD 18 dùng chung, xuất `<SN>.txt` (126 dòng, CRLF, không có dòng trống cuối file) từ Step 07 `vpd_validation`.
- 🧪 **Mở rộng Bộ Kiểm Thử Tự Động Toàn Diện (104 Unit Tests)**:
  - Bổ sung `tests/test_chassis_2u24_tynp0.py` (4 tests) và `tests/test_naming_conventions.py` (4 tests), nâng tổng số lên 104 tests vượt qua 100% byte-for-byte SHA256.
- 🎯 **Chuẩn hóa Độc lập cho Dell Controller IOM `XR0PC` (`module/extract_iom_6ghwj.py`)**:
  - Phân tách rạch ròi nhãn `IOM XR0PC` với `IOM 6GHWJ`; hỗ trợ mapping `/dev/sg1`/`/dev/sg2` -> `ctrla`/`ctrlb`, giữ nguyên timestamp gốc ở các khối `FW match` Step 02 và dòng 40 trống sạch theo mẫu chuẩn `XR0PC` (148 dòng), bảo toàn 100% đầu ra của `6GHWJ`.
- 🧪 **Mở rộng Bộ Kiểm Thử Tự Động Toàn Diện (96 Unit Tests)**:
  - Bổ sung `tests/test_iom_xr0pc_reports.py` (3 unit tests), nâng tổng số lên 96 tests vượt qua 100% byte-for-byte SHA256.
- ⚡ **Mở rộng Hệ Sinh Thái Dell Chassis, Fan & IOM (`F8JVR`, `11JVX`, `G1JNY`/`WTK5R`, `6GHWJ`)**:
  - **Dell 5U84 `F8JVR`**: Hỗ trợ `FW.txt` (36 dòng) và `VPD.txt` (290 dòng) kèm 8 dòng `gncli exp:0..7 set_ebodvpd 2`.
  - **Dell Fan 5U `11JVX`**: Tự tách 5 SN quạt (`fan0..fan4`) khi quét batch và xuất `FW_VPD.txt` (28 dòng).
  - **Dell 2U12 `G1JNY`/`WTK5R`**: Xuất `FW_VPD.txt` (129 dòng) từ Step 07 kèm đối chiếu chéo `serial_number`.
  - **Dell IOM `6GHWJ`/`XR0PC`**: Xuất `FW_VPD.txt` (148 dòng) từ Step 02 và Step 07 theo đúng canister `ctrla`/`ctrlb`.
- 🔄 **Cập nhật Chuẩn FAIR Rev D cho HPE MSA `S1H41-62001`**:
  - Hỗ trợ 7 lệnh Section 4 (`show firmware-bundles` Step 62, `# show fru detail`, `# show fru secrets detail`, `Speed(A)` trống khi Disconnected).
- 🧪 **Mở rộng Bộ Kiểm Thử Tự Động Toàn Diện (93 Unit Tests)**:
  - Bổ sung 18 unit tests độc lập (`test_f8jvr_reports.py`, `test_fan_5u_11jvx.py`, `test_chassis_2u12_g1jny.py`, `test_iom_6ghwj_reports.py`), nâng tổng số lên 93 tests vượt qua 100% byte-for-byte SHA256.
- 🏗 **Kiến trúc Module hóa Tinh gọn 17 Submodules (`module/`)**:
  - Bổ sung `extract_fan_5u.py`, `extract_chassis_2u12.py`, `extract_iom_6ghwj.py`, giữ vững 100% khả năng tương thích ngược cho launcher và CLI entrypoint `extract_mfg_logs.py`.
- 🎯 **Mở rộng Dell 5U PN 7PNTN & Chuẩn hóa IOM 9D57G**:
  - Dell 5U `7PNTN`: Trích xuất Fan Controller FW (Step 07), Fan VPD 122–126 (Step 06), chuẩn hóa bố cục VPD 260 dòng.
  - IOM `9D57G`: Nhận diện canister qua VPD 49, giữ bảng validation 140 dòng tới sau `fru_description`, hiển thị chuẩn nhãn `IOM 9D57G` theo tên gói log.
- 🧪 **Bộ Kiểm Thử Tự Động Toàn Diện (43 Unit Tests)**:
  - Mở rộng từ 11 tests lên 43 unit tests kiểm chứng từng byte tất cả các dòng thiết bị và các ca hồi quy.
- 🌐 **Trích xuất Trực tiếp Từ xa qua Liên kết Gián tiếp (Indirect Bridge `172.21.168.241` $\rightarrow$ `172.19.*.*`)**:
  - Chạy trực tiếp trên máy kỹ sư (`172.21.*.*`), tự động định tuyến trực tiếp hoặc qua trạm cầu nối Jump-Host (`172.21.168.241` / `172.19.208.133`) tới các trạm test (`172.19.*.*`) bằng SSH `direct-tcpip` kèm cơ chế fallback tự động sang WinRM TCP Proxy.
  - Hỗ trợ nhập nhanh IP rút gọn 2 octet (`116.174` hoặc `116174` $\rightarrow$ `172.19.116.174`), tìm kiếm 1 hoặc nhiều Serial Number (`SN1, SN2`), và lọc số bản chạy mới nhất (`--latest`).
  - Cơ chế **Selective Fast Fetch**: Chỉ nén và tải các file log/metadata nhẹ cần cho phân tích (`debug.log`, `results.json`, `*.log`, `ctp_log_metadata.yaml`, `job.log`, `enc_logs/*`), hoàn tất trích xuất từ xa trong **1–3 giây**. Hỗ trợ cờ `--keep-raw-zip` để lưu thêm bản `.zip` gốc vào `downloads/<IP>/`.
- 📂 **Lưu Báo cáo Tập trung trong Thư mục Ứng dụng (`<App_Dir>/reports/`)**:
  - Mọi chế độ trích xuất (Remote IP+SN, Local Folder/Archive, Batch Scan, CSV Import, Cycle Time) mặc định xuất báo cáo vào `<App_Dir>/reports/<Target_SN>/` và `<App_Dir>/reports/Cycle_Time_Summary.csv`.
- ⏱ **Phân tích Cycle Time & Xuất Báo cáo Excel (`Cycle_Time_Summary.csv`)**:
  - Tự động đọc `Test duration` (Wall-clock Cycle Time từ `<unit>.log`), thời gian thực thi Avocado (`results.json`), `Start_Time`, `End_Time`, `Station_ID`, `Employee_ID`, `Part_Number`, `Script_Name`, và số bước `Pass/Fail/Skip`.
- 🗜 **Đọc Trực tiếp File Nén (`.zip`, `.tar.gz`, `.tgz`, `.tar.xz`)**:
  - Hỗ trợ truyền trực tiếp file nén log đầu vào mà không cần giải nén thủ công.
- 🛡 **Kiểm tra Toàn vẹn (Sanity Guard) & Tự động Chẩn đoán Lỗi (`ERROR_SUMMARY.txt`)**:
  - Tự động kiểm tra số lượng file báo cáo kỳ vọng, dung lượng > 0 byte và cảnh báo sớm khi có dòng `result: mismatch`, `VPD rendering failed`, hoặc `| FAIL |`.
  - Khi phát hiện bước test `FAIL`/`ERROR` trong `results.json`, tự động trích xuất nguyên nhân và 15 dòng lỗi cuối trong `debug.log` ra file `ERROR_SUMMARY.txt`.
- 🪟 **Hộp thoại Chọn File/Folder Windows (`[B]`/`[F]`) & Phím tắt Sau Trích xuất (`[O]`/`[R]`)**:
  - Gõ `B` (chọn thư mục) hoặc `F` (chọn file nén `.zip`/`.tar.gz`) để mở hộp thoại Windows Explorer gốc.
  - Sau khi hoàn tất, nhấn `[O]` để mở ngay thư mục kết quả trong Explorer hoặc `[R]` để quay lại Menu chính.
- 🔬 **Đối soát Mẫu Chuẩn Golden Sample (`--verify-sample` / Menu `[7]`) & Đa luồng (`--workers 4`)**:
  - Đối chiếu 100% Byte-for-Byte (SHA256, số dòng, unified diff) với thư mục mẫu chuẩn.
  - Xử lý hàng loạt đa luồng (`--workers 4`) tăng tốc độ trích xuất batch gấp 3–4 lần.

---

## 💻 Hướng dẫn sử dụng

### Cách 1: Chạy trực tiếp (Khuyên dùng trên Windows)
Chỉ cần nhấp đúp vào file:
```cmd
Chay_Tool_Log.bat
```
Công cụ sẽ tự động mở giao diện điều khiển màu ANSI và hiển thị các chế độ làm việc tương tác (mặc định `[1]` là Trích xuất trực tiếp từ máy trạm từ xa qua IP + SN).

### Cách 2: Chạy qua dòng lệnh (CLI / Scripting)
```powershell
# Chế độ tương tác qua Python:
python extract_mfg_logs.py

# Trích xuất trực tiếp từ trạm test từ xa (qua Indirect Bridge) vào ./reports/<SN>/:
python extract_mfg_logs.py --ip 116.174 --sn SGFVN2633836284 --latest 1

# Trích xuất từ xa và giữ lại bản nén .zip đầy đủ trong ./downloads/<IP>/:
python extract_mfg_logs.py --ip 116.172 --sn PMV1104546G0017 --latest 1 --keep-raw-zip

# Trích xuất từ thư mục hoặc file nén .zip nội bộ kèm đối soát Golden Sample:
python extract_mfg_logs.py --input-dir "D:\Logs\unit_log.zip" --verify-sample "D:\Sample_Dir"

# Quét nhanh Cycle Time & xuất báo cáo Excel CSV vào ./reports/Cycle_Time_Summary.csv:
python extract_mfg_logs.py --cycle-time --batch-dir "D:\JA_TESTER\LOGS_ANL\IO"

# Trích xuất hàng loạt đa luồng (4 workers) từ file CSV:
python extract_mfg_logs.py --csv-file mau_danh_sach_log.csv --workers 4
```

---

## 📁 Cấu trúc dự án

```text
JA_MFG_Log_Extractor/
├── extract_mfg_logs.py      # Entrypoint mỏng: Web UI mặc định + Headless CLI
├── web/                     # Web Frontend (React 18 + Vite 5 + TypeScript)
├── assets/                  # Tài nguyên logo & icon ứng dụng
├── docs/                    # Tài liệu kiến trúc (FEATURE_MAP.md, AI_CONTEXT.md, AI_HANDOFF.md)
├── module/                  # Hệ thống submodule phẳng chuyên biệt (0 circular imports)
│   ├── parser_registry.py   # Bảng tra PN & điều phối dispatch tập trung
│   ├── msa2070_common.py    # Helper dùng chung cho họ HPE MSA 2070
│   ├── msa2070_cli_render.py# Render FW_<SN>.txt chuẩn MSA CLI
│   ├── msa2070_raw_render.py# Render FW_RAW_<SN>.md bảng Markdown + YAML
│   ├── web_server.py        # ThreadingHTTPServer + SSE + SPA static server
│   ├── web_auth.py          # Xác thực Admin (PBKDF2-HMAC-SHA256) & phân quyền LAN
│   ├── web_jobs.py          # Hàng đợi background jobs & SSE pub/sub
│   ├── web_handlers_system.py # API health, stations, catalog, config, history
│   ├── web_handlers_reports.py# API duyệt reports/ & Golden Sample Diff
│   ├── web_handlers_work.py # API local, batch, cycle-time, remote, fleet
│   ├── web_handlers_mes.py  # API đăng nhập, trạng thái & tra IP CloudMES
│   ├── mes_client.py        # Client CloudMES stdlib + DPAPI session + resolve IP
│   ├── mes_browser.py       # Đồng bộ token CloudMES qua Chrome/Edge CDP WebSocket
│   ├── log_io.py            # Quản lý đọc/ghi, giải nén stream & đường dẫn log
│   ├── extract_basic.py     # Parser cho IO tiêu chuẩn (SAF...) & Chassis 2U
│   ├── extract_chassis_2u12.py # Parser cho Dell 2U12 (G1JNY/WTK5R) & 2U24 (TYNP0/W7DDK)
│   ├── extract_chassis_5u.py# Parser cho Dell 5U W47DG & 7PNTN
│   ├── extract_chassis_5u_f8jvr.py # Parser chuyên biệt cho Dell 5U84 F8JVR
│   ├── extract_fan_5u.py    # Parser cho Dell Fan 5U 11JVX
│   ├── extract_iom_6ghwj.py # Parser cho Dell IOM 6GHWJ / XR0PC
│   ├── extract_rpc73.py     # Parser cho IOM RPC73 & 9D57G
│   ├── extract_psu.py       # Parser cho PSU 2U DYJW5 & 5U 0R4C4
│   ├── extract_juno.py      # Parser cho Chassis 4U Juno
│   ├── extract_p61070.py    # Parser cho HPE MSA 2070 16G FC Controller P61070-001
│   ├── extract_p61071.py    # Parser cho HPE MSA 2070 iSCSI Controller P61071-001
│   ├── extract_p61073.py    # Parser cho HPE MSA 2070 SAS Controller P61073-001
│   ├── extract_p71558.py    # Parser cho HPE MSA 2070 32G FC Controller P71558-001
│   ├── extract_s1h41.py     # Parser cho HPE MSA 2070 FC LFF Chassis S1H41-62001
│   ├── extract_s1h42.py     # Parser cho HPE MSA 2070 16Gb FC SFF Chassis S1H42-62001
│   ├── extract_s1h44.py     # Parser cho HPE MSA 2070 10/25GbE iSCSI SFF Chassis S1H44-62001
│   ├── extract_s1h47.py     # Parser cho HPE MSA 2070 12Gb SAS LFF Chassis S1H47-62001
│   ├── extract_s1h48.py     # Parser cho HPE MSA 2070 12Gb SAS SFF Chassis S1H48-62001
│   ├── extract_s1h54.py     # Parser cho HPE MSA 2U Drive Enclosure S1H54-62001 & S1H55-62001
│   ├── extract_s3t80.py     # Parser cho HPE MSA 2070 32Gb FC SFF Chassis S3T80-62001
│   ├── extraction_workflows.py # Điều phối trích xuất đơn lẻ & nhận diện SN
│   ├── remote_workflow.py   # Điều phối quy trình trích xuất từ xa
│   ├── batch_workflow.py    # Điều phối quy trình batch & Cycle Time
│   ├── remote_commands.py   # Sinh lệnh Linux/Windows tìm & nén log từ xa
│   ├── log_table_format.py  # Định dạng bảng log console (20-140 cột)
│   ├── reporting.py         # Tổng hợp báo cáo, Cycle Time, Golden Sample diff & chẩn đoán
│   ├── console_style.py     # Định nghĩa mã màu ANSI console
│   ├── bridge.py            # Cầu nối SSH direct-tcpip, BridgeSessionPool & WinRM TCP Proxy
│   ├── fleet_scanner.py     # Điều phối quét đa trạm (--fleet-scan)
│   ├── fleet_engine.py      # Engine quét đa trạm 2 pha + callback tiến độ SSE
│   ├── remote_fetcher.py    # Tìm kiếm & tải chọn lọc siêu tốc qua SFTP
│   ├── config.py            # Cấu hình kết nối & đọc config.json
│   ├── ip_utils.py          # Chuẩn hóa & mở rộng dải IP (expand_ip_list)
│   ├── winrm_socket.py      # Socket-like adapter cho WinRM Bridge
│   └── winrm_bridge.ps1     # Kịch bản PowerShell TCP Bridge trên trạm trung gian
├── tests/                   # Bộ 176 kiểm thử tự động toàn diện
├── config_sample.json       # Mẫu cấu hình kết nối từ xa (sao chép thành config.json)
├── Chay_Tool_Log.bat        # Trình khởi chạy thích ứng Windows
├── mau_danh_sach_log.csv    # File CSV mẫu cho chế độ xử lý hàng loạt
├── requirements.txt         # Khai báo phụ thuộc (paramiko>=3.0.0)
├── reports/                 # Thư mục lưu tập trung toàn bộ báo cáo phân tích & CSV
├── downloads/               # Thư mục lưu file nén .zip gốc khi bật --keep-raw-zip
├── ABOUT.txt                # Thông tin phiên bản & bản quyền
├── README.md                # Tài liệu tổng quan
├── CHANGELOG.md             # Lịch sử các phiên bản
├── USERGUIDE.md             # Hướng dẫn sử dụng chi tiết
├── RELEASE_NOTES.md         # Ghi chú phát hành
└── dist/                    # Bản đóng gói phát hành (Portable ZIP)
```

---

## 📄 Bản quyền

Bản quyền thuộc về **JA-Tech System / Foxconn CESBG Vietnam** (C) 2026.
