# 02. Functional Specification — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Phạm vi | `10` Module (`M01–M10`), `28` Functional Requirements (`F00a–F18b`), `14` Use Cases (`UC01–UC14`), `11` DSS Engine Components |
| Thay đổi mới nhất | `CP-17` bị thay thế (`SUPERSEDED`) bởi **`CP-25`** (loại bỏ `<<extend>>` sai & bỏ `UC15` nội bộ) |

---

## 1. Danh mục 10 Module hệ thống (`M01` → `M10`)

Không bổ sung thêm module ngoài danh mục đã chốt dưới đây.

| Module ID | Tên Module | Mục tiêu | Actor chính | BP liên quan | Functions | Dependencies | Priority | Approval Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `M01` | Dashboard | Tổng quan KPI thật & trạng thái hệ thống | CAT, MKT, ADM | `BP-01` | `F01a`, `F01b` | `M10` | `P0` | `APPROVED` |
| `M02` | Product Management (Tra cứu) | Tra cứu, lọc & xem hồ sơ SKU (**không POS**) | CAT, MKT | `BP-01`, `BP-02` | `F02`, `F03` | `M10` | `P0` | `APPROVED` |
| `M03` | Segmentation Analysis | Phân tích 5 cụm Tier 1 & 14 cụm Tier 2 | CAT, MKT | `BP-01` | `F04a`, `F04b` | `M10` | `P0` | `APPROVED` |
| `M04` | Potential SKU Discovery | Xếp hạng SKU chưa bán chạy giống Best-Seller | CAT | `BP-02` | `F05` | `M02`, `M03` | `P0` | `APPROVED` |
| `M05` | Promotion Intelligence | Thư viện 55 luật & đối chiếu động 3 chiều | MKT | `BP-03` | `F07`, `F08` | `M02`, `M10` | `P0` | `APPROVED` |
| `M06` | New Product Evaluation | Đánh giá SP mới (Luồng B) | CAT | `BP-04` | `F09`, `F10` | `M10` (`READY`) | `P1` | `CONDITIONAL` (Phase 0 PASS) |
| `M07` | What-if Simulator | Mô phỏng Baseline vs Scenario (Luồng B) | MKT | `BP-05` | `F11a`, `F11b` | `M05`, `M10` (`READY`) | `P1` | `CONDITIONAL` (Phase 0 PASS) |
| `M08` | Decision Workspace | Hội tụ DSS Engine, Shortlist & Lưu quyết định | CAT, MKT | `BP-03`, `BP-06` | `F06a–d`, `F12`, `F13` | `M02`, `M05` | `P0` | `APPROVED` |
| `M09` | Reports & Decision History | Xem lịch sử quyết định & xuất báo cáo | CAT, MKT | `BP-06`, `BP-07` | `F14a/b`, `F15` | `M08` | `P0` | `APPROVED` |
| `M10` | System Administration | Auth, RBAC, Data Version, Model Registry & Log | ADM | `BP-08` | `F00a/b`, `F16`, `F17`, `F18a/b` | — | `P0` | `APPROVED` |

---

## 2. Danh mục 28 Yêu cầu chức năng (`F00a` → `F18b`) — Theo `CP-18` & `CP-19`

