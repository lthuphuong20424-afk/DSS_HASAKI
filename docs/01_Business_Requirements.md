# 01. Business Requirements — HASAKI DSS V1.0

| Thuộc tính tài liệu | Giá trị |
| --- | --- |
| Dự án | **HASAKI DSS V1.0** (Internal Retail Hybrid Decision Support System) |
| Phiên bản tài liệu | `V1.0 — Official Business & Technical Baseline` |
| Ngày chốt baseline | `2026-12-25` |
| Mục đích | Tài liệu **Source of Truth** bàn giao cho OpenCode + DeepSeek để triển khai, kiểm thử và nghiệm thu |
| Trạng thái tổng thể | **APPROVED** (Luồng A); **CONDITIONAL → VERIFIED Phase 0** (Luồng B — xem `OI-01` & `CP-37`) |
| Nguồn dữ liệu chuẩn | `RUN_20261224_233851_HN_SITE_DEFAULT` (`Schema_Version = 3.1`, `model_version = V3.1.0`) |

> **Quy tắc đọc tài liệu cho AI Coding Agent (OpenCode + DeepSeek):**
> 1. Ưu tiên quyết định được phê duyệt mới nhất (`DEC-01..DEC-06` và `CP-01..CP-38`).
> 2. Phân biệt rõ hai cột trạng thái: **Approval Status** (phê duyệt thiết kế) và **Implementation Status** (thực tế đã code/test).
> 3. **Tuyệt đối không tự ý** thêm KPI doanh thu/lợi nhuận giả, không tự tạo mô hình dự báo doanh số, không suy diễn nhân quả cho luật Apriori, và không thêm quy trình phê duyệt nhiều cấp ngoài phạm vi đã chốt.

---

## 1. Bối cảnh và Bài toán nghiệp vụ

Hasaki.vn là chuỗi bán lẻ mỹ phẩm và chăm sóc sức khỏe. Trong phạm vi nghiên cứu và triển khai **V1.0**, hệ thống tập trung vào **6.953 SKU** thuộc **7 ngành hàng cấp 1** (`C4`, `C23`, `C96`, `C12`, `C103`, `C2049`, `C156`), dựa trên snapshot dữ liệu công khai thu thập từ website Hasaki.vn ngày `24–25/12/2026`.

Bốn bài toán vận hành cần giải quyết:
1. **Phân mảnh danh mục & phân khúc:** Số lượng lớn SKU khiến việc phân nhóm thủ công bằng Excel theo giá bán, mức giảm giá, tình trạng tồn kho và cờ khuyến mãi dễ sai sót và khó nhất quán.
2. **Bỏ sót SKU tiềm năng:** Nhiều SKU chưa đạt ngưỡng bán chạy (`Is_Best_Seller_Q80 = False`) nhưng có đặc điểm tương đồng cao với nhóm bán chạy hiện tại (`Similarity_Tier = High`) và đang còn hàng (`IN_STOCK`).
3. **Chọn khuyến mãi theo cảm tính:** Chưa có cơ chế đối chiếu động 55 luật kết hợp Apriori kèm mức độ tin cậy thống kê (`MAIN_RULE` vs `EXPLORATORY`, `STABLE_ON_TEST` vs `DIRECTION_FLIP_ON_TEST`) và kiểm tra điều kiện dữ liệu đầu vào.
4. **Mất vết quyết định khi dữ liệu thay đổi:** Thiếu không gian chung giữa Category Manager và Marketing Manager để lưu bất biến quyết định kèm `Run_ID`, `Model_Version`, `Score_Source` và chứng cứ luật.

---

## 2. Mục tiêu và Ranh giới khoa học

### 2.1. Phạm vi trong V1.0 (IN-SCOPE)
- **Kiến trúc Hybrid DSS (DEC-03):**
  - **Luồng A (Precomputed):** Phục vụ toàn bộ `6.953` SKU từ kết quả pipeline đã huấn luyện và kiểm định offline (`V3.1.0`).
  - **Luồng B (Live Inference):** Đánh giá sản phẩm mới (`S09`) và mô phỏng kịch bản What-if (`S10`) trên cùng 4 artifact `.joblib` đã đóng băng.
- **3 Actor nội bộ duy nhất (DEC-04):** `CATEGORY_MANAGER`, `MARKETING_MANAGER`, `ADMINISTRATOR`. Không tách Ban Giám đốc thành actor riêng; không xây dựng luồng phê duyệt nhiều cấp.
- **10 Module (`M01–M10`), 14 màn hình (`S01–S14`), 28 yêu cầu chức năng (`F00a–F18b`), 14 Use Case (`UC01–UC14`).**

