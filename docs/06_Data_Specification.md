# 06. Data Specification — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Canonical `Run_ID` | **`RUN_20261224_233851_HN_SITE_DEFAULT`** |
| `Schema_Version` | `3.1` |
| `Region` | `HN_SITE_DEFAULT` |
| Thời gian snapshot | `2026-12-24T23:38:51+07:00` → `2026-12-25T02:31:28+07:00` |
| `model_version` | `V3.1.0` |
| Split dữ liệu (`DEC-01`) | `80/20` Group Split theo `Family_ID` (`TRAIN = 5.556`, `TEST = 1.397`, **`0` leaked families**) |

> **Cảnh báo `OI-02`:** File Excel Schema V3.1 cũ có chỗ ghi `TR-20 = 70/30` và `69` trường. Theo thực tế dữ liệu đã chốt (`DEC-01`), chuẩn chính thức là **`80/20` Group Split** và **`64` cột** ở `2_preprocessing_Hasaki_Cleaned.csv`.

---

## 1. Kiểm kê Canonical Artifacts & SHA256 (Bắt buộc kiểm tra khi nạp)

| File | Kích thước (Bytes) | SHA256 | Số dòng × cột | Trạng thái sử dụng |
| --- | --- | --- | --- | --- |
| `DSS_Hasaki_V31_Final_Artifacts.zip` | `1,079,371` | `32EFC09ECDF379779978D0E81A12F813BA0617F79A4F4AB12F2D793538060AE3` | — | Gói artifact gốc |
| `2_preprocessing_Hasaki_Cleaned.csv` | `9,595,206` | `8bed6ab7d976...` | `6.953 × 64` | **Import DB** (`product_skus`, `product_snapshots`) |
| `2c_model_ready_features.csv` | `2,315,816` | `056d44c0701c...` | `6.953 × 34` | **Tham chiếu / Verify** (`Product_ID` và `SKU` là **2 cột riêng**) |
| `3c_apriori_rules.csv` (**CANONICAL**) | **`8,606`** | **`55CB7DA4B85ABAB886980C70E66929AC78F992D53C68BAFF536D756050744B1E`** | `55 × 18` | **Import DB** (`apriori_rules`) |
| `oof_predictions.csv` | `832,434` | — | `6.953` dòng | **Import DB** (`sku_predictions`, ưu tiên hơn `3b`) |
| `3a_kmeans_clusters.csv` | `729,748` | — | `6.953` dòng | **Import DB** (`cluster_t1`, `cluster_t2`) |
| `dt_model.joblib` | `9,273` | `3580563F6D87CC07C4DB979C7FDB46231F2E6D8494D0F0E476B3A5ED6E70E060` | sklearn `1.6.1` | **Load server-side** (Luồng B) |
| `kmeans_t1.joblib` | `23,271` | — | sklearn `1.6.1` | **Load server-side** (Luồng B) |
| `kmeans_t2.joblib` | `28,717` | — | sklearn `1.6.1` | **Load server-side** (Luồng B) |
| `scaler_t1.joblib` | `1,207` | — | sklearn `1.6.1` | **Load server-side** (Luồng B) |
| `model_metadata.json` | `1,201` | — | JSON | **Load server-side** (ngưỡng `Q80/P50/P75/medians`) |

### Các file **TUYỆT ĐỐI KHÔNG** import vào DB vận hành / phải bỏ qua
- **Bỏ qua bản cũ `3c_apriori_rules.csv`** có kích thước `6.113 B` (SHA256 `83D418DD1F7AB2DE2F11AC062B0CE47C6515F4B2A8D419DE165D5EBC6F7D36A0`). Chỉ dùng bản `8.606 B`.
- **Không import vào DB vận hành** (lưu archive offline để kiểm toán/tái xử lý): `listing.csv`, `task_listing.csv`, `1_raw_hasaki_products.csv`, `2b_split_manifest.csv`.
- **Bỏ qua 3 run cũ** trên local: `232721`, `232730`, `233616`.

---

## 2. Schema chuẩn của `3c_apriori_rules.csv` (18 cột thực tế)