| Func ID | Module | BR ID | Tên chức năng | Actor | Priority | Screen | Quy tắc / AC chính | Approval Status | Implementation Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `F00a` | `M10` | `BR-01` | Đăng nhập / Đăng xuất | All | `P0` | `S14` | bcrypt/Argon2, JWT Bearer token | `APPROVED` | Verified (`pytest`) |
| `F00b` | `M10` | `BR-01` | Phân quyền RBAC backend | All | `P0` | All | Trả `401/403` nếu sai quyền (`AC-14`) | `APPROVED` | Verified (`test_cp34`) |
| `F01a` | `M01` | `BR-02` | KPI tổng quan Dashboard | CAT, MKT, ADM | `P0` | `S01` | `6.953 / 5.494 / 1.459 / 1.372 / 1.734 / 1.076 / 55` | `APPROVED` | Verified (`test_cp21`) |
| `F01b` | `M01` | `BR-02` | Biểu đồ ngành & trạng thái model | CAT, MKT, ADM | `P0` | `S01` | ECharts cluster bars; `READY / UNAVAILABLE` | `APPROVED` | Verified UI |
| `F02` | `M02` | `BR-03` | Tìm kiếm & lọc đa chiều SKU | CAT, MKT | `P0` | `S02` | Không ẩn SKU hết hàng mặc định | `APPROVED` | API implemented |
| `F03` | `M02` | `BR-03` | Xem hồ sơ chi tiết SKU | CAT, MKT | `P0` | `S03` | Gắn cờ thiếu giá gốc / combo (`NULL`, không điền `0`) | `APPROVED` | API implemented |
| `F04a` | `M03` | `BR-04` | Hồ sơ 5 cụm Tier 1 | CAT, MKT | `P0` | `S04` | Tên tiếng Việt + lời khuyên; không chặn `C3` | `APPROVED` | API implemented |
| `F04b` | `M03` | `BR-04` | Khoan sâu 14 cụm con Tier 2 | CAT, MKT | `P1` | `S04` | Phân tách chi tiết hành vi giá/KM trong từng cụm T1 | `APPROVED` | To verify UI |
| `F05` | `M04` | `BR-05` | Khám phá & xếp hạng SKU tiềm năng | CAT | `P0` | `S05` | Mặc định `IN_STOCK` + `Not BS` + `High` | `APPROVED` | Implemented |
| `F06a` | `M08` | `BR-06` | Tạo/sửa/xóa Shortlist `DRAFT` | CAT | `P0` | `S06` | Chỉ Owner (`CAT`) sửa được `DRAFT`; `CP-26` chặn OOS | `APPROVED` | Verified (`pytest`) |
| `F06b` | `M08` | `BR-06` | Chia sẻ & Tiếp nhận Shortlist | CAT, MKT | `P0` | `S06` | `DRAFT → SHARED → IN_REVIEW`; khóa sửa SKU sau `SHARED` | `APPROVED` | Implemented |
| `F06c` | `M08` | `BR-06` | Yêu cầu & phản hồi `NEEDS_INFO` | CAT, MKT | `P0` | `S06`, `S11` | Comment thread theo từng item | `APPROVED` | Implemented |
| `F06d` | `M08` | `BR-06` | Lưu trữ Shortlist `ARCHIVED` | CAT, MKT | `P1` | `S06` | Giữ nguyên snapshot phiên bản gốc (`CP-34`) | `APPROVED` | Implemented |
| `F07` | `M05` | `BR-07` | Thư viện 55 luật Apriori | MKT | `P0` | `S08` | Lọc `Scope`, `Rule_Tier`, `TEST_Validation_Status` | `APPROVED` | API implemented |
| `F08` | `M05` | `BR-07` | Đối chiếu động 3 chiều luật | MKT | `P0` | `S07`, `S11` | Dùng `COLLECT` trên `3c_apriori_rules.csv` | `APPROVED` | Implemented |
| `F09` | `M06` | `BR-10` | Form nhập & validate SP mới | CAT | `P1` | `S09` | Chặn ngành ngoài 7 ngành & giá sai (`DV-01`, `ME-01`) | `CONDITIONAL` | Verified (`pytest`) |
| `F10` | `M06` | `BR-10` | Suy luận SP mới & sinh đề xuất | CAT | `P1` | `S09`, `S11` | `Is_Best_Seller=NULL`, `Score_Source=LIVE_INFERENCE` | `CONDITIONAL` | Verified (`pytest`) |
| `F11a` | `M07` | `BR-11` | Tạo Baseline/Scenario What-if | MKT | `P1` | `S10` | Cùng `InferencePreprocessor` & model (`CP-03`) | `CONDITIONAL` | Verified (`CP-15`) |
| `F11b` | `M07` | `BR-11` | So sánh Delta điểm/cụm/luật | MKT | `P1` | `S10` | Không hiển thị tăng doanh số giả | `CONDITIONAL` | Implemented |
| `F12` | `M08` | `BR-08` | So sánh 4 nhóm phương án `CP-20` | CAT, MKT | `P0` | `S11` | Nhóm 1 hiển thị: **"Ưu tiên xem xét"** | `APPROVED` | Implemented |
| `F13` | `M08` | `BR-09` | Lưu `Decision_Record` | CAT, MKT | `P0` | `S11` | `SELECTED`/`REJECTED`/`ON_HOLD`/`NEEDS_INFO` | `APPROVED` | Implemented |
| `F14a` | `M09` | `BR-09` | Xem lịch sử quyết định cơ bản | CAT, MKT | `P0` | `S12` | Hiển thị `Run_ID` & `Model_Version` gốc | `APPROVED` | Implemented |
| `F14b` | `M09` | `BR-09` | Bộ lọc lịch sử nâng cao | CAT, MKT | `P1` | `S12` | Lọc theo ngày, actor, ngành, trạng thái | `APPROVED` | To enhance |
| `F15` | `M09` | `BR-09` | Xuất báo cáo CSV/Excel/PDF | CAT, MKT | `P0` | `S12` | Đính kèm cảnh báo khoa học `EX-01` | `APPROVED` | CSV done; Excel/PDF optional |
| `F16` | `M10` | `BR-12` | Nạp/validate/kích hoạt Version | ADM | `P0` | `S13` | Atomic transaction + rollback nếu lỗi | `APPROVED` | ETL script done; Admin upload API pending |
| `F17` | `M10` | `BR-12` | CRUD tài khoản & phân quyền | ADM | `P1` | `S13` | Admin only | `APPROVED` | Toggle active done; full CRUD pending |
| `F18a` | `M10` | `BR-12` | Xem trạng thái khả dụng model | ADM | `P0` | `S13` | `READY` / `UNAVAILABLE` / `DEPRECATED` | `APPROVED` | Implemented |
| `F18b` | `M10` | `BR-12` | Nhật ký lỗi hệ thống chi tiết | ADM | `P1` | `S13` | Audit log + stack trace | `APPROVED` | Audit log done |