### 2.2. Ngoài phạm vi & Ranh giới khoa học bắt buộc (OUT-OF-SCOPE & EX-01)
- **Không** phải hệ thống POS, ERP, quản lý tồn kho thời gian thực hay quản lý đơn hàng.
- **Không** dự báo doanh thu, lợi nhuận, biên lợi nhuận gộp, ROI hay số lượng bán tương lai.
- **Không** kết luận quan hệ **nhân quả (causality)** từ luật Apriori; luật chỉ phản ánh **mối liên hệ thống kê đồng xuất hiện (co-occurrence)** tại thời điểm snapshot `24–25/12/2026`.
- **Không** tự động huấn luyện lại (`refit`) mô hình `.joblib` khi nạp file lỗi (`CP-02` / `ME-02`).
- **Không** có giá gốc, `Discount_Percent`, hoặc dữ liệu thiếu thì giữ nguyên `NULL` — **tuyệt đối không điền `0`**.

---

## 3. Thuật ngữ cốt lõi

| Thuật ngữ | Định nghĩa chuẩn trong HASAKI DSS V1.0 |
| --- | --- |
| `SKU` / `Product_ID` | Mã định danh duy nhất của từng sản phẩm trong snapshot. Lưu ý: trong `2c_model_ready_features.csv`, `Product_ID` và `SKU` là **2 cột riêng biệt** — không mặc định đánh đồng nếu join file thô. |
| `Best-Seller (Q80)` | Sản phẩm có `Monthly_Sold_Num >= Q80` của chính ngành hàng đó (`q80_table` trong `model_metadata.json`). Toàn bộ V3.1.0 có `1.372` SKU. |
| `Similarity_Score_OOF` | Xác suất tương đồng đặc trưng với nhóm bán chạy sinh từ Decision Tree (`0–1` trong DB/API; hiển thị quy đổi `0–100` trên UI theo `CP-22`). |
| `Priority Potential SKU` | Giao của `Is_Best_Seller_Q80 = False` AND `Similarity_Tier = High` (`>= 0.3617`) AND `Availability_Status = IN_STOCK` → **`1.076` SKU** (tách bạch khỏi `1.734` tổng SKU `High`). |
| `Cluster_Tier1 / Tier2` | Phân khúc 2 tầng bằng K-Means (`k=5` ở Tier 1, `14` cụm con ở Tier 2). Chỉ mang tính mô tả, **không chặn cứng theo `C3`** (`CP-04` / `SG-01`). |
| `Rule_Match_Status` | Trạng thái khớp Antecedent độc lập với chất lượng thống kê: `MATCHED`, `CANDIDATE`, `CONDITIONAL`, `NOT_APPLICABLE` (`CP-01`). |
| `Score_Source` | Nguồn sinh điểm tương đồng: `OOF_TRAIN`, `TEST`, `LIVE_INFERENCE`, `SCENARIO` (`CP-03`). |
| `CP-20 Group Order` | Thứ tự ưu tiên phân nhóm phương án khi xung đột: `BLOCKED` → `REFERENCE_ONLY` → `NEEDS_DATA` → `PRIORITY` (Nhóm 1 hiển thị trên UI là **"Ưu tiên xem xét"** theo `CP-23`). |

---

## 4. Mục tiêu nghiệp vụ (Business Objectives — `BO-01` → `BO-05`)

| BO ID | Tên mục tiêu | Mô tả chi tiết | Actor hưởng lợi | Chỉ tiêu nghiệm thu | Approval Status | Implementation Status |
| --- | --- | --- | --- | --- | --- | --- |
| `BO-01` | Nắm bắt cấu trúc danh mục | Phân tách rõ `6.953` SKU thuộc 7 ngành theo 5 phân khúc giá/khuyến mãi thực tế | Category Manager, Marketing Manager | 100% SKU hợp lệ được gán Cluster Tier 1/2 (không chặn cứng `C3`) | `APPROVED` | `IMPLEMENTED` |
| `BO-02` | Nhận diện SKU tiềm năng | Phát hiện SKU chưa bán chạy nhưng có đặc điểm tương đồng cao với nhóm bán chạy hiện tại | Category Manager | Tách bạch `1.076` SKU tiềm năng ưu tiên khỏi tổng `1.734` SKU `High` | `APPROVED` | `IMPLEMENTED & VERIFIED` (`test_cp21_dashboard_real_kpis`) |
| `BO-03` | Tối ưu gợi ý chiến lược khuyến mãi | Đề xuất tổ hợp khuyến mãi có căn cứ thống kê Apriori kèm điều kiện áp dụng minh bạch | Marketing Manager | Áp dụng cơ chế `COLLECT`, tách 3 chiều đánh giá luật & 4 nhóm `CP-20` | `APPROVED` | `IMPLEMENTED` |
| `BO-04` | Đánh giá SP mới & kịch bản What-if | Cho phép mô phỏng SP mới và thay đổi thuộc tính trước khi triển khai | Category Manager, Marketing Manager | Hoạt động sau khi pass kiểm thử Live Inference Phase 0 (`OI-01`) | `CONDITIONAL` (V1.0 Baseline) | `VERIFIED` (Phase 0 PASS, `S09/S10` running, `pytest` PASS) |
| `BO-05` | Quản trị phiên bản & lưu vết quyết định | Lưu bất biến quyết định kèm `Run_ID`, `Model_Version`, `Score_Source` và Rule Evidence | Tất cả Actor | Đổi Active Version không làm mất căn cứ của quyết định cũ | `APPROVED` | `IMPLEMENTED` (còn `CP-29..CP-36` hardening Alembic) |

