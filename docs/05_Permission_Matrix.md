# 05. Permission Matrix (RBAC + Object-Level) — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Mô hình bảo mật | **JWT Bearer + bcrypt + Backend RBAC + Object-level ownership** (`RBAC-01`) |
| Số Actor chính thức | **`3` Actor** (`DEC-04` — **không** tạo Ban Giám đốc thành actor riêng) |

---

## 1. Danh sách Actor & Ranh giới trách nhiệm

| Actor ID | Role Enum | Tên vai trò | Trách nhiệm chính | Phạm vi dữ liệu | Hành động bị cấm |
| --- | --- | --- | --- | --- | --- |
| `CAT` | `CATEGORY_MANAGER` | Category Manager | Phân tích danh mục/phân khúc, tìm SKU tiềm năng, tạo/chia sẻ Shortlist, phản hồi `NEEDS_INFO`, đánh giá SP mới (`S09`), lưu quyết định danh mục | Toàn bộ 7 ngành hàng `ACTIVE` | Không chạy What-if chính thức (`S10`), không quản trị dữ liệu/user (`S13`) |
| `MKT` | `MARKETING_MANAGER` | Marketing Manager | Tiếp nhận Shortlist, phân tích luật Apriori, chạy What-if (`S10`), yêu cầu `NEEDS_INFO`, chọn/lưu phương án khuyến mãi, xuất báo cáo | Toàn bộ 7 ngành hàng `ACTIVE` & Shortlist được giao | Không tạo/sửa Shortlist `DRAFT` của Category (`CP-34`), không nạp/kích hoạt dữ liệu |
| `ADM` | `ADMINISTRATOR` | Administrator | Nạp/validate/kích hoạt bộ dữ liệu & phiên bản, xem trạng thái model & log lỗi, quản lý tài khoản & phân quyền | Quản trị kỹ thuật & metadata | Không sửa kết quả mô hình gốc, không sửa/xóa quyết định nghiệp vụ của Manager |

### Tài khoản mẫu môi trường Local Dev (chỉ dùng cho kiểm thử nội bộ — không commit mật khẩu thật lên Git)
- `cat_manager` → `CATEGORY_MANAGER`
- `mkt_manager` → `MARKETING_MANAGER`
- `admin` → `ADMINISTRATOR`
*(Mật khẩu khởi tạo được cấu hình qua biến môi trường `.env` hoặc seed script nội bộ.)*

---

## 2. Ma trận phân quyền chi tiết (`F00a` → `F18b`)

> **Bắt buộc (`RBAC-01`):** Mọi kiểm tra quyền phải được thực thi ở **Backend FastAPI** (`require_roles(...)` & object-level check), trả `401 Unauthorized` (thiếu/sai token) hoặc `403 Forbidden` (sai quyền). Không được chỉ ẩn nút trên React UI.

| Func ID | Tên chức năng | `CATEGORY_MANAGER` | `MARKETING_MANAGER` | `ADMINISTRATOR` | Object-level / Điều kiện |
| --- | --- | --- | --- | --- | --- |
| `F00a` | Đăng nhập / Đăng xuất | `Execute` | `Execute` | `Execute` | Public login endpoint |
| `F00b` | Phân quyền RBAC backend | `Enforced` | `Enforced` | `Enforced` | System middleware |
| `F01a/b` | Dashboard & KPI tổng quan (`S01`) | `View` | `View` | `View` | `Active Version` |
| `F02–F03` | Tra cứu & Hồ sơ chi tiết SKU (`S02–S03`) | `View` | `View` | `View` | `Active / Historical` |
| `F04a/b` | Phân tích phân khúc T1/T2 (`S04`) | `View` | `View` | `View` | `Active Version` |
| `F05` | Khám phá SKU tiềm năng (`S05`) | `Execute, View` | `View` | `—` | `Active Version` |
| `F06a` | Tạo/Sửa/Xóa Shortlist `DRAFT` (`S06`) | `Create, Edit, Delete` | **`—` (`403`)** | `—` | **Owner only** (`created_by = current_user`) |
| `F06b` | Chia sẻ & Tiếp nhận Shortlist (`S06`) | `Share` | `Accept (IN_REVIEW)` | `—` | Owner / Assignee; khóa sửa SKU sau `SHARED` (`SH-01`) |
| `F06c` | Yêu cầu / Phản hồi `NEEDS_INFO` | `Reply` | `Request, Reply` | `—` | Participant only |
| `F06d` | Lưu trữ Shortlist `ARCHIVED` | `Archive` | `Archive` | `—` | Owner / Assignee |
| `F07` | Thư viện 55 luật Apriori (`S08`) | `View` | `View` | `—` | `Active Version` |
| `F08` | Đối chiếu động 3 chiều luật (`S07`) | `View` | `Execute, View` | `—` | `Active / Historical` |
| `F09–F10` | Đánh giá SP mới (`S09` — Luồng B) | `Execute, Create` | `View` | `—` | Yêu cầu Model `READY` |
| `F11a/b` | What-if Simulation (`S10` — Luồng B) | `View` | `Execute` | `—` | Yêu cầu Model `READY` |
| `F12–F13` | So sánh & Lưu `Decision_Record` (`S11`) | `View, Save` (Danh mục) | `View, Save` (KM) | `No Edit` | Immutable sau khi lưu; `decided_by = current_user` |
| `F14a/b` | Xem lịch sử quyết định (`S12`) | `View` | `View` | `View` (Read-only) | Immutable snapshot |
| `F15` | Xuất báo cáo quyết định (`S12`) | `Export` | `Export` | `—` | Snapshot bound + `EX-01` |
| `F16` | Nạp/Validate/Kích hoạt Version (`S13`) | **`—` (`403`)** | **`—` (`403`)** | `Manage, Activate` | Admin only |
| `F17` | CRUD tài khoản & phân quyền (`S13`) | **`—` (`403`)** | **`—` (`403`)** | `Manage` | Admin only |
| `F18a/b` | Trạng thái model & nhật ký lỗi (`S13`) | `View` (status) | `View` (status) | `View` (full log) | Admin full audit log |

---

## 3. Quy tắc kiểm tra Backend cụ thể cho OpenCode + DeepSeek

- `POST /api/v1/shortlists` → Chỉ `CATEGORY_MANAGER` (đã verify `test_cp34_rbac_blocks_mkt_creating_shortlist`).
- `POST /api/v1/admin/*`, `PATCH /api/v1/admin/*`, `GET /api/v1/admin/users`, `GET /api/v1/admin/audit-logs` → Chỉ `ADMINISTRATOR`.
- `PATCH /api/v1/shortlists/{id}` → Chặn thêm/xóa SKU nếu `status != 'DRAFT'` (`SH-01`).
- `GET /api/v1/inference/*` và `POST /api/v1/inference/*`:
  - Luồng B chỉ chạy khi `ModelArtifactVersion.status == 'READY'`.
  - Mọi `401`/`403` không tiết lộ stack trace nội bộ.
