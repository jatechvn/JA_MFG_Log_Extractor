# Hướng dẫn sử dụng JA_MFG_Log_Extractor v1.9.5

Tài liệu hướng dẫn chi tiết các thao tác vận hành, cấu hình kết nối từ xa (Indirect Bridge) và sử dụng công cụ **JA_MFG_Log_Extractor** dành cho kỹ sư kiểm thử (TE), kỹ sư sản xuất (PE), kỹ sư phân tích lỗi (FA) và nhân viên vận hành trạm test.

### Thao tác mới trong v1.9.5

- **Bản đồ trạm BFT Line 6 (`bft-line-map`, 40 hosts `.11–.55`)**:
  - Trên **RemoteTab** & **FleetTab**, dùng bộ chuyển **`CTP (L1–4) | BFT Line 6`** (lưu `localStorage`, hiện chấm đếm IP đã chọn ở tab còn lại) để xem và chọn nhanh các trạm BFT (`R01–R11` | `R12–R22`, hiển thị `bftNN` + `.oct4`, hỗ trợ Click / `Ctrl+Click` / `Shift+Click`).
  - Trong **FleetTab**, thêm nút chọn nhanh scope **`BFT (Line 6)`** (40 IP, tự bỏ qua `.18/.19/.20`, `.47`, `.49`); CLI hỗ trợ `--fleet-scan bft` / `bft6` / `line6` / `l6` / `bft-line6`.
  - Hỗ trợ quy tắc ánh xạ `+10` cho hostname BFT ngắn (`fvnmbft01 -> .11`, `fvnmbft11 -> .21`, `fvnmbft45 -> .55`, `bft25 -> .35`).

### Thao tác mới trong v1.9.4

- **Lọc kết quả tìm kiếm tức thì & Tự động tick dòng đầu (`RemoteTab`, `FleetTab`)**:
  - Gõ từ khóa vào thanh lọc trong khối kết quả (`batchRes` / `scanRes`) để lọc đa từ khóa AND không phân biệt hoa/thường kèm bộ đếm `X / Y`, nút xóa nhanh `×` (`Esc`). Khi có kết quả, hệ thống tự tick **dòng đầu tiên**; nhấn `Enter` ngay trong ô lọc để gọi Extract; `Select all` chỉ chọn các dòng đang hiển thị.
- **Hệ thống phím tắt nhanh & Bảng tra cứu (`?` / `Ctrl+K`)**:
  - Toàn cục: `Ctrl+K` (Command Palette có `↑`/`↓`/`Enter`), `Alt+1..5` (đổi tab), `Alt+M` (CloudMES), `Alt+,` (Settings), `Alt+L` (VI/EN/ZH), `Alt+T` (Sáng/Tối), `Alt+P` (Smooth/Lite), `?` (mở bảng phím tắt), `Esc` (đóng modal).
  - Theo tab Remote / Fleet: `Ctrl+Enter` (Search/Scan), `Alt+Enter` (Extract), `/` hoặc `Alt+F` (focus ô lọc / SN), `Alt+D` (Download All `.zip`); riêng Remote có `Alt+I` (MES Lookup), `Alt+N` (thêm hàng IP–SN), `Alt+X` (Clear), `Alt+V` (Paste Clipboard); riêng Reports có `/` hoặc `Alt+F` (tìm báo cáo), `Alt+R` (Refresh).

### Thao tác mới trong v1.9.3

- **Quét log mới nhất chỉ cần IP (Bridge-Safe Recent Log Scan, `--recent [N]`)**:
  - Cho phép để trống ô SN khi đã nhập IP trên **RemoteTab** (chọn số lượng qua dropdown `Recent: 5/10/15/20/30`, mặc định `10`, lưu `localStorage`) hoặc chạy CLI với `--recent [N]`.
  - Lọc và cắt số lượng log ngay trên máy trạm trước khi đọc metadata PASS/FAIL/RUN để tránh tràn Jump-Host Bridge; giới hạn an toàn tối đa `10` trạm / lượt khi để trống SN và `max_workers <= 4` qua Bridge.
  - Hiển thị badge `Recent Station Logs (N)`, tự tick **1 log mới nhất**, và tự tách SN thật từ tên gói / nội dung log khi `sn_query="*"` ở cả Extract và Download Raw ZIP.

### Thao tác mới trong v1.9.2