---

## 5. Yêu cầu nghiệp vụ chính thức (`BR-01` → `BR-12`)

| BR ID | Tên yêu cầu | Bài toán nghiệp vụ | Actor | Mục tiêu | Input | Output | Giá trị nghiệp vụ | Priority | Acceptance Criteria | Approval Status | Implementation Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BR-01` | Xác thực & Phân quyền RBAC | Tránh truy cập trái quyền giữa nghiệp vụ và quản trị | All | Bảo vệ dữ liệu & quyết định | Username/Email, mật khẩu | JWT Token + Role | An toàn hệ thống | `P0` | `401/403` tại backend (`AC-14`) | `APPROVED` | `VERIFIED` (`pytest`) |
| `BR-02` | Tổng quan điều hành (KPI thật) | Không dùng KPI doanh thu/lợi nhuận giả | CAT, MKT, ADM | Nhìn nhanh sức khỏe danh mục | Active Version | KPI: `6.953`, `5.494`, `1.459`, `1.372`, `1.734`, `1.076`, `36/55` | Quyết định nhanh đầu kỳ | `P0` | Tách riêng `1.076` vs `1.734` (`AC-05`) | `APPROVED` | `VERIFIED` (`pytest`) |
| `BR-03` | Tra cứu & Hồ sơ chi tiết SKU | Xem nhanh thông tin sạch & cờ thiếu dữ liệu | CAT, MKT | Minh bạch đầu vào | Bộ lọc tên/SKU/hãng/giá/kho | Hồ sơ SKU + phân khúc + điểm | Giảm sai sót chọn mã | `P0` | `6.953` unique SKU, không nhân bản | `APPROVED` | `IMPLEMENTED` (cần verify UI `CatalogAndClustersPanel.tsx`) |
| `BR-04` | Phân tích phân khúc 2 tầng | Khó phân nhóm thủ công bằng Excel | CAT, MKT | Hiểu 5 cụm T1 / 14 cụm T2 | Active Version | Thống kê cụm & mô tả | Định hướng ưu tiên ngành | `P0` | Không chặn cứng theo cụm `C3` (`AC-07`) | `APPROVED` | `IMPLEMENTED` |
| `BR-05` | Khám phá SKU tiềm năng | Bỏ sót mã chưa bán chạy nhưng giống Best-Seller | CAT | Lập danh sách ưu tiên | Ngành, `IN_STOCK`, Not BS | Danh sách xếp hạng theo điểm | Đúng trọng tâm đẩy bán | `P0` | Hiển thị `0–100`, lưu gốc `0–1` (`AC-05`) | `APPROVED` | `IMPLEMENTED` |
| `BR-06` | Quản lý & Phối hợp Shortlist | Phối hợp rời rạc giữa Category & Marketing | CAT, MKT | Bàn giao & phản hồi gọn | SKU chọn, ghi chú | Shortlist 6 trạng thái + comment | Rút ngắn thời gian phối hợp | `P0` | Khóa sửa SKU gốc sau `SHARED` (`AC-06`) | `APPROVED` | `VERIFIED` (`CP-26`, `CP-34`, `CP-35`) |
| `BR-07` | Phân tích & Đối chiếu luật Apriori | Chọn khuyến mãi theo cảm tính | MKT | Đối chiếu động 3 chiều | SKU, `3c_apriori_rules` | `MATCHED`/`CANDIDATE`/`CONDITIONAL`/`N/A` | Tránh KM sai điều kiện | `P0` | `COLLECT` đủ `R_043` & `R_044` ở `422217969` (`AC-01..04`) | `APPROVED` | `IMPLEMENTED` |
| `BR-08` | Không gian quyết định & Xếp hạng | Dữ liệu 3 mô hình nằm rải rác | CAT, MKT | Hội tụ 4 nhóm `CP-20` | Decision Result | 4 nhóm phương án + cảnh báo | Quyết định nhất quán | `P0` | Nhóm 1 tên **"Ưu tiên xem xét"** (`AC-01`, `AC-12`) | `APPROVED` | `IMPLEMENTED` |
| `BR-09` | Lưu vết quyết định & Báo cáo | Mất căn cứ khi dữ liệu cập nhật | CAT, MKT | Truy xuất & báo cáo | Lựa chọn + ghi chú | Decision Record + file xuất CSV | Kiểm toán nội bộ | `P0` | Giữ nguyên `Run_ID`/`Model_Ver` cũ (`AC-10`) | `APPROVED` | `IMPLEMENTED` (cần mở rộng Excel/PDF nếu cần) |
| `BR-10` | Đánh giá SP mới (Luồng B) | SP mới chưa có nhãn bán chạy | CAT | Ước lượng vị thế ban đầu | Ngành, giá, kho dự kiến, cờ KM | Cụm + `LIVE_INFERENCE` + luật | Giảm rủi ro ra mắt | `P1` | `Is_Best_Seller = NULL` (`AC-11`) | `CONDITIONAL` (V1.0) | `VERIFIED` (`pytest` S09 PASS) |
| `BR-11` | Mô phỏng What-if (Luồng B) | Không biết thuộc tính nào đổi kết quả mô hình | MKT | So sánh kịch bản nhất quán | SKU gốc + thuộc tính sửa | Delta Score, Cluster & Rule Change | Thử nghiệm trước khi chi tiền | `P1` | Baseline & Scenario cùng pipeline (`AC-08`) | `CONDITIONAL` (V1.0) | `VERIFIED` (`pytest` CP-15 PASS) |
| `BR-12` | Quản trị dữ liệu & phiên bản model | Rủi ro nạp sai schema / lệch version | ADM | Bảo đảm toàn vẹn dữ liệu | Gói file V3.1.x | Active Version an toàn | Ổn định vận hành | `P0` | Rollback khi lỗi; không upload `.joblib` (`AC-09`) | `APPROVED` | `PARTIAL` (đã có ETL/Admin API; còn nâng cấp Alembic/staging) |

---

## 6. Quyết định kiến trúc & nghiệp vụ đã phê duyệt (`DEC-01` → `DEC-06`)

| Decision ID | Ngày | Nội dung quyết định | Căn cứ | Status |
| --- | --- | --- | --- | --- |
| `DEC-01` | `2026-12-24` | Khóa tỷ lệ chia dữ liệu **80/20 Group Split theo `Family_ID`** (`5.556 TRAIN / 1.397 TEST`) | `0` leaked families; cập nhật Schema `TR-20` | `APPROVED` |
| `DEC-02` | `2026-12-24` | Khóa **5 chiến lược khuyến mãi** (thay `Has_NowFree_2H` bằng `Is_Clearance_Sale`) | `Has_NowFree_2H` trùng 100% `IN_STOCK` | `APPROVED` |
| `DEC-03` | `2026-12-25` | Chốt kiến trúc **Hybrid DSS** (Luồng A + Luồng B dùng chung 1 DSS Engine) | Tối ưu nghiệp vụ & khả năng demo | `APPROVED` |
| `DEC-04` | `2026-12-25` | Chốt **3 Actor** (`CATEGORY_MANAGER`, `MARKETING_MANAGER`, `ADMINISTRATOR`) — không tách Ban Giám đốc | Tránh thừa actor không có nghiệp vụ riêng | `APPROVED` |
| `DEC-05` | `2026-12-25` | Chốt bộ màu Hasaki (`#306E51`, `#FF6600`, `#F8FAF9`) & ngôn ngữ bán lẻ đời thường | Phục vụ nhân viên không chuyên kỹ thuật | `APPROVED` |
| `DEC-06` | `2026-12-25` | Chốt Tech Stack **Phương án A** (`React + TS + FastAPI + PostgreSQL + Docker`, Modular Monolith) | Chuẩn doanh nghiệp, RBAC chặt, dễ test | `APPROVED` |

