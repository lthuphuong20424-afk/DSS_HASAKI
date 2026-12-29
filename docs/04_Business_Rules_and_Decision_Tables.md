# 04. Business Rules & Decision Tables — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Số quy tắc nghiệp vụ | **`17` Business Rules** (`DV-01` → `RBAC-01`) |
| Cơ chế chuẩn hóa | Tách 3 chiều luật (`CP-01`), không chặn cứng `C3` (`CP-04`), `COLLECT` (`CP-09`), thứ tự nhóm `CP-20`, tên Nhóm 1 `CP-23` |

---

## 1. Danh mục 17 Business Rules chính thức

| Rule ID | Rule Type | Rule Name | Điều kiện | Hành động / Output | Priority | Nguồn gốc | Approval Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `DV-01` | Data Validation | Kiểm tra giá hợp lệ | `Sale_Price > 0`; nếu có `Market_Price` thì `Market_Price >= Sale_Price` | Chặn input sai (`HTTP 400`) | `P1` | `preprocess_v31.py` | `APPROVED` |
| `DV-02` | Data Validation | Tính lại biến phụ thuộc | Đổi `Sale_Price` / `Market_Price` | Tính lại `Log_Sale_Price`, `Discount_Percent`, `Deep_Discount_30pct` (giữ `NULL` nếu thiếu giá gốc) | `P1` | `preprocess_v31.py` | `APPROVED` |
| `VC-01` | Version Management | Khóa đồng bộ phiên bản | `Run_ID` & `Model_Version` khớp toàn bộ bảng nạp | Kích hoạt `ACTIVE` mới hoặc Rollback | `P1` | `manifest` + `metadata` | `APPROVED` |
| `ME-01` | Model Eligibility | Phạm vi 7 ngành Luồng B | `Category_L1 ∈ {C4,C23,C96,C12,C103,C2049,C156}` | Ngoài phạm vi → `NOT_ELIGIBLE` | `P1` | `model_metadata.json` | `APPROVED` |
| `ME-02` | Model Eligibility | Không tự động refit | Lỗi load `.joblib` | Khóa Luồng B (`503`), giữ Luồng A | `P1` | `model_registry` (`CP-02`) | `APPROVED` |
| `PE-01` | Product Eligibility | Tồn kho theo mục tiêu | `OUT_OF_STOCK` chặn đẩy bán hiện tại; không chặn xem phân khúc/điểm/luật | Gắn `BLOCKED` cho đẩy bán; chặn thêm vào Shortlist (`CP-26`) | `P1` | `product_snapshots` | `APPROVED` |
| `SG-01` | Segmentation | Không chặn cứng theo Cluster | `Cluster_Tier1/2` chỉ để mô tả | Không loại bỏ cứng `20` SKU `C3` đang `IN_STOCK` (`CP-04`) | `P2` | `3_final_data_1` | `APPROVED` |
| `SS-01` | Similarity Score | Phân mức tương đồng OOF | `P50 = 0.1935`, `P75 = 0.3617` (`OOF_TRAIN`) | `High` (`>=0.3617`), `Medium` (`>=0.1935`), `Low` (`<0.1935`), `UNSCORED`; UI quy đổi `0–100` (`CP-22`) | `P2` | `model_metadata.json` | `APPROVED` |
| `PM-01` | Promotion Matching | Tách 3 chiều đánh giá luật | Đối chiếu `Antecedent` với thuộc tính thật | `MATCHED` / `CANDIDATE` / `CONDITIONAL` / `NOT_APPLICABLE` (`CP-01`) | `P2` | `3c_apriori_rules.csv` | `APPROVED` |
| `PC-01` | Business Constraint | Thiếu giá gốc giảm sâu | Chiến lược `Deep_Discount_30pct` khi `Market_Price = NULL` | Đưa vào `CONDITIONAL` (`NEEDS_DATA`) | `P2` | `product_snapshots` | `APPROVED` |
| `RC-01` | Recommendation | Cơ chế `COLLECT` & `CP-20` | 1 SKU có nhiều luật hợp lệ | Thu thập **tất cả**, xếp 4 nhóm: `BLOCKED → REFERENCE_ONLY → NEEDS_DATA → PRIORITY` | `P2` | DSS Engine | `APPROVED` |
| `RK-01` | Ranking | Xếp hạng không trọng số | Trong cùng 1 nhóm | `Category rule` trước `ALL_TRAIN` → `STABLE_ON_TEST` → ít điều kiện đổi → `Lift` → `Confidence` | `P3` | DSS Engine | `APPROVED` |
| `EX-01` | Explanation | Cảnh báo khoa học bắt buộc | Mọi màn hình & báo cáo xuất | Snapshot `24–25/12/2026`; không phải dự báo doanh số hay kết luận nhân quả | `P3` | System Policy | `APPROVED` |
| `SH-01` | Shortlist | Khóa sửa SKU gốc sau `SHARED` | `Status >= SHARED` | Không thêm/xóa SKU; chỉ phản hồi comment | `P2` | `shortlists` (`CP-27`) | `APPROVED` |
| `DM-01` | Decision Management | Lưu bất biến quyết định | Manager chốt/từ chối/tạm giữ | Ghi `Run_ID`, `Model_Version`, `Score_Source`, `Rule_Evidence` | `P1` | `decision_records` | `APPROVED` |
| `WI-01` | What-if | Đồng nhất Pipeline What-if | Baseline vs Scenario | Cùng model, pipeline & `Model_Version` (`CP-03`) | `P1` | Inference Pipeline | `APPROVED` |
| `RBAC-01` | Authorization | Phân quyền backend | Mọi API trừ `/login` & `/health` | Role + Object-level check (`401`/`403`) | `P1` | `users` | `APPROVED` |