- **Bảo mật & Độ tin cậy CloudMES (P0 #1, P0 #2, P1 #4, P2 #5)**:
  - Chuyển tệp phiên MES sang `%LOCALAPPDATA%\JA_MFG_Log_Extractor\mes_session.json` (tự động di chuyển từ `reports/.mes_session.json` cũ), mã hóa DPAPI cho cả `token_enc` và `cookie_enc`, chặn đọc/liệt kê mọi tệp/thư mục ẩn (`.` prefix, HTTP 403) trong `/api/reports`.
  - Bật xác thực TLS mặc định (`CERT_REQUIRED`), hỗ trợ `JA_MES_CA_BUNDLE` cho CA nội bộ.
  - Chuẩn hóa 1 mốc thời gian hiệu lực duy nhất (`_extract_effective_ts()`), hiển thị `matched_criteria`/`latest_other_note`, và chống ghi đè các dòng đang nhập khi tra MES.
- **Sơ đồ 82 Trạm (`ctp-line-map` v2.2.0) & Dán nhanh SN tại từng hàng (`📋`)**:
  - Cập nhật `STATION_LINES` 4 cột (`Line 1–4` + `JUNO` đặt dưới `Line 4`), mặc định `all` quét 54 trạm active (`Line 1–3 + JUNO`), hỗ trợ phạm vi `line4`, `juno`, `line1-4`, `all82`.
  - Nút `📋` cạnh từng hàng IP–SN hỗ trợ `Click` (thay thế) / `Ctrl+Click` / `Shift+Click` (nối thêm) và tự chuẩn hóa danh sách SN dán từ Excel.
- **Đa ngôn ngữ VI / EN / ZH hoàn chỉnh, Cuộn mượt & Tải nhanh/Batch ZIP**:
  - Xóa sạch chuỗi tiếng Việt cố định trong tất cả tab/modal; tự động cuộn mượt xuống kết quả khi SSE trích xuất xong; bổ sung nút tải `[⬇]` từng báo cáo và **`Download All (.zip)`** trên `RemoteTab`, `FleetTab`, `LocalBatchTab`.

- **Tích hợp CloudMES Login & Tự động Tra IP Máy Test (`--mes-auto`, `--mes-login-browser`)**:
  - Hỗ trợ đăng nhập CloudMES (`SSO`, `CLOUDMES` + Captcha, hoặc `BROWSER` lấy token qua Chrome/Edge) ngay trên Web UI (`MesLoginModal`, nút `MES` trên HeaderBar) hoặc qua Headless CLI.
  - Tự động tra cứu IP máy test từ Serial Number khi bỏ trống ô IP trên Web UI (nút **Tra IP MES**, `POST /api/mes/resolve`) hoặc khi chạy CLI chỉ truyền `--sn` mà không cần nhớ IP trạm.
  - Phiên đăng nhập MES được lưu an toàn tại `reports/.mes_session.json` (mã hóa DPAPI Windows), tự động đăng nhập lại ngầm khi hết hạn (HTTP 401), và chia sẻ an toàn trong mạng LAN (chỉ Localhost/Admin mới được phép đăng nhập/đổi tài khoản).

- **Giao diện Web UI Mặc định (`web/`) + Python Web Backend (`module/web_*.py`)**:
  - Chạy trực tiếp `Chay_Tool_Log.bat` hoặc `python extract_mfg_logs.py` sẽ tự khởi chạy Web Server (`0.0.0.0:8765`, có `--local-only` nếu chỉ dùng nội bộ) và mở trình duyệt với các tab: **Remote**, **Fleet**, **Local/Batch**, **Reports**, **Cycle Time**, **Settings/Admin (`FT`/`123`)**, hỗ trợ đa ngôn ngữ `VI/EN/ZH`, Light/Dark theme, `Ctrl+K` Command Palette, nhiều hàng IP–SN (`+`/`-`) và bộ phân tích dải IP/SN (`188 ~ 190`, `1VAD4YB005 ~ 008`).
  - Chế độ Headless CLI giữ nguyên 100% các cờ dòng lệnh, đồng thời gỡ bỏ `module/cli_ui.py` cũ và rút gọn kiến trúc module phẳng.

- **Quét đa trạm tự động (`--fleet-scan` / Menu `[8]`) & Tối ưu Bridge (`BridgeSessionPool`)**:
  - Cho phép tìm và trích xuất/tải log hàng loạt trên nhiều trạm test (toàn bộ Line 1–3, theo Line hoặc dải IP) mà không cần nhớ chính xác IP từng trạm, tự động quét bù lỗi kênh SSH thoáng qua.
- **Lọc Log Thông minh & Tải Gói Gốc (`--stage`, `--status`, `--all-logs`, `--download-only`)**:
  - Mặc định ưu tiên công đoạn hoàn thiện `rbod_fin2`/`jbod_cto` và kết quả `PASS` mới nhất (đọc trạng thái `PASS`/`FAIL`/`RUN` trực tiếp bên trong file `.zip` từ xa mà không cần tải toàn bộ archive); hiển thị cột `Công đoạn` rõ ràng, hỗ trợ phím `S` để hiện tất cả gói ẩn, `--batch-dir` tự khử trùng theo SN và Selective Fast Fetch tối ưu theo công đoạn.

- **Kiến trúc Module hóa (`module/`)**: Phân tách rõ ràng các module phẳng (`log_io`, `parser_registry`, `msa2070_common`, `msa2070_cli_render`, `msa2070_raw_render`, `extract_chassis_5u_f8jvr`, `remote_commands`, `remote_workflow`, `batch_workflow`, `fleet_engine`, `log_table_format`, `web_auth`, `web_jobs`, `web_server`, `web_handlers_*` cùng các parser chuyên biệt), bảo toàn tương thích tuyệt đối cho Headless CLI và launcher.
- **Hỗ trợ Dòng Sản phẩm HPE MSA 2070 / JBOD Enclosure (FAIR)**:
  - `P61070-001`: Xuất `FW_<SN>.txt` (7 lệnh chuẩn FAIR trang 4–12 giống `P71558-001` / `S3T80-62001`, giữ đủ Controller A & B, 12 LFF / 24 SFF slots, 16Gb FC ports, `show license`, `show fru detail`, `show fru secrets detail`, `show certificates`) và `FW_RAW_<SN>.md` (bảng Markdown `Versions` & `PSU Versions` 2 cột + dump YAML) từ `test_mfg_restore_default_setting` và `test_restore_defaults_factory_remove_certs`.
  - `P61071-001`: Xuất `FW_<SN>.txt` (7 lệnh chuẩn FAIR trang 4–13 gồm cổng iSCSI + khối 11 trường `Port Details`, giữ đủ Controller A & B, 12 LFF / 24 SFF slots, `show license`, `show fru detail`, `show fru secrets detail`, `show certificates`) và `FW_RAW_<SN>.md`, xác thực chéo SN theo `RAID_IOM` Controller A/B (`ctrla`/`ctrlb`).
  - `P61073-001`: Xuất `FW_<SN>.txt` (7 lệnh chuẩn FAIR Rev J trang 4–12 gồm cổng 12Gb SAS kèm `Topo(C)`/`Lanes Expected`/`Active Lanes`/`Disabled Lanes`, giữ đủ Controller A & B, 12 LFF / 24 SFF slots, `show license`, `show fru detail`, `show fru secrets detail`, `show certificates`) và `FW_RAW_<SN>.md`, xác thực chéo SN theo `RAID_IOM` Controller A/B (`ctrla`/`ctrlb`).
  - `P71558-001`: Xuất `FW_<SN>.txt` (7 lệnh chuẩn FAIR trang 4–16 giống `S3T80-62001`, giữ đủ Controller A & B, 24 SFF slots, 32Gb FC ports, `show license`, `show fru detail`, `show fru secrets detail`, `show certificates`) và `FW_RAW_<SN>.md`, xác thực chéo SN theo `RAID_IOM` Controller A/B (`ctrla`/`ctrlb`).
  - `S1H41-62001`: Xuất `FW_<SN>.txt` (6 lệnh chuẩn gồm `show license`, đầy đủ Controller A & B, Ports A & B) và `FW_RAW_<SN>.md`.
  - `S1H42-62001`: Xuất `FW_<SN>.txt` (8 lệnh chuẩn gồm `show frus detail`, `show frus secrets detail`, 24 SFF slots, Ports 16Gb và `show advanced-settings`) và `FW_RAW_<SN>.md`.
  - `S1H44-62001`: Xuất `FW_<SN>.txt` (8 lệnh chuẩn gồm `show frus detail`, `show frus secrets detail`, 24 SFF slots, Ports 10/25GbE iSCSI kèm `Port Details` và `show advanced-settings`) và `FW_RAW_<SN>.md`.
  - `S1H47-62001`: Xuất `FW_<SN>.txt` (8 lệnh chuẩn gồm `show frus detail`, `show frus secrets detail`, 12 LFF slots, Ports SAS 12Gb kèm Lanes và `show advanced-settings`) và `FW_RAW_<SN>.md`.
  - `S1H48-62001`: Xuất `FW_<SN>.txt` (8 lệnh chuẩn gồm `show frus detail`, `show frus secrets detail`, 24 SFF slots, Ports SAS 12Gb kèm Lanes và `show advanced-settings`) và `FW_RAW_<SN>.md`.
  - `S1H54-62001` (`S1H54A`, `Chas S1H54`) & `S1H55-62001` (`S1H55A`, `Chas S1H55`): Xuất 1 tệp `<SN>.txt` (181 dòng, CRLF, không có CRLF cuối file) trong `<PN>_<SN>/` gồm tóm tắt FW 23 dòng + VPD 16/18/19/49×2/60/61/40/41/48×2 từ Step 06 & Step 07.
  - `S3T80-62001`: Xuất `FW_<SN>.txt` (7 lệnh chuẩn gồm `show fru secrets detail` / `Midplane Information`, 24 SFF slots, 32Gb ports) và `FW_RAW_<SN>.md`.
- **Hỗ trợ Dell 5U 7PNTN & Chuẩn hóa IOM 9D57G**:
  - `7PNTN`: Trích xuất Fan Controller FW ở Step 07, Fan VPD 122–126 ở Step 06, chuẩn hóa VPD 260 dòng.
  - `9D57G`: Nhận diện canister qua VPD 49, bảng validation 140 dòng tới sau `fru_description`, hiển thị chuẩn nhãn `IOM 9D57G` theo tên gói log.
- **Tính năng thông minh kế thừa từ v1.7.x**:
  - Sơ đồ 3 Line, chọn nhanh IP/SN từ Clipboard hoặc lịch sử; trong bảng log, `P` chọn PASS, `F` chọn FAIL, `L` chọn mới nhất, `A` chọn tất cả.
  - Hộp thoại chọn file/thư mục Windows native `[B]`/`[F]`, mở nhanh báo cáo trong Explorer `[O]`, copy đường dẫn `[C]`.
  - `--list-only` chỉ xem kết quả không tải log; batch xuất lỗi vào `retry_failed.csv`.

---

## 1. Khởi động chương trình & Cấu hình Kết nối Từ xa (`config.json`)

### 1.1. Khởi động
Nhấp đúp vào tệp tin **`Chay_Tool_Log.bat`**.

Chương trình sẽ tự động kiểm tra môi trường:
- Nếu chạy từ **PowerShell**, **CMD**, hoặc kết nối từ xa (**SSH**, **WinRM**): Chạy trực tiếp trên console hiện tại mà không tạo cửa sổ tiến trình ngầm.
- Nếu double-click từ **Windows Explorer**: Tự động mở trong **Windows Terminal (`wt.exe`)** nếu có, hoặc tiếp tục trên **CMD**.
- Bộ mã hiển thị Unicode UTF-8 (`chcp 65001`) và mã màu ANSI tự động kích hoạt.
- Ưu tiên sử dụng môi trường Python nhúng đi kèm trong thư mục `python_runtime` (đã tích hợp sẵn `paramiko`), hoặc dùng Python hệ thống.

### 1.2. Cấu hình Kết nối Từ xa (`config.json`)
Để sử dụng Chế độ `[1]` (Trích xuất trực tiếp từ máy trạm từ xa qua IP + SN), sao chép tệp `config_sample.json` thành `config.json` ngay trong thư mục ứng dụng và điền thông tin xác thực:
```json
{
  "ssh_username": "User",
  "ssh_password": "<Mật_khẩu_trạm_test>",
  "ssh_port": 22,
  "remote_log_path": "C:/Users/User/ctp/logs",
  "default_days": 0,
  "default_latest": 1,
  "connection_mode": "auto",
  "bridge_host": "172.21.168.241",
  "bridge_port": 22,
  "bridge_username": "Checked",
  "bridge_password": "<Mật_khẩu_máy_cầu_nối>",
  "bridge_transport": "auto",
  "bridge_winrm_port": 5985
}
```
> **Lưu ý**: File `config.json` đã được đưa vào `.gitignore` để bảo mật mật khẩu nội bộ. Khi chạy trên máy mạng văn phòng (`172.21.*.*`), chế độ `"connection_mode": "auto"` sẽ tự động đi xuyên qua trạm cầu nối `172.21.168.241` để kết nối tới các trạm test `172.19.*.*`.

---

## 2. Các chế độ làm việc (Menu 1–7)

Khi khởi động, màn hình menu chính hiển thị 7 lựa chọn. Toàn bộ báo cáo phân tích mặc định được lưu tập trung tại **`<Thư_mục_App>/reports/<PN>_<Target_SN>/`** (tự động fallback về `<Target_SN>/` nếu không xác định được Part Number):

```text
┌─────────────────────────────────────────────────────────────────────┐
│  CÔNG CỤ TRÍCH XUẤT LOG TỰ ĐỘNG (IO, CHASSIS & PSU UNITS) - v1.9.2  │
└─────────────────────────────────────────────────────────────────────┘

Vui lòng chọn chế độ làm việc:
   [1] 🌐 Trích xuất trực tiếp từ Máy Trạm Từ Xa qua IP + SN (Indirect Bridge -> ./reports)
   [2] Trích xuất 1 thư mục / file nén log nội bộ (Single Folder / Archive -> ./reports)
   [3] Quét và trích xuất hàng loạt từ thư mục gốc (Batch Subfolders & Archives -> ./reports)
   [4] Đọc danh sách trích xuất từ file CSV / TXT (Batch CSV Import -> ./reports)
   [5] Tạo file CSV mẫu (mau_danh_sach_log.csv)
   [6] ⏱ Phân tích nhanh Cycle Time & Chẩn đoán lỗi (Cycle Time & Failure Analyzer)
   [7] 🔬 Đối chiếu kết quả với thư mục Golden Sample (Golden Sample Diff Verifier)

   👉 Chọn nhanh số (1-7) hoặc nhấn Enter để chọn [1]:
```

### Chế độ [1]: 🌐 Trích xuất trực tiếp từ Máy Trạm Từ Xa qua IP + SN (Indirect Bridge -> `./reports`)
- **Bước 1**: Chọn trên **Sơ đồ IP 3 Line (`Line 3` │ `Line 2` │ `Line 1`)** hoặc nhập thủ công địa chỉ IP máy trạm test:
  - **Chọn trực quan trên Sơ đồ**: Dùng phím mũi tên `↑` `↓` `←` `→` di chuyển qua 60 trạm trong `Line 3 (.172–.199)`, `Line 2 (.141–.160)`, `Line 1 (.121–.140)` và nhấn `Enter` để chọn.
  - **Gõ tắt 1 octet theo sơ đồ**: `.174` hoặc `174` $\rightarrow$ tự động mở rộng thành `172.19.116.174`
  - **Gõ tắt 2 octet cuối**: `116.174` hoặc `116174` $\rightarrow$ tự động mở rộng thành `172.19.116.174`
  - **IP đầy đủ bất kỳ**: `172.19.116.174`, `172.21.168.241`, v.v.
- **Bước 2**: Nhập 1 hoặc nhiều Serial Number cần lấy báo cáo, phân tách bằng dấu phẩy (hoặc nhấn `Enter` để tự động lấy SN từ Clipboard).
- **Bước 3**: Chọn số lượng bản log mới nhất cần lấy cho mỗi SN (nhấn `Enter` để mặc định lấy `1` bản mới nhất, hoặc nhập `0` để lấy tất cả).
- **Bước 4**: Chọn có lưu lại bản nén `.zip` gốc đầy đủ vào `./downloads/<IP>/` hay không (nhấn `Enter` = Không, chỉ tải chọn lọc **Selective Fast Fetch** và trích xuất thẳng vào `./reports/<PN>_<SN>/` trong 1–3 giây).
- **Sau khi hoàn tất**:
  - Báo cáo phân tích nằm gọn trong `<App_Dir>/reports/<PN>_<SN>/` (fallback `<SN>/` khi thiếu PN) kèm `Cycle_Time_Summary.csv` và `ERROR_SUMMARY.txt` (nếu có lỗi).
  - Nhấn **`[O]`** để mở ngay thư mục báo cáo trong Windows Explorer, **`[R]`** để quay về Menu chính, hoặc **`[Enter]`/`[Q]`** để thoát.

### Chế độ [2]: Trích xuất 1 thư mục / file nén log nội bộ (`-> ./reports`)
- Dán đường dẫn thư mục log, đường dẫn file nén (`.zip`, `.tar.gz`, `.tgz`, `.tar.xz`), hoặc nhập trực tiếp IP trạm test (`116.174` -> tự động chuyển sang chế độ Remote).
- **Mẹo nhanh**: Gõ **`B`** để mở cửa sổ chọn thư mục Windows, hoặc gõ **`F`** để mở cửa sổ chọn file nén `.zip`/`.tar.gz`.
- Nhấn `Enter` ở bước chọn thư mục xuất để lưu mặc định vào **`<App_Dir>/reports/<PN>_<Target_SN>`**.

### Chế độ [3]: Quét và trích xuất hàng loạt (Batch Subfolders & Archives `-> ./reports`)
- Áp dụng khi bạn có một thư mục cha chứa nhiều thư mục log con hoặc các file `.zip` log của nhiều máy test.
- Công cụ tự động duyệt đệ quy, trích xuất song song đa luồng (mặc định 4 luồng) vào `<App_Dir>/reports/<PN>_<Target_SN>/`, hiển thị bảng tổng hợp kèm `Cycle Time` và xuất file **`<App_Dir>/reports/Cycle_Time_Summary.csv`**.

### Chế độ [4]: Đọc danh sách trích xuất từ file CSV / TXT (Batch CSV Import `-> ./reports`)
- Hỗ trợ cả đường dẫn thư mục lẫn đường dẫn file `.zip` / `.tar.gz` trong cột `LogPath`. Nếu để trống `OutputBaseDir`, báo cáo sẽ tự động lưu vào `<App_Dir>/reports/<PN>_<Target_SN>/`.

### Chế độ [5]: Tạo file CSV mẫu
- Tự động tạo tệp `mau_danh_sach_log.csv` chuẩn định dạng ngay trong thư mục công cụ.

### Chế độ [6]: ⏱ Phân tích nhanh Cycle Time & Chẩn đoán lỗi (Cycle Time & Failure Analyzer)
- Quét siêu tốc 1 thư mục log, file `.zip` hoặc cả thư mục mẹ để lấy thông tin thời gian kiểm thử (`Total Cycle Time`, `Avocado Active Time`, `Part_Number`, `Station_ID`, `Employee_ID`, `Pass/Fail/Skip`) và xuất bảng **`<App_Dir>/reports/Cycle_Time_Summary.csv`**.

### Chế độ [7]: 🔬 Đối chiếu kết quả với thư mục Golden Sample (Golden Sample Diff Verifier)
- Kiểm tra đối chứng 100% Byte-for-Byte giữa thư mục báo cáo vừa trích xuất và thư mục mẫu chuẩn (Golden Sample) theo mã băm **SHA256**, kích thước byte, số dòng và `unified_diff`. Hỗ trợ tương thích ngược cả thư mục mẫu Type-A mới lẫn thư mục mẫu tên cũ (`FW.txt`, `VPD.txt`, `FW_VPD.txt`, `FW_RAW.md`, bộ 6 file Juno và file PSU).

---

## 3. Quy cách tệp tin báo cáo sinh ra (`<App_Dir>/reports/<PN>_<Target_SN>/`, chuẩn Type-A)

> **Quy tắc thư mục & tên tệp Type-A**:
> - **Thư mục đơn vị**: `<PN>_<SN>/` (viết hoa PN đã chuẩn hóa ký tự an toàn; tự fallback `<SN>/` nếu không xác định được PN; không lồng kép nếu đường dẫn xuất đã kết thúc bằng `<PN>_<SN>` hoặc `<SN>`).
> - **Nhóm 1 tệp `.txt`**: `<SN>.txt` (2U `NP0W0`/`J2PTD`, 2U12 `G1JNY`/`WTK5R`, 2U24 `TYNP0`/`W7DDK`, Fan 5U `11JVX`, IOM `RPC73`/`9D57G`/`6GHWJ`/`XR0PC`, PSU `DYJW5`/`0R4C4`, HPE MSA 2U JBOD `S1H54-62001` / `S1H55-62001`).
> - **Nhóm 2 tệp `.txt`**: `FW_<SN>.txt` và `VPD_<SN>.txt` (IO chuẩn `TD214`/`SAF...`, Chassis 5U `W47DG`/`7PNTN`/`F8JVR`).
> - **Nhóm HPE MSA**: `FW_<SN>.txt` và `FW_RAW_<SN>.md` (`P61070-001`, `P61071-001`, `P61073-001`, `P71558-001`, `S1H41-62001`–`S1H48-62001`, `S3T80-62001`).
> - **Nhóm Juno 4U (`FVB...`)**: 6 tệp `FW_<SN>.txt`, `VPD_<SN>.txt`, `GETVPD_<SN>.txt`, `VER_<SN>.txt`, `Restore_Default_<SN>.txt`, `Provisioning_State_<SN>.txt`.

- **IO Controller chuẩn (`SAF...`)**: `FW_<SN>.txt`, `VPD_<SN>.txt`.
- **IO HPE MSA (`P61070-001`, HPE MSA 2070 16G FC Controller / IOM)**: nhận diện theo PN trong metadata hoặc tên gói log 2 controller (kèm SN 10 ký tự như `1VAD4YB005`/`1VAD4YB00T`, `1VAD4YB000`/`1VAD4YB007`, `2MXD2YG0S0`/`2MXD2YG0S2`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR Rev J trang 4–12 với đủ 7 lệnh không lọc bớt controller: `# show firmware-bundles`, `# show system`, `# show license`, `# show fru detail`, `# show fru secrets detail`, `# show configuration` gồm cả A & B, Ports 16Gb A/B, 12 LFF hoặc 24 SFF slots, và `# show certificates` A & B) và `FW_RAW_<SN>.md` (kèm Target SN, `Controller A/B (ctrla/ctrlb)`, bảng Markdown `Versions` và `PSU Versions`), xác thực chéo SN theo `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
- **IO HPE MSA (`P61071-001`, HPE MSA 2070 iSCSI Controller / IOM)**: nhận diện theo PN trong metadata hoặc tên gói log 2 controller (kèm SN 10 ký tự như `1VAD4YB00W`/`1VAD4YB00Y`, `ACVD1RW3LL`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR Rev J trang 4–13 với đủ 7 lệnh không lọc bớt controller, `Product ID: MSA 2070 iSCSI`, Ports A/B 10/25GbE iSCSI `iqn...` kèm khối 11 trường `Port Details` cho từng cổng, 12 LFF hoặc 24 SFF slots, và `# show certificates` A & B) và `FW_RAW_<SN>.md` (kèm Target SN, `Controller A/B (ctrla/ctrlb)`, bảng Markdown `Versions` và `PSU Versions`), xác thực chéo SN theo `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
- **IO HPE MSA (`P61073-001`, HPE MSA 2070 SAS Controller / IOM)**: nhận diện theo PN trong metadata hoặc tên gói log 2 controller (kèm SN 10 ký tự như `1VAD4YB02B`/`1VAD4YB01W`, `ACVD1RW1QL`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR Rev J trang 4–12 với đủ 7 lệnh không lọc bớt controller, `Product ID: MSA 2070 SAS`, Ports A/B chuẩn 12Gb SAS kèm `Topo(C)`/`Lanes Expected`/`Active Lanes`/`Disabled Lanes`, 12 LFF hoặc 24 SFF slots, và `# show certificates` A & B) và `FW_RAW_<SN>.md` (kèm Target SN, `Controller A/B (ctrla/ctrlb)`, bảng Markdown `Versions` và `PSU Versions`), xác thực chéo SN theo `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
- **IO HPE MSA (`P71558-001`, HPE MSA 2070 32G FC Controller / IOM)**: nhận diện theo PN trong metadata hoặc tên gói log 2 controller (kèm SN 10 ký tự như `1VAD4YB02J`/`1VAD4YB02S`, `ACVD1GW00M`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 5 FAIR trang 4–16 với đủ 7 lệnh không lọc bớt controller: `# show firmware-bundles`, `# show system`, `# show license`, `# show fru detail`, `# show fru secrets detail`, `# show configuration` gồm cả A & B, Ports 32Gb A/B, 24 SFF slots, và `# show certificates` A & B) và `FW_RAW_<SN>.md` (kèm Target SN, `Controller A/B (ctrla/ctrlb)`, bảng Markdown `Versions` và `PSU Versions`), xác thực chéo SN theo `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
- **IOM 6GHWJ & XR0PC (`SAF...` DELL CONTROLLER)**: nhận diện theo PN `6GHWJ` hoặc `XR0PC` (hỗ trợ `0`/`DH-`) trong metadata, tên gói log hoặc PCD `Initializing PCD Object` ở Step 07 (`vpd_validation`). Cả hai xuất 1 tệp `<SN>.txt` (148 dòng, không có CRLF cuối file): 9 dòng `|0250|Canister firmware`..`CPLD` (gán `ctrla`/`ctrlb` theo mapping thiết bị Step 02), bảng `FW match` (Step 02 — `6GHWJ` bỏ tiền tố timestamp kèm dòng 40 `\t`; `XR0PC` giữ nguyên timestamp Step 02 kèm dòng 40 trống sạch), khối `VPD 49 (1) - Canister Customer` (`0000:`–`00d0:`, dòng trống, `0360:`–`03b0:`) và bảng `Checking <ctrl> customer VPD (ID = 49)` đến hết đường kẻ sau `fru_description` (khớp SN đích).
- **IOM RPC73 / 9D57G (`SAF...` có VPD 49 chứa 'RPC73')**: Dòng SP ưu tiên PN trong tên gói log. Báo cáo `<SN>.txt`. Với log dùng mã `|3898|`, chọn canister theo SN trong VPD 49: PN `RPC73` và `9D57G` lấy bảng validation đến hết dấu phân cách sau `fru_description` (140 dòng theo mẫu hiện hành), giữ CRLF ở cuối file. Log kiểu cũ giữ báo cáo 139 dòng.
- **Chassis 5U Dell (`SGF...` / `W47DG` / `5U84`)**: `FW_<SN>.txt` (21 dòng), `VPD_<SN>.txt` (216 dòng).
- **Chassis 5U Dell (`7PNTN`)**: nhận diện theo PN trong metadata hoặc tên gói log. `FW_<SN>.txt` (31 dòng) thêm 5 cặp Fan Controller từ step 07 trước phần Sled. `VPD_<SN>.txt` (260 dòng theo mẫu) lấy VPD 16 đến `0090`, VPD 18 đến `00a0` rồi thêm `0360`/`0370`, WWN và các nhóm Customer VPD 18 từ step 07. Từ step 06 lấy cột trái `0000:`–`0050:` của cả 8 Canister VPD 48 và 5 Fan VPD `122–126`, giữ offset. Các mã của Customer VPD được giữ nguyên. Nếu dữ liệu bắt buộc thiếu hoặc mâu thuẫn, công cụ báo lỗi trước khi ghi báo cáo.
- **Chassis 5U Dell (`F8JVR`)**: nhận diện theo PN hoặc tự động từ Step 07 (`vpd_validation`) khi `part_number`/`customer_pn` hoặc `vpd type: 5` xác thực `F8JVR` (`ASSY,CHAS,RKMNT,5U84NPCM`). `FW_<SN>.txt` (36 dòng) gồm 27 dòng trạng thái Step 07 (3 Midplane + 6 PCM + 10 Fan + 8 Sled) không có `|0250|` và 8 dòng `gncli exp:0..7 set_ebodvpd 2 <wwn>`. `VPD_<SN>.txt` (290 dòng) gồm VPD 16 (`0000:`–`0090:`), VPD 18 (`0000:`–`00a0:` + `0360:`–`0380:`), 8 khối Canister VPD 48 (`0000:`–`0060:` từ Step 06), 5 khối `set_midplanevpd` `2, 3, 5, 7, 8`, toàn bộ 15 trường `Customer VPD (ID = 18)` (bỏ dòng `Converted `, hỗ trợ cả bộ mã `|3898|`/`|3908|`/`|3998|`/`|4004|`/`|4021|` lẫn mã cũ), và 5 khối Fan VPD `122–126` từ Step 06 hoặc fallback `enc_logs/*gem_info.log` kèm cột ASCII 16 ký tự. Thiếu hoặc sai lệch dữ liệu bắt buộc sẽ báo lỗi trước khi ghi tệp.
- **Dell Fan 5U (`11JVX`)**: gói 5 quạt CTO (`FTV...` / `fan0`–`fan4`) nhận diện theo PN `11JVX`/`DH-11JVX` hoặc PCD `Initializing PCD Object - 11JVX` ở Step 07. Khi scan hàng loạt (`--batch-dir`), công cụ tự tách đủ cả 5 SN quạt; mỗi SN sinh 1 tệp `<SN>.txt` trong `11JVX_<SN>/` (28 dòng = 10 dòng `|0250|Fan Controller 0..4` từ Step 07 + dòng trống + đúng khối `VPD 122–126` 17 dòng từ Step 06 giữ nguyên cột trái 72 ký tự `0000:`–`00f0:` khớp với SN đích và kiểm tra chéo `vpd_type 4 -> match` ở Step 07). Thiếu offset hoặc sai SN ở Step 06/07 sẽ báo lỗi trước khi ghi tệp.
- **Chassis HPE MSA (`S1H41-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB004`, `ACVD1DW001`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR Rev D) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 7 lệnh: `# show firmware-bundles`, `# show system`, `# show license`, `# show fru detail`, `# show fru secrets detail` (`Midplane Information`), `# show configuration` (giữ đủ 2 controller A & B, bảng `Versions` và `PSU Versions` 2 cột không dính nhau, Ports A & B kèm `Speed(A)`/`Speed(C)` — để trống `Speed(A)` khi port `Disconnected`, 12 Drive Slots LFF `MSA2070-ENCL-LFF`/`2U12-12Gv3`) từ `test_mfg_restore_default_setting`, và `# show certificates` sau reset cuối cùng (cả 2 controller A & B) từ `test_restore_defaults_factory_remove_certs`. Không cần Step 57/55 (`show firmware-bundles all`).
- **Chassis HPE MSA (`S1H42-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB031`, `2MXD3DG09F`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 8 lệnh: `# show firmware-bundles`, `# show system`, `# show license`, `# show frus detail`, `# show frus secrets detail` (`Midplane Information`), `# show configuration` (đầy đủ 2 controller A & B, bảng `Versions` và `PSU Versions` 2 cột không dính nhau, Ports A & B kèm `Speed(A)`/`Speed(C)` 16Gb, 24 Drive Slots SFF, `MSA2070-ENCL-SFF`/`2U24-12Gv3`), `# show certificates` sau reset cuối cùng (cả 2 controller A & B) từ `test_restore_defaults_factory_remove_certs`, và `# show advanced-settings` (26 thuộc tính chuẩn từ `test_mfg_restore_default_setting`).
- **Chassis HPE MSA (`S1H44-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB02F`, `2MXD43G04Z`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 8 lệnh (`# show firmware-bundles` đến `# show advanced-settings`), với `Product ID: MSA 2070 iSCSI`, controller `P61071-001`, Ports A & B chuẩn 10/25GbE iSCSI (`iqn.2015-11.com.hpe:storage.msa2070...`, kèm khối `Port Details` 11 trường cho từng cổng) và 24 Drive Slots SFF.
- **Chassis HPE MSA (`S1H47-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB001`, `2MXD3DG0BN`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 8 lệnh tương tự `S1H48-62001` (`# show firmware-bundles` đến `# show advanced-settings`), với `Product ID: MSA 2070 SAS`, midplane `P62783-001`, controller `P61073-001`, Ports A & B chuẩn SAS 12Gb (`Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes`, không có `Speed(C)`/SFP) và 12 Drive Slots LFF (`MSA2070-ENCL-LFF`/`2U12-12Gv3`).
- **Chassis HPE MSA (`S1H48-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB02C`, `2MXD3DG0BS`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 8 lệnh tương tự `S1H42-62001` (`# show firmware-bundles` đến `# show advanced-settings`), với `Product ID: MSA 2070 SAS`, controller `P61073-001`, Ports A & B chuẩn SAS 12Gb (`Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes`, không có `Speed(C)`/SFP) và 24 Drive Slots SFF.
- **Chassis HPE MSA JBOD (`S1H54-62001` / `S1H54A` & `S1H55-62001` / `S1H55A`)**: nhận diện theo PN `S1H54-62001`/`S1H54A` (LFF) hoặc `S1H55-62001`/`S1H55A` (SFF) trong tên gói log, metadata hoặc Step 07 PCD (`Initializing PCD Object`, ưu tiên trước `PSU` để tránh nhận nhầm vì có `PSMI`/`PCM 1`). Sinh 1 tệp `<SN>.txt` (181 dòng, CRLF, không có CRLF cuối file) trong `<PN>_<SN>/` khớp Section 4 Mini FAIR trang 2–4: tóm tắt 23 dòng FW/VPD/PCM cuối cùng ở Step 07 (`Canister firmware`..`Battery 2 firmware`), `VPD 16` (`AFTER` + `BEFORE` diff `0000..00b0`) từ Step 06, `VPD 18` & `VPD 19` (`0000..00a0` + `0300..0370`), 2 khối `VPD 49` (`0000..00a0` + `0360..0370`), `VPD 60` & `VPD 61` (`0000..00a0` + `0360..0380`) từ Step 07, cùng `VPD 40`, `VPD 41` (`0000..0060` cột trái Step 06) và 2 khối `VPD 48` (`0000..0050` cột trái Step 06). Đối chiếu chéo `customer_sn`/`tla_sn` trước khi ghi.
- **Chassis HPE MSA (`S3T80-62001`)**: nhận diện theo PN trong metadata hoặc tên gói log (kèm SN 10 ký tự như `1VAD4ZB02Z`, `ACVD23W00X`). Sinh 2 tệp `FW_<SN>.txt` (định dạng MSA CLI theo Section 4 FAIR) và `FW_RAW_<SN>.md` (dữ liệu thô `key: value` + bảng Markdown 2 cột `Versions` và `PSU Versions`). Gồm đúng 7 lệnh: `# show firmware-bundles`, `# show system`, `# show license`, `# show fru detail`, `# show fru secrets detail` (`Midplane Information`), `# show configuration` (đầy đủ 2 controller A & B, bảng `Versions` và `PSU Versions` 2 cột không dính nhau, Ports A & B kèm `Speed(A)`/`Speed(C)`, 24 Drive Slots SFF, `MSA2070-ENCL-SFF`/`2U24-12Gv3`) từ `test_mfg_restore_default_setting`, và `# show certificates` sau reset cuối cùng (cả 2 controller A & B) từ `test_restore_defaults_factory_remove_certs`.
- **Chassis 2U12 Dell (`G1JNY` / `WTK5R`, mã `SGF...`)**: nhận diện theo PN `G1JNY`/`WTK5R` (hỗ trợ tiền tố `0`/`DH-`) trong tên gói log, metadata hoặc PCD `Initializing PCD Object` ở Step 07 (`vpd_validation`). Sinh tệp `<SN>.txt` (129 dòng với CRLF ở cuối file theo mẫu chuẩn): 3 dòng `|0250|Midplane` gần nhất trước VPD 18, khối `VPD 18 (1) - Midplane Customer A` (`|0608|`, `|0609|`, `0000:`–`00d0:`), dòng trống, `0340:`–`03a0:`, dòng trống, và bảng `Checking chassis customer VPD (ID = 18)` (mã `|3898|`/`|4004|`/`|4021|` giữ các dòng `|1529|Converted ...`) đến hết đường kẻ sau `fru_description` + đối chiếu chéo `serial_number`. Thiếu offset hoặc sai SN sẽ báo lỗi trước khi ghi tệp.
- **Chassis 2U24 Dell (`TYNP0` / `W7DDK`, mã `SGF...`)**: nhận diện theo PN `TYNP0`/`W7DDK` (hỗ trợ tiền tố `0`/`DH-`) trong tên gói log, metadata hoặc PCD `Initializing PCD Object` ở Step 07 (`vpd_validation`). Sinh tệp `<SN>.txt` (126 dòng, không có CRLF ở cuối file): 3 dòng `|0250|Midplane` gần nhất trước VPD 18, khối `VPD 18 (1) - Midplane Customer A` (`|0608|`, `|0609|`, `0000:`–`00e0:`), dòng trống, `0360:`–`0390:`, dòng trống, và bảng `Checking chassis customer VPD (ID = 18)` (`|3898|`/`|1529|`/`|4004|`/`|4021|`, loại trừ VPD 19) đến hết đường kẻ sau `fru_description` + đối chiếu chéo `serial_number`.
- **Chassis 2U (`SGF...`)**: `<SN>.txt` (các dòng 2U truyền thống như `NP0W0`, `J2PTD`, trong `<PN>_<SN>/`).
- **Chassis 4U Juno (`FVB...`)**: Bộ 6 file (`FW_<SN>.txt`, `GETVPD_<SN>.txt`, `VER_<SN>.txt`, `VPD_<SN>.txt`, `Restore_Default_<SN>.txt`, `Provisioning_State_<SN>.txt`).
- **PSU 2U & 5U (`PMV...` / `DYJW5` / `0R4C4`)**: `<SN>.txt` trong `DYJW5_<SN>/` hoặc `0R4C4_<SN>/` (117 dòng cho 2U `DYJW5` / 116 dòng cho 5U `0R4C4`).
- **Báo cáo Phụ trợ & Chẩn đoán Tự động**:
  - **`reports/Cycle_Time_Summary.csv`**: Chứa 24 cột thống kê thời gian test, trạm test, nhân viên và trạng thái từng máy.
  - **`reports/<PN>_<SN>/ERROR_SUMMARY.txt`** (fallback `<SN>/ERROR_SUMMARY.txt`): Tự động sinh ra khi máy test có bước `FAIL`/`ERROR`, dừng giữa chừng (`VPD rendering failed`), hoặc có cảnh báo `mismatch`.

---

## 4. Chạy trực tiếp qua dòng lệnh (CLI / PowerShell / WinRM / SSH)

### Các cờ lệnh Kết nối Từ xa (Remote Indirect Bridge):
- `--ip <IP>`: Địa chỉ IP máy trạm test (vd: `116.174`, `116174`, hoặc `172.19.116.174`).
- `--sn <SN1,SN2>`: Một hoặc nhiều Serial Number cần tìm và trích xuất.
- `--latest <N>`: Chỉ lấy `N` bản log mới nhất của mỗi SN (mặc định đọc từ `config.json`: `1`).
- `--days <D>`: Chỉ tìm log trong `D` ngày gần nhất (`0` = không giới hạn).
- `--keep-raw-zip`: Lưu thêm bản `.zip` đầy đủ của thư mục log vào `<App_Dir>/downloads/<IP>/`.
- `--stage <list>`: Lọc log từ xa theo công đoạn, cách nhau dấu phẩy (mặc định từ `config.json`: `rbod_fin2,jbod_cto`; hỗ trợ alias `fin2`, `cto`, `fin1`, `bft`, `fqa`, `psu`, `generic`, hoặc `all`).
- `--status <pass|fail|run|all>`: Lọc log từ xa theo trạng thái (mặc định từ `config.json`: `pass`; khi bật `--diagnose` sẽ tự nới sang `all` để phân tích lỗi). Hỗ trợ đọc cả metadata/tail log bên trong file `.zip` từ xa trên Linux/Windows.
- `--all-logs`: Tắt bộ lọc công đoạn/trạng thái mặc định để xem hoặc tải mọi log khớp SN.
- `--download-only`: Chỉ tải gói log đầy đủ (`.zip`) về `<App_Dir>/downloads/<IP>/` (hoặc `--output-dir`) mà không giải nén trích báo cáo.
- `--fleet-scan [SCOPE]`: Quét đa trạm tìm SN không cần nhớ IP (mặc định `all` = toàn bộ 52 trạm active Line 1–3; hỗ trợ `line1`/`line2`/`line3`, `all-stations`, hoặc dải IP như `172-195`, `116.180-185,174`). Dùng chung bộ lọc `rbod_fin2`/`jbod_cto` + `PASS` + mới nhất, có thể kết hợp `--download-only`, `--list-only`, `--all-logs`, hoặc menu `[8]`.
- `--scan-timeout <giây>`: Giới hạn timeout kết nối/quét mỗi trạm khi chạy `--fleet-scan` (mặc định: `5`).
- `--connection <auto|direct|bridge>`: Chế độ kết nối (mặc định: `auto`).
- `--bridge-transport <auto|ssh|winrm>`: Giao thức cầu nối (mặc định: `auto`).

> **Hành vi lọc mặc định (cấu hình tại mục `log_filter` trong `config.json`)**:
> Ưu tiên các gói `PASS` mới nhất thuộc `rbod_fin2` hoặc `jbod_cto`. Nếu không thấy gói khớp: chế độ tương tác (`[1]`) và `--list-only` tự fallback sang công đoạn khác (vd `psu_test`, `chassis_generic`, `rbod_bft`) hoặc toàn bộ gói tìm được; người dùng có thể gõ **`S`** khi chọn để hiện lại toàn bộ các gói bị ẩn. Chế độ tự động/batch chỉ fallback sang công đoạn khác còn `PASS` và **không** tự tải nhầm log `FAIL` (báo lỗi rõ ràng và ghi vào `retry_failed.csv`).

### Các cờ lệnh Nội bộ & Batch:
- `--input-dir <log_dir_or_zip> [--target-sn <sn>] [--output-dir <out_dir>]`: Trích xuất 1 thư mục hoặc file nén `.zip`/`.tar.gz` (mặc định xuất vào `./reports`).
- `--batch-dir <thư_mục_gốc>`: Quét và trích xuất đa luồng tất cả log con / file nén vào `./reports` (mặc định khử trùng theo SN, ưu tiên `PASS` mới nhất của `rbod_fin2`/`jbod_cto`, vẫn giữ fixture không có metadata `-`; thêm `--all-logs` để chạy toàn bộ).
- `--csv-file <đường_dẫn_csv>`: Chạy hàng loạt đa luồng theo file CSV/TXT.
- `--workers <số_luồng>`: Số luồng xử lý song song khi chạy batch (mặc định: `4`).
- `--cycle-time`: Chỉ phân tích nhanh Cycle Time & Test Metadata và xuất `./reports/Cycle_Time_Summary.csv`.
- `--verify-sample <thư_mục_sample>`: Đối chiếu 100% Byte-for-Byte (SHA256) kết quả trích xuất với thư mục mẫu chuẩn.
- `--diagnose`: Bắt buộc tạo báo cáo chẩn đoán `ERROR_SUMMARY.txt`.