---

## 7. Vấn đề mở (Open Issues Register — `OI-01` → `OI-06`)

| Issue ID | Vấn đề | Ảnh hưởng | Hướng xử lý | Severity | V1.0 Status | Latest Status |
| --- | --- | --- | --- | --- | --- | --- |
| `OI-01` | Chưa xác định chính xác phiên bản `scikit-learn` khi train trên Colab | Máy Windows từng lỗi `TypeError __cinit__` khi load `.joblib` | Đã tạo `.venv` Python `3.11.7` với `scikit-learn==1.6.1`, `pandas==2.2.3`, `numpy==2.0.2`, `joblib==1.4.2`; chạy `verify_inference.py` khớp **1.397/1.397** dòng `TEST` (`max_abs_diff = 0.00005000`) | High | `PENDING` | **`CLOSED / VERIFIED`** |
| `OI-02` | Schema V3.1 Excel cũ còn ghi `TR-20 = 70/30` và `69` trường | Dễ gây hiểu nhầm cho dev đọc file cũ | Đồng bộ Data Dictionary & tài liệu này (`80/20`, `64` cột) | Medium | `PENDING` | `IN_PROGRESS` |
| `OI-03` | `3c_apriori_rules.csv` thiếu `Run_ID`; `3b` thiếu `Run_ID` & `Model_Version` | Cần metadata ở lớp tích hợp | Gắn `run_id` & `model_version` trong `etl_loader.py` (không sửa file gốc) | Medium | `PENDING` | `IMPLEMENTED` |
| `OI-04` | Cảnh báo mẫu nhỏ `TEST` ở ngành `C156` (`n=13`) và `C103` (`n=29`) | Độ tin cậy thống kê thấp hơn ngành lớn | Gắn badge cảnh báo trên UI & báo cáo | Low | `APPROVED` | `TO_ENFORCE_ON_ALL_UI` |
| `OI-05` | `CP-29..CP-36` chưa được khóa thành migration Alembic & SQL constraints đầy đủ | Cần siết toàn vẹn DB trước khi nghiệm thu | Thực thi migration Alembic ở bước tiếp theo | Medium | `PENDING` | `PENDING` |
| `OI-06` | Wireframe trực quan độ nét cao & đồng bộ toàn bộ 14 màn hình React (`S01–S14`) | Đã có app chạy Vite nhưng `CatalogAndClustersPanel.tsx` vừa sửa lỗi import | Hoàn thiện kiểm thử UI thực tế trên trình duyệt & Playwright | Low | `PENDING` | `IN_PROGRESS` |