---

## 3. Danh mục 14 Use Case (`UC01` → `UC14`) — Đã chuẩn hóa theo `CP-25`

> **Lưu ý:** `CP-17` (sơ đồ UML PlantUML ban đầu) đã bị **`SUPERSEDED`** bởi **`CP-25`**: loại bỏ các quan hệ `<<extend>>` sai nghiệp vụ và loại bỏ `UC15` nội bộ (tác vụ nền của hệ thống không phải Use Case hướng người dùng).

| UC ID | Tên Use Case | Primary Actor | Secondary Actor | Trigger | Preconditions | Kết quả chính | Related Func | Approval Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `UC01` | Đăng nhập / Đăng xuất | CAT, MKT, ADM | — | Mở hệ thống | Tài khoản active | Xác thực & cấp quyền JWT | `F00a`, `F00b` | `APPROVED` |
| `UC02` | Xem Dashboard & Tra cứu SKU | CAT, MKT | — | Vào trang chủ | Có Active Version | Xem KPI thật, tìm & mở chi tiết SKU | `F01a/b`, `F02`, `F03` | `APPROVED` |
| `UC03` | Phân tích phân khúc danh mục | CAT | MKT | Rà soát ngành hàng | Có Active Version | Xem 5 cụm T1 / 14 cụm T2 | `F04a`, `F04b` | `APPROVED` |
| `UC04` | Khám phá SKU tiềm năng | CAT | — | Đầu kỳ đẩy bán | Có Active Version | Lọc `IN_STOCK` + Not BS + xếp hạng | `F05` | `APPROVED` |
| `UC05` | Tạo & chia sẻ Shortlist | CAT | MKT | Có danh sách SKU chọn | Owner là CAT | Lưu `DRAFT → SHARED` | `F06a`, `F06b` | `APPROVED` |
| `UC06` | Tiếp nhận & phản hồi Shortlist | MKT | CAT | Có Shortlist `SHARED` | Assignee là MKT | Đổi `IN_REVIEW` / gửi `NEEDS_INFO` | `F06b`, `F06c` | `APPROVED` |
| `UC07` | Đánh giá sản phẩm mới | CAT | — | Chuẩn bị lên kệ mã mới | Model `READY` | Nhập → suy luận → Decision Workspace | `F09`, `F10` | `CONDITIONAL` |
| `UC08` | Phân tích & tra cứu luật khuyến mãi | MKT | — | Thiết kế khuyến mãi | Có Active Version | Tra cứu 55 luật & đối chiếu động | `F07`, `F08` | `APPROVED` |
| `UC09` | Chạy mô phỏng What-if | MKT | — | So sánh kịch bản | Model `READY` | Chạy Baseline & Scenario cùng pipeline | `F11a`, `F11b` | `CONDITIONAL` |
| `UC10` | So sánh phương án & lưu quyết định | CAT, MKT | — | Đã có kết quả DSS | Quyền Owner/Assignee | Chọn/Từ chối/Tạm giữ → `Decision_Record` | `F12`, `F13` | `APPROVED` |
| `UC11` | Xem lịch sử & xuất báo cáo | CAT, MKT | — | Cần rà soát/báo cáo | Có `Decision_Record` | Xem snapshot gốc & xuất file | `F14a/b`, `F15` | `APPROVED` |
| `UC12` | Nạp, kiểm định & kích hoạt dữ liệu | ADM | — | Có đợt dữ liệu mới | Quyền `ADMINISTRATOR` | Validate → Atomic activate / rollback | `F16` | `APPROVED` |
| `UC13` | Theo dõi trạng thái model & log | ADM | — | Kiểm tra vận hành | Quyền `ADMINISTRATOR` | Xem `READY/UNAVAILABLE` & audit log | `F18a`, `F18b` | `APPROVED` |
| `UC14` | Quản lý tài khoản & phân quyền | ADM | — | Thêm/khóa user | Quyền `ADMINISTRATOR` | CRUD user & gán role | `F17` | `APPROVED` |