---

## 2. Ba chiều đánh giá luật Apriori độc lập (`CP-01` & `CP-07`)

Không được gộp 3 thuộc tính sau thành 1 nhãn duy nhất:

1. **Chiều 1 — Trạng thái khớp đầu vào (`Rule_Match_Status`):**
   - `MATCHED`: SKU **đang đáp ứng đủ 100%** điều kiện trong `Antecedent`.
   - `CANDIDATE`: SKU chưa đáp ứng đủ nhưng dữ liệu hiện tại đủ để cân nhắc bật chiến lược còn thiếu (vd. `223600010` đủ dữ liệu giá & chưa bật `Has_Gift` → `R_044` là `CANDIDATE`).
   - `CONDITIONAL`: Chiến lược liên quan cần thêm dữ liệu đang bị `NULL` (vd. `422217969` thiếu `Market_Price_Num` nên chưa xác minh được `Deep_Discount_30pct` → `R_044` là `CONDITIONAL`).
   - `NOT_APPLICABLE`: Không thuộc phạm vi `Scope` của ngành hàng hoặc mâu thuẫn cứng.
2. **Chiều 2 — Chất lượng thống kê (`Rule_Quality` / `Rule_Tier`):**
   - `MAIN_RULE` (luật chính, đủ mẫu theo tiêu chuẩn pipeline).
   - `EXPLORATORY` (luật khám phá, mẫu nhỏ hơn — chỉ tham khảo).
3. **Chiều 3 — Độ ổn định kiểm thử (`TEST_Validation_Status`):**
   - `STABLE_ON_TEST` (hướng Lift ổn định trên tập `TEST`).
   - `DIRECTION_FLIP_ON_TEST` (đảo chiều Lift trên tập `TEST` — cảnh báo rủi ro!).

> **Ghi chú `CP-07`:** `Business_Feasibility = FEASIBLE` nghĩa là **không có rào cản dữ liệu đã biết**, **không** đồng nghĩa đã được duyệt ngân sách. Do đó mọi phương án Nhóm 1 vẫn gắn cờ cảnh báo `NEEDS_MANAGER_CONFIRMATION` (xem `CP-23`).

---

## 3. Thứ tự phân nhóm phương án khi xung đột (`CP-20` & `CP-23`)

Áp dụng nghiêm ngặt từ trên xuống dưới (nhóm nào khớp trước sẽ chặn nhóm ưu tiên hơn):

