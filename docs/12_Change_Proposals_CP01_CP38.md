# 12. Change Proposals Ledger (`CP-01` → `CP-38`) — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Tổng số Change Proposals | **`38`** (`CP-01` → `CP-38`) |
| Quy tắc đọc | Phân tách rõ **Approval Status** (tại V1.0 Baseline) và **Latest Implementation Status** (sau khi triển khai & kiểm thử trên `D:\hasaki_dss`) |

---

## 1. Bảng theo dõi toàn bộ `CP-01` → `CP-38`

| CP ID | Nội dung | Quyết định mới nhất | Approval Status | Baseline Impl. Status | Latest Impl. Status | Target Phase |
| --- | --- | --- | --- | --- | --- | --- |
| `CP-01` | Chuẩn hóa trạng thái luật Apriori | Tách 3 chiều đánh giá luật độc lập | `APPROVED` | Design Locked | Implemented (`dss_engine.py`) | Phase 6 |
| `CP-02` | Không tự động refit model khi load lỗi | Khóa Luồng B (`503`), giữ Luồng A | `APPROVED` | Design Locked | Implemented (`ml_inference.py`) | Phase 0 |
| `CP-03` | Chuẩn hóa `Score_Source` What-if | Baseline & Scenario cùng pipeline | `APPROVED` | Design Locked | Implemented (`inference.py`) | Phase 8 |
| `CP-04` | Không chặn cứng theo Cluster `C3` | Phân tách Hard/Soft/Segment/Warning | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-05` | Tách `NV6` thành `NV6/NV7/NV8` | Chốt 8 nghiệp vụ cốt lõi (`BP-01..BP-08`) | `APPROVED` | Design Locked | Documented | Phase 7 |
| `CP-06` | Quản lý khóa `(Run_ID, Model_Version)` | Không JOIN chỉ bằng SKU | `APPROVED` | Design Locked | Implemented (`models.py`) | Phase 2 |
| `CP-07` | Làm rõ `FEASIBLE` & `REFERENCE_ONLY` | Gắn cờ `NEEDS_MANAGER_CONFIRMATION` | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-08` | Tách Decision Table theo 5 Objective | Chỉ gọi đúng mô hình cần thiết | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-09` | Bổ sung ngoại lệ & cơ chế `COLLECT` | Tránh bỏ sót `R_044` ở SKU `422217969` | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-10` | Chuẩn hóa Product Eligibility | Phân biệt `IN_STOCK`/`OUT_OF_STOCK`/`UNKNOWN` | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-11` | Phân 4 nhóm trước khi xếp hạng | Không đặt trọng số tùy ý | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-12` | Cấu trúc phân cấp Recommendation Output | 4 thực thể logic rõ grain | `APPROVED` | Design Locked | Partial (siết Alembic `CP-29`) | Phase 2 |
| `CP-13` | Chuẩn hóa grain & cardinality JOIN | Chấp nhận 1:5 ở strategy grain (`34.765`) | `APPROVED` | Design Locked | Documented | Phase 3 |
| `CP-14` | Hoàn thiện Swimlane ngoại lệ | Đủ luồng lỗi, SP mới & What-if độc lập | `APPROVED` | Design Locked | Documented | Vòng 5 |
| `CP-15` | Tách ngoại lệ What-if & Category độc lập | Không đẩy lỗi What-if về form SP mới | `APPROVED` | Design Locked | **`VERIFIED`** (`pytest` PASS) | Vòng 5 |
| `CP-16` | Bổ sung `Shortlist` & `Shortlist_Item` | Vòng đời 6 trạng thái | `APPROVED` | Design Locked | Implemented (`collaboration.py`) | Phase 5 |
| `CP-17` | Chuẩn hóa UML Use Case PlantUML | **Sửa tại `CP-25`** | **`SUPERSEDED`** | Replaced by `CP-25` | Replaced by `CP-25` | — |
| `CP-18` | Phân rã FR 15 nhóm trên 10 module | Chốt `28` mã FR (`F00a–F18b`) | `APPROVED` | Design Locked | Documented | Phase 2–8 |
| `CP-19` | Đưa Auth/Shortlist/History cơ bản vào P0 | Điều chỉnh MVP | `APPROVED` | Design Locked | Implemented | Phase 2–7 |
| `CP-20` | Thứ tự phân nhóm `BLOCKED→REF→NEEDS_DATA→PRIO` | Tránh xung đột trạng thái | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-21` | Kiểm chứng KPI Dashboard | Tách `1.734` High vs `1.076` Tiềm năng ưu tiên | `APPROVED` | Verified Data | **`VERIFIED`** (`pytest` PASS) | Phase 4 |
| `CP-22` | Chuẩn hóa lưu `0–1`, hiển thị `0–100` | Tooltip ngưỡng `P50/P75` | `APPROVED` | Design Locked | Implemented | Phase 4 |
| `CP-23` | Đổi tên Nhóm 1 `"Ưu tiên xem xét"` | `R_043` vẫn cần xác nhận ngân sách | `APPROVED` | Design Locked | Implemented | Phase 6 |
| `CP-24` | Trả kết quả đúng Actor/Workspace | Hoàn thiện Swimlane | `APPROVED` | Design Locked | Implemented | Phase 7 |
| `CP-25` | Bỏ `<<extend>>` sai & `UC15` nội bộ | `14` Use Case thuần nghiệp vụ | `APPROVED` | Design Locked | Documented | V1.0 Baseline |
| `CP-26` | Sửa kịch bản Demo Shortlist `IN_STOCK` | Tách Paula's Choice hết hàng ra tra cứu riêng | `APPROVED` | Design Locked | **`VERIFIED`** (`pytest` PASS) | Phase 9 |
| `CP-27` | Hoàn thiện `Shortlist_Item` & Comments | Khóa sửa SKU sau `SHARED` | `APPROVED` | Design Locked | Implemented | Phase 5 |
| `CP-28` | Wireframe chi tiết `S01–S14` & UI Matrix | Hoàn thiện khi code UI từng Phase | `PENDING` | In Progress | In Progress (React UI) | Phase 4–8 |
| `CP-29` | Referential Integrity & Composite FK | Hoàn thiện ở DDL Alembic | `PENDING` | To Implement | To Implement | Phase 2 |
| `CP-30` | Tách `Q80`/`P50`/`P75` theo phiên bản | Không để `Q80` ở bảng `categories` | `PENDING` | To Implement | To Implement | Phase 2 |
| `CP-31` | Active Version Integrity | Bỏ dư thừa `status` vs `is_active` | `PENDING` | To Implement | To Implement | Phase 2 |
| `CP-32` | New Product Input Persistence | Bảng lưu input & feature SP mới | `PENDING` | To Implement | To Implement | Phase 8 |
| `CP-33` | Decision Record Integrity | Ràng buộc `selected_alt` thuộc đúng `result_id` | `PENDING` | To Implement | To Implement | Phase 2 |
| `CP-34` | Historical Version Handling / RBAC Shortlist | Shortlist cũ giữ version gốc; chặn `MKT` tạo Shortlist | `PENDING` (V1.0) | To Implement | RBAC **`VERIFIED`** (`pytest`); Version pin check pending | Phase 3 |
| `CP-35` | Optimistic Locking & Complete API Spec | Cột `version` trả `409`; đồng bộ Swagger/OpenAPI | `PENDING` (V1.0) | To Implement | Optimistic lock implemented; Swagger live | Phase 2–8 |
| `CP-36` | Enum & State Transition SQL Constraints | Khóa enum `Warning_Status` & `Data_Version` | `PENDING` | To Implement | To Implement (Alembic) | Phase 2 |
| `CP-37` | Live Inference Verification | Chạy `verify_inference.py` trên Windows | `CONDITIONAL` (V1.0) | Waiting User Run | **`VERIFIED / PASS`** (`1.397/1.397`, `max_abs_diff = 0.00005000`) | Phase 0 |
| `CP-38` | Complete Technical Deliverables | Hoàn thiện theo từng Phase phát triển | `PENDING` | To Implement | In Progress (bộ 14 file docs này + E2E) | Phase 1–9 |

---

## 2. Lịch sử phiên bản tài liệu (Document Change Log)

| Version | Ngày | Nội dung thay đổi | Người thực hiện |
| --- | --- | --- | --- |
| `V0.1` | `2026-12-25` | Vòng 1: Rà soát 12 file Schema V3.1 + outputs & đề xuất luồng End-to-End | AI + User |
| `V0.2` | `2026-12-25` | Vòng 2: Phân tích bài toán, 3 Actor, Hybrid A/B & giải mã logic `pick_best_rule_for_sku` | AI + User |
| `V0.3` | `2026-12-25` | Vòng 3: Xử lý `CP-01..CP-06`, 11 thành phần DSS Engine & 3 SKU thật | AI + User |
| `V0.4` | `2026-12-25` | Vòng 4: Xử lý `CP-07..CP-14`, 10 Module, Data-to-Function & MVP | AI + User |
| `V0.5` | `2026-12-25` | Vòng 5: Xử lý `CP-15..CP-20`, Design System, `S01–S14` & User Flows | AI + User |
| `V0.6` | `2026-12-25` | Vòng 6: Xử lý `CP-21..CP-28`, chốt Phương án A, DBML & API Spec | AI + User |
| `V1.0` | `2026-12-25` | Đóng băng Business Baseline V1.0 (Word + Excel) & xuất bộ **14 file Markdown** bàn giao OpenCode + DeepSeek | AI + User |