---

## 4. Đặc tả luồng trọng tâm (Main / Alternate / Exception Flows)

### 4.1. `UC05` & `UC06`: Phối hợp Shortlist (`CAT ↔ MKT`)
- **Main Flow:**
  1. `CAT` chọn 1..N SKU từ `S05` (hoặc `S02`), nhập tiêu đề Shortlist, lưu `DRAFT`.
  2. Hệ thống kiểm tra **`CP-26`**: chặn mọi SKU có `stock_status != 'IN_STOCK'` và trả HTTP `400` kèm mã SKU vi phạm.
  3. `CAT` bấm **Chia sẻ** (`DRAFT → SHARED`). Kể từ lúc này **`SH-01`** khóa cứng thêm/xóa SKU gốc.
  4. `MKT` tiếp nhận (`SHARED → IN_REVIEW`).
  5. `MKT` rà soát từng item trong `S06`/`S11`. Nếu thiếu thông tin, gửi yêu cầu `NEEDS_INFO` kèm comment (`IN_REVIEW → NEEDS_INFO`).
  6. `CAT` phản hồi comment và trả về `IN_REVIEW` (`NEEDS_INFO → IN_REVIEW`).
  7. Khi 100% item đạt `DECIDED` / `REJECTED` / `ON_HOLD`, chuyển `COMPLETED` và có thể `ARCHIVED`.
- **Exception Flows:**
  - `MKT` cố gọi `POST /api/v1/shortlists` → Backend trả `403 Forbidden` (`CP-34` / `RBAC-01`).
  - Hai người dùng cập nhật đồng thời cùng 1 Shortlist (sai `version`) → Backend trả `409 Conflict` (**Optimistic Lock `CP-35`**).

### 4.2. `UC07`: Đánh giá sản phẩm mới (`S09` — Luồng B)
- **Main Flow:** `CAT` nhập `product_name`, `category_code`, `sale_price_num`, `market_price_num` (optional), `is_in_stock`, và 5 cờ KM dự kiến → Validate (`DV-01`, `ME-01`) → Pipeline tái tạo feature (`DV-02`) → `scaler_t1` + `kmeans_t1` + `kmeans_t2` + `dt_model` (`Is_Best_Seller = NULL`, `Score_Source = LIVE_INFERENCE`) → Đối chiếu `COLLECT` luật Apriori → Hiển thị 4 nhóm `CP-20`.
- **Exception Flows:**
  - Ngành ngoài 7 ngành hợp lệ → Trả `NOT_ELIGIBLE`.
  - Model lỗi/chưa sẵn sàng (`UNAVAILABLE`) → Khóa Luồng B (`503`), **không refit** (`CP-02`), Luồng A vẫn chạy bình thường.
  - Lỗi nhập giá ở `S09` → Giữ người dùng ở `S09` để sửa.

