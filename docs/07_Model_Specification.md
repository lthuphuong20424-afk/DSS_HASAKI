# 07. Model Specification — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| `model_version` | **`V3.1.0`** |
| Môi trường đã kiểm chứng (`OI-01` **CLOSED**) | `Python 3.11.7`, **`scikit-learn==1.6.1`**, `pandas==2.2.3`, `numpy==2.0.2`, `joblib==1.4.2` |
| Trạng thái Live Inference | **`READY` / `VERIFIED`** (`1.397/1.397` dòng `TEST` khớp, `max_abs_diff = 0.00005000`, `0` dòng `> 1e-4`) |

---

## 1. Tham số gốc từ `model_metadata.json` (`1.201 B`)

| Khóa JSON | Giá trị chuẩn |
| --- | --- |
| `km_features` (`8`) | `Log_Sale_Price`, `Discount_Percent`, `Has_Market_Price`, `Is_In_Stock`, `Has_Gift`, `Has_Promo_Text_Clean`, `Deep_Discount_30pct`, `Is_Clearance_Sale` |
| `dt_feature_cols` (`18`) | `Log_Sale_Price`, `Discount_Percent`, `Deal_Progress_Raw`, `Is_Combo_Pack_Code`, `Has_Market_Price`, `Is_In_Stock`, `Has_Gift`, `Has_Promo_Text_Clean`, `Deep_Discount_30pct`, `Is_Clearance_Sale`, `Has_Deal`, `Cat_C103`, `Cat_C12`, `Cat_C156`, `Cat_C2049`, `Cat_C23`, `Cat_C4`, `Cat_C96` |
| `promo_strategies` (`5`) | `Has_Gift`, `Has_Promo_Text_Clean`, `Is_Combo_Pack`, `Deep_Discount_30pct`, `Is_Clearance_Sale` (`DEC-02`) |
| `log_price_median_train` | `11.9382` |
| `discount_median_train` | `28.21` |
| `best_params_dt` | `{"max_depth": 8, "min_samples_leaf": 50, "class_weight": null}` |
| `best_threshold_f1_oof_train` | `0.2215` |
| `similarity_p50_oof_train` | **`0.1935`** (ngưỡng `Low` / `Medium`) |
| `similarity_p75_oof_train` | **`0.3617`** (ngưỡng `Medium` / `High`) |
| `q80_table` | `{"C103": 3.0, "C12": 26.8, "C156": 14.6, "C2049": 30.0, "C23": 12.0, "C4": 35.6, "C96": 22.0}` |

---

## 2. Phân cụm 2 tầng K-Means (`k=5` Tier 1, `14` cụm con Tier 2)

- `TRAIN Silhouette Score (Tier 1)`: **`0.3963`**.

| Cụm T1 | Số SKU (`n`) | Tỷ lệ Best-Seller | Giá trung vị | Tỷ lệ còn hàng (`IN_STOCK`) | Ghi chú vận hành |
| --- | --- | --- | --- | --- | --- |
| `C0` | `957` | `22.2%` | `154.000đ` | `81.5%` | Chứa SKU `422217969` (Torriden) |
| `C1` | `2.129` | `26.3%` | `159.000đ` | `91.5%` | Chứa SKU `223600010` (Senka) |
| `C2` | `2.612` | `18.5%` | `157.000đ` | `89.6%` | Cụm lớn nhất danh mục |
| `C3` | `844` | `0.0%` | `83.500đ` | `IN_STOCK = 20`, `OUT_OF_STOCK = 824` | **Không chặn cứng `C3` (`CP-04` / `SG-01`)** — `20` SKU còn hàng vẫn được đánh giá bình thường |
| `C4` | `411` | `28.2%` | `264.000đ` | `98.3%` | Phân khúc giá cao, tỷ lệ BS cao nhất |

---

## 3. Mô hình Decision Tree (`dt_model.joblib`)

| Chỉ số đánh giá | Giá trị | Ghi chú |
| --- | --- | --- |
| `cv_pr_auc` | `0.3625` | Cross-validation trên `TRAIN` |
| `oof_pr_auc` | `0.3669` | Out-of-fold trên `TRAIN` |
| `test_pr_auc` | `0.3363` | Tập `TEST` (`1.397` SKU, `0` leaked families) |
| `test_roc_auc` | `0.7513` | Tập `TEST` |
| `test_f1_at_train_thr` | `0.4449` | Tại ngưỡng `0.2215` từ `OOF_TRAIN` |

- **Cảnh báo mẫu nhỏ (`OI-04`):** Ngành **`C156` (`n = 13` ở `TEST`)** và **`C103` (`n = 29` ở `TEST`)** có độ tin cậy thống kê thấp hơn ngành lớn — bắt buộc gắn badge cảnh báo trên UI & báo cáo.

---

## 4. Tập 55 luật kết hợp Apriori (`3c_apriori_rules.csv`)

| Phân nhóm chất lượng & ổn định | Số luật | Xử lý mặc định trong `CP-20` |
| --- | --- | --- |
| `MAIN_RULE` + `STABLE_ON_TEST` | **`36`** | Đủ điều kiện vào **Nhóm 1 ("Ưu tiên xem xét")** hoặc **Nhóm 2 (`NEEDS_DATA`)** nếu thiếu dữ liệu |
| `MAIN_RULE` + `DIRECTION_FLIP_ON_TEST` | **`6`** | Đưa xuống **Nhóm 3 (`REFERENCE_ONLY`)** |
| `EXPLORATORY` + `STABLE_ON_TEST` | **`10`** | Đưa xuống **Nhóm 3 (`REFERENCE_ONLY`)** |
| `EXPLORATORY` + `DIRECTION_FLIP_ON_TEST` | **`3`** | Đưa xuống **Nhóm 3 (`REFERENCE_ONLY`)** |
| **Tổng cộng** | **`55`** | Không luật nào được diễn giải là **nhân quả** (`EX-01`) |

---

## 5. Kết quả kiểm chứng Live Inference (`Phase 0` / `verify_inference.py`)

Đã thực thi thực tế trên máy Windows (`D:\hasaki_dss`) với `.venv` Python `3.11.7`:
- Cả 4 file `.joblib` (`dt_model`, `kmeans_t1`, `kmeans_t2`, `scaler_t1`) load **không warning, không lỗi**.
- Internal `_sklearn_version` khớp tuyệt đối **`1.6.1`**.
- Đối chiếu **1.397/1.397 dòng `TEST`**:
  - `max_abs_diff = 0.00005000`
  - `mean_abs_diff = 0.00001961`
  - Số dòng lệch `> 1e-4` = **`0`**

---

## 6. Ràng buộc kỹ thuật bắt buộc cho OpenCode + DeepSeek
- **`CP-02` / `ME-02`:** Nếu nạp `.joblib` thất bại, đặt `ModelArtifactVersion.status = UNAVAILABLE`, trả `HTTP 503` cho `/api/v1/inference/*`, **cấm tự động `refit`**.
- **`CP-03` / `WI-01`:** Trong What-if (`S10`), cả `Baseline` (`Score_Source = LIVE_INFERENCE`) và `Scenario` (`Score_Source = SCENARIO`) **phải đi qua cùng `InferencePreprocessor` và cùng `Model_Version`**.
- **An ninh:** Chỉ load file `.joblib` từ thư mục server tin cậy; **không** cho phép upload `.joblib` qua API web (`BR-12`).
