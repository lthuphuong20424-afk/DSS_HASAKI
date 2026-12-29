# 08. UI/UX Specification — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Design System | **`DEC-05`** — Hasaki Brand Palette + Ngôn ngữ bán lẻ đời thường |
| Phạm vi màn hình | **`14` màn hình (`S01–S14`)** trên 1 hệ điều hướng duy nhất ẩn/hiện theo RBAC |
| Trạng thái `CP-28` | `PENDING` (High-fi wireframe đang hoàn thiện trực tiếp bằng React + Tailwind v4 song song Phase 4–9) |

---

## 1. Hệ thống màu sắc & Typography đã phê duyệt (`DEC-05`)

| Token | Mã màu / Font | Mục đích sử dụng |
| --- | --- | --- |
| Primary Brand | **`#306E51`** (Hasaki Green) | Header, sidebar active, nút hành động chính, KPI nhấn |
| Accent / Highlight | **`#FF6600`** (Hasaki Orange) | Badge ưu tiên, điểm nhấn cảnh báo vừa, CTA nổi bật |
| Canvas Background | `#F8FAF9` | Nền tổng thể toàn ứng dụng |
| Card / Surface | `#FFFFFF` | Thẻ KPI, bảng dữ liệu, modal/drawer |
| Primary Text | `#1F2937` | Tiêu đề & nội dung chính |
| Muted Text | `#64748B` | Nhãn phụ, chú thích, disclaimer `EX-01` |
| Typography | **`Inter`** (web) / `Calibri` (tài liệu xuất) | Hiển thị số rõ ràng (`tabular-nums` cho KPI/giá) |

### Quy tắc ngôn ngữ giao diện (`DEC-05`)
- Dùng tiếng Việt bán lẻ dễ hiểu cho Category/Marketing Manager (vd. không hiện `Alternative_Group = PRIORITY`, mà hiện **"Ưu tiên xem xét"** theo `CP-23`).
- Mọi màn hình & báo cáo có footer/banner disclaimer khoa học **`EX-01`**: *"Số liệu dựa trên snapshot Hasaki.vn ngày 24–25/12/2026; mô hình hỗ trợ phân tích tương đồng & đồng xuất hiện thống kê, không phải dự báo doanh số hay kết luận nhân quả."*

---

## 2. Quy ước hiển thị số liệu & Badge bắt buộc

| Thành phần UI | Quy tắc hiển thị | Căn cứ |
| --- | --- | --- |
| Điểm tương đồng (`Similarity_Score`) | Lưu gốc **`0–1`** trong DB/API; hiển thị **`0–100`** trên UI kèm tooltip ngưỡng `P50 = 19.35`, `P75 = 36.17` | `CP-22`, `SS-01` |
| Nhóm phương án 1 (`PRIORITY`) | Nhãn UI: **"Ưu tiên xem xét"** kèm badge **"Cần xác nhận ngân sách"** | `CP-23`, `CP-07` |
| Nhóm phương án 2 (`CONDITIONAL`) | Nhãn UI: **"Có điều kiện / Thiếu dữ liệu"** (màu vàng/cam) | `CP-20` |
| Nhóm phương án 3 (`REFERENCE_ONLY`) | Nhãn UI: **"Tham khảo (mẫu nhỏ / đảo chiều TEST)"** | `CP-01`, `CP-20` |
| Nhóm phương án 4 (`NOT_APPLICABLE`) | Nhãn UI: **"Bị chặn đẩy bán (`OUT_OF_STOCK`)"** | `PE-01`, `CP-20` |
| Cảnh báo mẫu nhỏ `C156` / `C103` | Badge: *"Cảnh báo mẫu nhỏ trên tập TEST (`C156: n=13`, `C103: n=29`)"* | `OI-04` |
| `KPI` Dashboard | Tách rõ **`1.734`** (Tổng High) và **`1.076`** (Tiềm năng ưu tiên `IN_STOCK` & Not BS) | `CP-21` |

---

## 3. Danh mục 14 màn hình (`S01` → `S14`)