### 4.3. `UC09`: Mô phỏng What-if (`S10` — Luồng B)
- **Main Flow:** `MKT` chọn 1 SKU gốc (vd. `223600010`) → Sửa giá/trạng thái tồn kho/cờ KM cho `Scenario` → Hệ thống chạy **cùng `InferencePreprocessor` và cùng `Model_Version`** cho cả `Baseline` (`Score_Source = LIVE_INFERENCE`) và `Scenario` (`Score_Source = SCENARIO`) → Trả bảng `Delta Similarity`, `Cluster Change`, `Rule Change`.
- **Exception Flow (`CP-15`):** Nếu `sale_price_num > market_price_num` hoặc giá âm → Trả HTTP `400` nêu rõ **`S10`**; **không điều hướng lỗi về form SP mới `S09`**.

---

## 5. Kiến trúc 11 thành phần của DSS Engine (Dùng chung cho Luồng A & B)

Mọi luồng phân tích (`S07`, `S09`, `S10`, `S11`) đều đi qua cùng một `DSS Engine` (`backend/app/services/dss_engine.py`) gồm 11 thành phần logic:

1. **Input Context Resolver:** Nhận `Decision_Objective` (`5` loại), `Run_ID`, `Model_Version`, và nguồn dữ liệu (DB snapshot hoặc Live Input).
2. **Data Validation & Derived Feature Builder (`DV-01`, `DV-02`):** Kiểm tra giá hợp lệ; tính lại `Log_Sale_Price`, `Discount_Percent`, `Deep_Discount_30pct` mà không điền `0` cho `NULL`.
3. **Model Availability & Scope Guard (`ME-01`, `ME-02`):** Chặn Luồng B nếu model `UNAVAILABLE` hoặc ngành ngoài 7 ngành; không tự động `refit`.
4. **Product Eligibility Checker (`PE-01`):** Phân biệt `IN_STOCK`, `OUT_OF_STOCK`, `UNKNOWN`; chỉ gắn `BLOCKED` cho mục tiêu đẩy bán hiện tại.
5. **Segmentation Annotator (`SG-01`):** Gán nhãn tiếng Việt cho `Cluster_Tier1/2`; tuyệt đối không loại cứng SKU `C3` đang `IN_STOCK`.
6. **Similarity Tier Classifier (`SS-01`):** Áp ngưỡng `P50 = 0.1935`, `P75 = 0.3617` (`OOF_TRAIN`); gắn `High`/`Medium`/`Low`/`UNSCORED`.
7. **Apriori Rule Matcher (`PM-01`, `CP-01`):** Quét `3c_apriori_rules.csv` đúng `category_code` + `ALL`, tách 3 chiều đánh giá độc lập (`Rule_Match_Status`, `Rule_Quality`, `TEST_Validation_Status`).
8. **Business Constraint Checker (`PC-01`):** Phát hiện thiếu `Market_Price_Num` khi xét chiến lược `Deep_Discount_30pct` → đưa vào `CONDITIONAL` (`NEEDS_DATA`).
9. **COLLECT Aggregator & `CP-20` Conflict Resolver (`RC-01`):** Thu thập **tất cả** phương án hợp lệ (tránh bỏ sót `R_044` ở SKU `422217969`), xếp vào 4 nhóm theo thứ tự ưu tiên: `BLOCKED → REFERENCE_ONLY → NEEDS_DATA → PRIORITY`.
10. **Non-Weighted Tie-Breaker Ranker (`RK-01`):** Xếp hạng nội bộ trong từng nhóm không dùng trọng số tùy ý: `Category rule trước ALL_TRAIN` → `STABLE_ON_TEST` → `ít điều kiện đổi nhất` → `Lift giảm dần` → `Confidence giảm dần`.
11. **Explanation & Evidence Packager (`EX-01`, `DM-01`):** Gắn disclaimer khoa học bắt buộc (`snapshot 24–25/12/2026`, không nhân quả/không dự báo), đóng gói `Rule_Evidence` bất biến để lưu `Decision_Record`.
