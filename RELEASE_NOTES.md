TAG=v1.9.4
TITLE=JA_MFG_Log_Extractor v1.9.4 — Lọc kết quả tìm kiếm tức thì, tự tick dòng đầu & Hệ thống phím tắt nhanh
BODY=
## JA_MFG_Log_Extractor v1.9.4 — Search Results Filter, Auto-Tick 1st Match & Keyboard Shortcuts

Bản phát hành **v1.9.4** bổ sung **thanh lọc kết quả tức thì (`matchesTokens`) kèm tự động tick dòng đầu tiên** trên `RemoteTab`/`FleetTab` và **hệ thống phím tắt nhanh toàn cục + theo từng tab** (`?` / `Ctrl+K`), giúp thao tác sản xuất nhanh hơn trên Web UI mà không thêm thư viện nặng.

### 🌟 Điểm nổi bật trong v1.9.4:
- **Lọc kết quả Search & Tự tick dòng đầu (`RemoteTab.tsx`, `FleetTab.tsx`)**:
  - Lọc đa từ khóa AND không phân biệt hoa/thường kèm bộ đếm `X / Y`, nút xóa nhanh `×` (`Esc`), `Select all` chỉ chọn dòng đang hiển thị.
  - Gõ lọc có kết quả → tự tick **dòng đầu tiên**; 0 khớp → xóa chọn; xóa lọc → khôi phục tick dòng mới nhất; nhấn `Enter` ngay trong ô lọc → gọi Extract trực tiếp.
- **Hệ thống phím tắt nhanh & Modal tra cứu (`shortcuts.ts`, `ShortcutsModal.tsx`, `App.tsx`, `CommandPaletteModal.tsx`)**:
  - Toàn cục: `Ctrl+K` (hỗ trợ `↑`/`↓`/`Enter`), `Alt+1..5` (đổi tab), `Alt+M` (CloudMES), `Alt+,` (Settings), `Alt+L` (VI/EN/ZH), `Alt+T` (Sáng/Tối), `Alt+P` (Smooth/Lite), `?` (bảng phím tắt), `Esc`.
  - Theo tab Remote/Fleet: `Ctrl+Enter` (Search/Scan), `Alt+Enter` (Extract), `/` hoặc `Alt+F`, `Alt+D`, cùng `Alt+I`, `Alt+N`, `Alt+X`, `Alt+V` (Remote) và `Alt+R` (Reports).
- **Đa ngôn ngữ VI / EN / ZH**: Phủ đầy đủ chuỗi dịch cho bộ lọc và phím tắt (0 chuỗi tiếng Việt fix cứng trong `web/src/ui/*.tsx`).

### Cài đặt & Sử dụng:
Giải nén gói `JA_MFG_Log_Extractor_v1.9.4_Windows_x64.zip`, sao chép `config_sample.json` thành `config.json` nếu chưa có, và nhấp đúp `Chay_Tool_Log.bat` để mở Web UI hoặc truyền cờ Headless CLI qua dòng lệnh.