| Screen ID | Tên màn hình | Workspace | Actor | Module | Func ID | Loại | Priority | Status (Design) | React Implementation Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `S01` | Tổng quan điều hành | Dùng chung | CAT, MKT, ADM | `M01` | `F01a/b` | Trang chính | `P0` | `APPROVED` | **Done & verified browser** (ECharts + KPIs) |
| `S02` | Tra cứu sản phẩm | Dùng chung | CAT, MKT | `M02` | `F02` | Trang chính | `P0` | `APPROVED` | `CatalogAndClustersPanel.tsx` (cần confirm browser sau fix import) |
| `S03` | Chi tiết sản phẩm | Dùng chung | CAT, MKT | `M02` | `F03` | Drawer | `P0` | `APPROVED` | `CatalogAndClustersPanel.tsx` |
| `S04` | Phân tích phân khúc | Category | CAT, MKT | `M03` | `F04a/b` | Trang chính | `P0` | `APPROVED` | `CatalogAndClustersPanel.tsx` |
| `S05` | Khám phá SKU tiềm năng | Category | CAT | `M04` | `F05` | Trang chính | `P0` | `APPROVED` | Pending polish / verify tích hợp S05→S06 |
| `S06` | Quản lý Shortlist | Dùng chung | CAT, MKT | `M08` | `F06a–d` | Trang chính + Drawer | `P0` | `APPROVED` | **Done** (`ShortlistPanel.tsx`) |
| `S07` | Phân tích khuyến mãi | Marketing | MKT | `M05` | `F08` | Trang chính | `P0` | `APPROVED` | Pending polish |
| `S08` | Thư viện luật Apriori | Marketing | MKT | `M05` | `F07` | Tab trong `S07` | `P0` | `APPROVED` | Pending polish |
| `S09` | Đánh giá sản phẩm mới | Category | CAT | `M06` | `F09`, `F10` | Trang chính | `P1` | `CONDITIONAL` | **Done** (`FlowBPanel.tsx`) |
| `S10` | What-if Simulator | Marketing | MKT | `M07` | `F11a/b` | Trang chính | `P1` | `CONDITIONAL` | **Done** (`FlowBPanel.tsx`) |
| `S11` | Decision Workspace | Dùng chung | CAT, MKT | `M08` | `F12`, `F13` | Trang trọng tâm | `P0` | `APPROVED` | In Progress (`ShortlistPanel` + `DecisionRecord`) |
| `S12` | Lịch sử & Báo cáo | Dùng chung | CAT, MKT | `M09` | `F14a/b`, `F15` | Trang chính | `P0` | `APPROVED` | **Done** (`AdminAndReportsPanel.tsx`) |
| `S13` | Quản trị hệ thống | Admin | ADM | `M10` | `F16–F18` | Trang chính (3 tab) | `P0` | `APPROVED` | **Done** (`AdminAndReportsPanel.tsx`) |
| `S14` | Đăng nhập | System | All | `M10` | `F00a` | Trang riêng | `P0` | `APPROVED` | **Done** (`App.tsx`) |

---

## 4. Yêu cầu bố cục chính từng nhóm màn hình
- **`S01` (Dashboard):** Hàng 1 = 4–6 KPI cards thật (`6.953`, `5.494`, `1.372`, `1.076`, tách `1.734` High, `36/55` luật chính ổn định). Hàng 2 = Biểu đồ cột Apache ECharts phân bổ 5 cụm Tier 1 & trạng thái Model (`READY` / `UNAVAILABLE`). Hàng 3 = Disclaimer `EX-01`.
- **`S02`–`S03` (Tra cứu & Drawer chi tiết):** Thanh lọc đa chiều (từ khóa, ngành `C4..C156`, tồn kho — **mặc định không ẩn `OUT_OF_STOCK`**, cụm T1). Bấm dòng mở Drawer `S03` hiện đầy đủ snapshot, cờ `NULL` minh bạch, điểm `0–100` (tooltip ngưỡng P50/P75), và 4 nhóm phương án DSS.
- **`S06` (Shortlist):** Bảng danh sách theo 6 trạng thái (`DRAFT..ARCHIVED`), chi tiết từng SKU kèm badge `CP-26`, luồng comment thread `NEEDS_INFO`, khóa sửa SKU sau `SHARED`.
- **`S09`–`S10` (Luồng B):** Form SP mới độc lập (`S09`) và Simulator What-if độc lập (`S10`) — **tuyệt đối tách riêng thông báo lỗi (`CP-15`)**. Hiện rõ bảng so sánh `Baseline` vs `Scenario` (`Delta Score`, `Cluster Change`, `Rule Change`).
- **`S13` (Admin 3 tab):** Tab 1: Data Runs & Model Artifacts (`READY / UNAVAILABLE`). Tab 2: Quản lý người dùng & khóa/mở tài khoản. Tab 3: Audit Log bất biến.
