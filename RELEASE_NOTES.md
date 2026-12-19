TAG=v1.9.3
TITLE=JA_MFG_Log_Extractor v1.9.3 — Quét log mới nhất chỉ cần IP (Bridge-Safe Recent Log Scan, --recent)
BODY=
## JA_MFG_Log_Extractor v1.9.3 — Bridge-Safe IP-Only Recent Log Scan

Bản phát hành **v1.9.3** bổ sung tính năng **Quét log mới nhất chỉ cần IP (`--recent [N]`)** an toàn cho Jump-Host Bridge, cho phép tìm nhanh các lượt chạy mới nhất trên máy trạm mà không cần nhập trước Serial Number.

### 🌟 Điểm nổi bật trong v1.9.3:
- **Backend & CLI (`module/remote_commands.py`, `module/remote_fetcher.py`, `module/remote_workflow.py`, `module/web_handlers_work.py`, `extract_mfg_logs.py`)**:
  - Thêm `build_linux_recent_command()` và `build_windows_recent_command()`: cắt số lượng ngay trên máy trạm **trước khi** đọc metadata PASS/FAIL/RUN để tránh tràn Jump-Host Bridge.
  - Giới hạn an toàn: mặc định `10` log mới nhất / trạm (`5/10/15/20/30`, trần cứng `30`), tối đa `10` trạm / lượt khi để trống SN (vượt → HTTP 400), và `max_workers <= 4` khi đi qua Bridge.
  - Thêm `find_recent_entries()`, `search_remote_recent_runs()`, tự tách SN thật từ tên gói / nội dung log khi `sn_query="*"` ở cả Extract và Download Raw ZIP.
  - Bổ sung cờ CLI `--recent [N]` (mặc định `10`).
- **Giao diện Web UI (`web/src/ui/RemoteTab.tsx`, `web/src/i18n/translations.ts`, `web/src/services/api.ts`)**:
  - Cho phép để trống ô SN khi đã nhập IP (hiện gợi ý `Recent Scan: N log mới nhất / trạm`), thêm dropdown `Recent: 5/10/15/20/30` (lưu `localStorage`), hiển thị badge `Recent Station Logs (N)`, tự tick **1 log mới nhất**.
- **Bộ Kiểm Thử Toàn Diện (183/183 Unit Tests Pass + Vite Build)**:
  - Bổ sung `tests/test_remote_recent_scan.py` và `test_remote_batch_search_ip_only_recent_and_bridge_guard`; toàn bộ 183 unit tests đạt 100% OK.

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.3_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI (`--recent [N]`) qua dòng lệnh.