---

## 8. Lộ trình triển khai 10 Phase (`Phase 0–9`)

| Phase | Tên giai đoạn | Phạm vi công việc chính | Ưu tiên | Latest Status |
| --- | --- | --- | --- | --- |
| `Phase 0` | Environment & Live Inference Verification | `.venv` Python `3.11.7`, pin `sklearn==1.6.1`, `verify_inference.py` | Bắt buộc trước Luồng B | **`COMPLETED / VERIFIED`** |
| `Phase 1` | Project Foundation | Repo `D:\hasaki_dss`, React+TS+FastAPI+Docker Compose | `P0` | **`COMPLETED`** |
| `Phase 2` | Database & Authentication | PostgreSQL `16-alpine`, SQLAlchemy models, Auth JWT/bcrypt, RBAC | `P0` | **`COMPLETED`** (cần Alembic migration `CP-29..CP-36`) |
| `Phase 3` | Data Integration & Version Management | `etl_loader.py`, 6/6 KPI checks, Admin S13 API | `P0` | **`COMPLETED`** (cần staging upload/rollback hoàn chỉnh) |
| `Phase 4` | Dashboard, Product Explorer & Segmentation | `S01`, `S02`, `S03`, `S04` + KPI chuẩn `CP-21` | `P0` | **`IN_PROGRESS`** (đã có `S01`, đang xác nhận `CatalogAndClustersPanel.tsx`) |
| `Phase 5` | Potential SKU Discovery & Shortlist | `S05`, `S06` (6 trạng thái + comments + `CP-26` + `CP-35`) | `P0` | **`COMPLETED`** |
| `Phase 6` | Promotion Intelligence & DSS Engine | `S07`, `S08` + DSS Engine (`COLLECT`, `CP-20`) | `P0` | **`IMPLEMENTED`** (cần rà soát đủ 11 thành phần & UI `S07/S08`) |
| `Phase 7` | Decision Workspace, History & Reporting | `S11`, `S12` + xuất CSV (Excel/PDF tùy chọn) | `P0` | **`IN_PROGRESS`** |
| `Phase 8` | New Product Evaluation & What-if | `S09`, `S10` (mở sau Phase 0 PASS) | `P1` | **`COMPLETED / VERIFIED (API + UI)`** |
| `Phase 9` | Integration Testing, UI Refinement & Deployment | `pytest` (`5/5 PASS`), Playwright E2E, hoàn thiện UI & Docker Compose | `P0/P1` | **`IN_PROGRESS`** |