1. **`NOT_APPLICABLE` / `BLOCKED` (Nhóm 4):** Sản phẩm `OUT_OF_STOCK` (khi mục tiêu là đẩy bán hiện tại) hoặc ngoài phạm vi. Vẫn hiển thị luật để tham khảo, nhưng **khóa chọn đẩy bán**.
2. **`REFERENCE_ONLY` (Nhóm 3):** Luật là `EXPLORATORY` hoặc `DIRECTION_FLIP_ON_TEST` → chỉ tham khảo, không đưa vào nhóm ưu tiên.
3. **`CONDITIONAL` / `NEEDS_DATA` (Nhóm 2):** Luật `MAIN_RULE` + `STABLE_ON_TEST` nhưng thiếu dữ liệu bắt buộc (vd. thiếu `Market_Price_Num` cho `Deep_Discount_30pct`).
4. **`PRIORITY` (Nhóm 1 — hiển thị UI: "Ưu tiên xem xét"):** `IN_STOCK` + `MAIN_RULE` + `STABLE_ON_TEST` + đủ dữ liệu (`FEASIBLE`). Vẫn cần Manager xác nhận ngân sách trước khi triển khai thực tế (`CP-23`).

---

## 4. Decision Tables theo 5 `Decision Objectives` (`CP-08`, `CP-09`)

| Decision Objective | Cơ chế | Điều kiện chính | Kết quả / Nhóm phương án | Model dùng | Approval Status |
| --- | --- | --- | --- | --- | --- |
| `PORTFOLIO_ANALYSIS` | `FIRST_MATCH` | Có `Cluster_Tier1/2` hợp lệ | Hiển thị hồ sơ cụm (kể cả `C3` / `OUT_OF_STOCK`) | K-Means | `APPROVED` |
| `PORTFOLIO_ANALYSIS` | `FIRST_MATCH` | Default: Thiếu Cluster | Gắn `"Chưa phân cụm"` + cảnh báo dữ liệu | — | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | `Similarity_Score = NULL` | `UNSCORED` — kiểm tra dữ liệu | DT | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | `BS=False`, `High`, `IN_STOCK` | Ứng viên ưu tiên #1 (`1.076` SKU V3.1) | DT + KM | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | `BS=False`, `High`, `OUT_OF_STOCK` | Tiềm năng nhưng hết hàng (`13` SKU V3.1) | DT + KM | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | `BS=False`, `High`, `UNKNOWN` | Cần xác minh tồn kho | DT + KM | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | `BS=True`, không có Matched Rule | Bán chạy ngoài mẫu khuyến mãi đã học | DT + Apriori | `APPROVED` |
| `POTENTIAL_SKU_DISCOVERY` | `FIRST_MATCH` | Default: Medium/Low còn lại | Theo dõi chọn lọc / Ưu tiên thấp | DT | `APPROVED` |
| `PROMOTION_SELECTION` | `COLLECT` | `OUT_OF_STOCK` | Vẫn hiện luật nhưng gắn `BLOCKED` (Nhóm 4) | Apriori | `APPROVED` |
| `PROMOTION_SELECTION` | `COLLECT` | `EXPLORATORY` / `DIRECTION_FLIP` | Nhóm 3 — Tham khảo (`REFERENCE_ONLY`) | Apriori | `APPROVED` |
| `PROMOTION_SELECTION` | `COLLECT` | `MAIN_RULE`, `STABLE`, thiếu dữ liệu (vd. `R_044` ở `422217969`) | Nhóm 2 — Có điều kiện (`NEEDS_DATA`) | Apriori | `APPROVED` |
| `PROMOTION_SELECTION` | `COLLECT` | `MAIN_RULE`, `STABLE`, đủ dữ liệu (vd. `R_043` / `R_044` ở `223600010`) | Nhóm 1 — **"Ưu tiên xem xét"** | Apriori | `APPROVED` |
| `PROMOTION_SELECTION` | `COLLECT` | Default: không có luật nào | Chưa tìm được luật phù hợp (không ép đề xuất) | Apriori | `APPROVED` |
| `NEW_PRODUCT_EVALUATION` | `COLLECT` | Ngoài 7 ngành / Model lỗi | `NOT_ELIGIBLE` / Khóa Luồng B | KM + DT + Ap | `CONDITIONAL` |
| `NEW_PRODUCT_EVALUATION` | `COLLECT` | Hợp lệ (`Is_Best_Seller = NULL`) | Gán cụm + `LIVE_INFERENCE` + `COLLECT` luật | KM + DT + Ap | `CONDITIONAL` |
| `WHAT_IF_ANALYSIS` | `COLLECT` | Baseline vs Scenario hợp lệ | Chạy cùng pipeline, trả Delta Score/Cluster/Rule | KM + DT + Ap | `CONDITIONAL` |