```text
Model_Version, Rule_ID, Scope, Rule_Tier, Antecedent, Consequent, Order,
N_Complete_Case, N_Antecedent, N_Both, Support, Confidence, Baseline_BS_Rate,
Lift, TEST_N_Antecedent, TEST_Confidence, TEST_Lift, TEST_Validation_Status
```
- Lưu ý `OI-03`: `3c_apriori_rules.csv` không có cột `Run_ID`; ETL (`etl_loader.py`) tự gắn `run_id = RUN_20261224_233851_HN_SITE_DEFAULT` khi nạp DB — **không sửa file gốc**.

---

## 3. Bộ KPI chuẩn đã kiểm chứng (`CP-21`)

Mọi truy vấn Dashboard (`S01`) và kiểm thử tự động (`test_cp21_dashboard_real_kpis`) **phải khớp chính xác 100%**:

| Chỉ tiêu KPI | Giá trị chính xác | Ghi chú / Quy tắc tách bạch |
| --- | --- | --- |
| Tổng số SKU (`total_skus`) | **`6.953`** | `6.953` unique SKU, không nhân bản |
| Còn hàng (`in_stock`) | **`5.494`** (`79.0%`) | `Availability_Status = IN_STOCK` |
| Hết hàng (`out_of_stock`) | **`1.459`** (`21.0%`) | `Availability_Status = OUT_OF_STOCK` |
| `UNKNOWN / NULL` tồn kho | **`0`** | — |
| Bán chạy chuẩn Q80 (`best_sellers_q80`) | **`1.372`** | `Is_Best_Seller_Q80 = True` |
| `Similarity_Score_OOF` NULL | **`0`** | — |
| `Similarity_Tier = Low` | **`3.469`** | `< 0.1935` |
| `Similarity_Tier = Medium` | **`1.750`** | `>= 0.1935` và `< 0.3617` |
| `Similarity_Tier = High` (tổng) | **`1.734`** | `645` BS + `1.089` Not BS (`13` OOS + **`1.076` `IN_STOCK`**) |
| **Tiềm năng ưu tiên (`priority_potential_skus`)** | **`1.076`** | `865` `OOF_TRAIN` + `211` `TEST` (bắt buộc tách khỏi `1.734`) |
| Tổng luật Apriori (`apriori_rules`) | **`55`** | `36` `MAIN+STABLE`, `6` `MAIN+FLIP`, `10` `EXPL+STABLE`, `3` `EXPL+FLIP` |
| Strategy grain (`3_final_data_2`) | **`34.765`** dòng | `6.953 × 5` chiến lược (`CP-13`, chấp nhận 1:5) |

---

## 4. Ánh xạ Dữ liệu → Chức năng (Field-level)

| Func ID | Source File | Source Field | Ý nghĩa nghiệp vụ | Quy tắc xử lý | Screen | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| `F01a/b` | `manifest.json` | `Run_ID`, `Started_At`, `Ended_At`, `Region` | Metadata đợt crawl | Hiển thị ngày snapshot | `S01`, `S13` | Khớp `Run_ID` |
| `F01a` | `2d_descriptive_derived_metrics.csv` | `Category_L1`, `Total_SKUs`, `SKUs_Sold_Gt_0` | Tổng hợp ngành | Fallback tính từ `2_preprocessing` | `S01` | `8` dòng |
| `F02–F03` | `2_preprocessing_Hasaki_Cleaned.csv` | `SKU`, `Product_Name`, `Brand_Name`, `Sale_Price_Num`, `Market_Price_Num`, `Discount_Percent`, `Availability_Status`, 5 cờ KM | Hồ sơ sản phẩm sạch | Giữ nguyên `NULL` (không điền `0`) | `S02`, `S03` | `6.953` unique SKU |
| `F04a/b` | `3_final_data_1_Two_Stage_Clustered_Hasaki.csv` | `Cluster_Tier1`, `Cluster_Tier2`, `Is_Best_Seller_Q80` | Phân khúc 2 tầng | Ánh xạ tên tiếng Việt cụm | `S04` | `6.953` unique SKU |
| `F05` | `oof_predictions.csv` | `Similarity_Score_OOF`, `Score_Source`, `Similarity_Tier` | Điểm tương đồng mô hình | Lưu `0–1`, hiển thị `0–100` | `S05`, `S03` | Ưu tiên hơn `3b` |
| `F07–F08` | `3c_apriori_rules.csv` | `Rule_ID`, `Scope`, `Rule_Tier`, `Antecedent`, `Support`, `Confidence`, `Lift`, `TEST_Lift`, `TEST_Validation_Status` | 55 luật Apriori | Gắn `Model_Version` khi nạp | `S07`, `S08`, `S11` | `55` unique `Rule_ID` |
| `F07` (ref) | `3_final_data_2_MASTER_Hot_SKUs_All_Strategies.csv` | `SKU`, `Strategy`, `Strategy_Active`, `Rule_ID`, `Rule_Lift_TRAIN` | Bảng đối chiếu tĩnh 1:5 | **Không thay cho matching động** | `S07` (ref) | `34.765` dòng |
| `F09–F11` | `models/*.joblib` + `model_metadata.json` | `scaler_t1`, `kmeans_t1`, `kmeans_t2`, `dt_model`, `P50/P75/Q80/medians` | Suy luận trực tiếp Luồng B | Chỉ nạp từ server tin cậy | `S09`, `S10`, `S13` | Phase 0 PASS |
| `F16`, `F18a` | `model_metrics_summary.json` | `model_version`, `cv_pr_auc`, `test_pr_auc`, `test_roc_auc` | Đánh giá chất lượng mô hình | Hiển thị tab Admin | `S13` | JSON hợp lệ |
| `F06`, `F13–F15` | Runtime PostgreSQL | `shortlists`, `shortlist_items`, `shortlist_comments`, `decision_records`, `audit_logs` | Dữ liệu phát sinh khi vận hành | Tách biệt khỏi dữ liệu gốc | `S06`, `S11`, `S12` | FK + optimistic lock |