---

## 5. Từ điển Enum chuẩn hóa (13 Enums)

| Enum Name | Allowed Values | Ý nghĩa nghiệp vụ | Rule / CP | Status |
| --- | --- | --- | --- | --- |
| `Alternative_Group` | `PRIORITY`, `CONDITIONAL`, `REFERENCE_ONLY`, `NOT_APPLICABLE` | Nhóm 1 hiển thị UI là **"Ưu tiên xem xét"** | `CP-20`, `CP-23` | `APPROVED` |
| `Business_Feasibility` | `FEASIBLE`, `NEEDS_DATA`, `BLOCKED` | `FEASIBLE` = không có rào cản dữ liệu đã biết | `CP-07` | `APPROVED` |
| `Rule_Match_Status` | `MATCHED`, `CANDIDATE`, `CONDITIONAL`, `NOT_APPLICABLE` | Trạng thái khớp Antecedent độc lập chất lượng | `CP-01`, `CP-07` | `APPROVED` |
| `Rule_Quality` | `MAIN_RULE`, `EXPLORATORY` | Chất lượng thống kê của luật Apriori | `CP-07` | `APPROVED` |
| `TEST_Validation_Status` | `STABLE_ON_TEST`, `DIRECTION_FLIP_ON_TEST` | Độ ổn định trên tập kiểm thử `TEST` | `CP-07` | `APPROVED` |
| `Warning_Status` | `NONE`, `DATA_MISSING`, `LOW_SAMPLE`, `SNAPSHOT_ONLY`, `NEEDS_MANAGER_CONFIRMATION` | Cảnh báo đi kèm phương án (khóa SQL ở Phase 2) | `CP-36` | `PENDING` (SQL check) |
| `Score_Source` | `OOF_TRAIN`, `TEST`, `LIVE_INFERENCE`, `SCENARIO` | Nguồn sinh điểm tương đồng | `CP-03` | `APPROVED` |
| `Similarity_Tier` | `High`, `Medium`, `Low`, `UNSCORED` | Ngưỡng `P50=0.1935`, `P75=0.3617` (`OOF_TRAIN`) | `SS-01` | `APPROVED` |
| `Shortlist_Status` | `DRAFT`, `SHARED`, `IN_REVIEW`, `NEEDS_INFO`, `COMPLETED`, `ARCHIVED` | Vòng đời danh sách SKU ưu tiên | `CP-16`, `CP-27` | `APPROVED` |
| `Shortlist_Item_Status` | `PENDING`, `IN_REVIEW`, `NEEDS_INFO`, `DECIDED`, `REJECTED`, `ON_HOLD` | Trạng thái từng SKU trong danh sách | `CP-27` | `APPROVED` |
| `Decision_Status` | `SELECTED`, `REJECTED`, `ON_HOLD`, `NEEDS_INFO` | Kết quả quyết định của Manager | `DM-01` | `APPROVED` |
| `Data_Version_Status` | `STAGING`, `VALIDATED`, `ACTIVE`, `ARCHIVED`, `FAILED` | Cần tinh gọn trùng `is_active` | `CP-31` | `PENDING` (SQL check) |
| `Model_Artifact_Status` | `READY`, `UNAVAILABLE`, `DEPRECATED` | Kiểm soát bật/tắt Luồng B | `ME-02` | `APPROVED` |