---

## 5. Ba kịch bản SKU thật (Golden Scenarios)

| SKU (`product_id`) | Tên sản phẩm & Ngành | Dữ liệu chính | Kết quả chuẩn DSS Engine | Ràng buộc Demo |
| --- | --- | --- | --- | --- |
| **`223600010`** | *Sữa Chống Nắng Senka Kiềm Dầu, Mịn Lì Cho Da Dầu 40ml* (`C4`) | `TRAIN`/`OOF_TRAIN`, `C1/C1_S1`, giá `154.000đ` (thị trường `225.000đ`, giảm `31.56%`), bán `28`, `IN_STOCK`, `BS=False`, `Sim=0.6111` (`High`), `Deep_Discount_30pct=True`, `Has_Gift=False` | **`R_044`** (`Lift=1.6814`, `TEST_Lift=2.3000`, `STABLE_ON_TEST`) → **`CANDIDATE` / Nhóm 1 ("Ưu tiên xem xét")** | Dùng cho demo Shortlist `IN_STOCK` & What-if `S10` |
| **`422217969`** | *Kem Chống Nắng Torriden Nâng Tông Da 60ml* (`C4`) | `TRAIN`/`OOF_TRAIN`, `C0/C0_S0`, giá `240.000đ`, `market=NaN`, `disc=NaN`, bán `29`, `IN_STOCK`, `BS=False`, `Sim=0.6111` (`High`), `Has_Gift=False`, `Has_Promo_Text_Clean=False`, `Deep_Discount_30pct=NaN`, `Is_Combo_Pack=NaN` | **`COLLECT`**: **`R_043`** (`Lift=1.3322`, `TEST_Lift=1.0862`) = Nhóm 1 **AND** **`R_044`** = **`CONDITIONAL` / `NEEDS_DATA`** (Nhóm 2) | Kiểm chứng cơ chế `COLLECT` (`CP-09`) |
| **`422447916`** | *[HSD 01/2027] Sữa Rửa Mặt Paula's Choice Cân Bằng Ẩm, Giảm Dầu Thừa 237ml* (`C4`) | `TEST`, `C3/C3_S0`, giá `343.000đ`, `market=NaN`, bán `0`, **`OUT_OF_STOCK`**, `Is_Clearance_Sale=True`, `BS=False`, `Sim=0.0000` (`Low`) | **`BLOCKED` do `OUT_OF_STOCK`** (không phải do `C3`) | **Chỉ demo ở `S02`/`S07`**, **cấm đưa vào Shortlist `IN_STOCK` (`CP-26`)** |
