# 10. Database Specification — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| DBMS | **PostgreSQL `16-alpine`** (Docker container `hasaki_dss_db`) |
| ORM / Migration | `SQLAlchemy` + `Alembic` |
| Trạng thái hardening | Các bảng lõi đã tạo bằng SQLAlchemy; **`CP-29..CP-36`** cần khóa đầy đủ bằng Alembic migration (`OI-05`) |

---

## 1. Sơ đồ quan hệ thực thể (ER Summary — Mermaid)

```mermaid
erDiagram
    DATA_RUNS ||--o{ PRODUCT_SNAPSHOTS : contains
    DATA_RUNS ||--o{ SKU_PREDICTIONS : contains
    DATA_RUNS ||--o{ APRIORI_RULES : contains
    DATA_RUNS ||--o{ SHORTLISTS : pins_version
    MODEL_ARTIFACT_VERSIONS ||--o{ SKU_PREDICTIONS : generated_by
    CATEGORY_REFS ||--o{ PRODUCT_SKUS : classifies
    PRODUCT_SKUS ||--o{ PRODUCT_SNAPSHOTS : snapshotted_as
    PRODUCT_SKUS ||--o{ SKU_PREDICTIONS : scored_as
    SHORTLISTS ||--o{ SHORTLIST_ITEMS : includes
    SHORTLIST_ITEMS ||--o{ SHORTLIST_COMMENTS : discusses
    USERS ||--o{ SHORTLISTS : creates
    USERS ||--o{ DECISION_RECORDS : decides
    USERS ||--o{ AUDIT_LOGS : triggers
    DECISION_RESULTS ||--o{ RECOMMENDATION_ALTERNATIVES : produces
    RECOMMENDATION_ALTERNATIVES ||--o{ RULE_EVIDENCE : cites
    DECISION_RESULTS ||--o{ DECISION_RECORDS : finalized_by
```

---

## 2. Danh mục 18 bảng Physical Schema (Phân biệt bảng đã có vs cần hoàn thiện `CP-29..CP-36`)

| Tên bảng | Grain / Khóa chính | Mục đích & Ràng buộc chính | Trạng thái |
| --- | --- | --- | --- |
| `users` | `id` (PK), `username` (UNIQUE) | Tài khoản & `role` (`CATEGORY_MANAGER`/`MARKETING_MANAGER`/`ADMINISTRATOR`), `password_hash`, `is_active` | Implemented |
| `data_runs` | `run_id` (PK) | Metadata đợt crawl (`schema_version`, `region`, `status`: `STAGING/VALIDATED/ACTIVE/ARCHIVED/FAILED`) | Implemented (siết `CP-31` bỏ trùng `is_active`) |
| `model_artifact_versions` | `model_version` (PK) | Trạng thái `.joblib` (`READY/UNAVAILABLE/DEPRECATED`), ngưỡng `p50`, `p75`, `f1_threshold`, checksum SHA256 | Implemented (bổ sung versioned `q80_table` `CP-30`) |
| `category_refs` | `category_code` (PK) | 7 ngành hàng (`C4`, `C23`, `C96`, `C12`, `C103`, `C2049`, `C156`), `category_name` | Implemented (chuyển `q80_threshold` sang bảng versioned `CP-30`) |
| `category_version_thresholds` | `(run_id, model_version, category_code)` (PK) | Lưu `q80_threshold` theo từng phiên bản (`CP-30`) | **`PENDING (Alembic CP-30)`** |
| `product_skus` | `product_id` (PK) | Master SKU bất biến (`product_name`, `brand_name`, `category_code` FK, `product_url`) | Implemented |
| `product_snapshots` | `(run_id, product_id)` (Composite PK) | Dữ liệu sạch `6.953` dòng (`split_set`, `stock_status`, `sale_price_num`, `market_price_num` NULLable, `discount_percent` NULLable, `monthly_sold_num`, `is_best_seller_q80`, 5 cờ KM, `cluster_t1`, `cluster_t2`) | Implemented |
| `sku_predictions` | `(run_id, model_version, product_id)` (Composite PK) | Điểm tương đồng (`eval_source`, `similarity_score_oof` `0–1`, `similarity_level`) | Implemented |
| `apriori_rules` | `(run_id, model_version, rule_id)` (Composite PK) | `55` luật Apriori (`scope`/`category_code`, `rule_tier`, `antecedent`, `support`, `confidence`, `lift`, `test_lift`, `test_validation_status`) | Implemented |
| `shortlists` | `id` (PK) | Shortlist 6 trạng thái (`title`, `run_id`, `status`, `created_by`, **`version` integer cho optimistic lock `CP-35`**) | Implemented |
| `shortlist_items` | `(shortlist_id, product_id)` (UNIQUE) | Từng SKU trong Shortlist (`item_status`, `note`) | Implemented |
| `shortlist_comments` | `id` (PK) | Append-only comment thread theo `shortlist_id` / `product_id` | Implemented |
| `decision_results` | `id` (PK) | Kết quả 1 lần chạy DSS Engine (`objective`, `run_id`, `model_version`, `score_source`) | To harden (`CP-29`) |
| `recommendation_alternatives` | `id` (PK) | 4 nhóm `CP-20` thuộc `result_id` | To harden (`CP-29`) |
| `rule_evidence` | `id` (PK) | Snapshot đầy đủ Lift/Conf/Support/TEST của từng luật dẫn chứng | To harden (`CP-29`) |
| `decision_records` | `id` (PK) | Quyết định bất biến của Manager (`result_id`, `selected_alternative_id`, `decision_status`, `note`, `decided_by`, `run_id`, `model_version`) | Implemented (siết composite FK **`CP-33`**) |
| `new_product_evaluations` | `id` (PK) | Lưu input + derived features + kết quả SP mới `S09` (`is_best_seller = NULL`) | **`PENDING (Alembic CP-32)`** |
| `what_if_scenarios` | `id` (PK) | Lưu `baseline` + `scenario` + `delta` cùng `model_version` (`S10`) | **`PENDING (Alembic CP-32)`** |
| `audit_logs` | `id` (PK) | Nhật ký hành động quản trị & thay đổi trạng thái (append-only) | Implemented |

---

## 3. Ràng buộc SQL & Index bắt buộc (`CP-29`, `CP-30`, `CP-31`, `CP-33`, `CP-35`, `CP-36`)

```sql
-- CP-30 & DV-01: Giá hợp lệ, cho phép NULL ở market_price_num
ALTER TABLE product_snapshots
  ADD CONSTRAINT ck_price_positive CHECK (sale_price_num > 0),
  ADD CONSTRAINT ck_market_ge_sale CHECK (market_price_num IS NULL OR market_price_num >= sale_price_num);

-- CP-36: Khóa enum trạng thái Shortlist & Model & Data Run
ALTER TABLE shortlists
  ADD CONSTRAINT ck_shortlist_status CHECK (status IN ('DRAFT','SHARED','IN_REVIEW','NEEDS_INFO','COMPLETED','ARCHIVED'));

ALTER TABLE data_runs
  ADD CONSTRAINT ck_data_run_status CHECK (status IN ('STAGING','VALIDATED','ACTIVE','ARCHIVED','FAILED'));

ALTER TABLE model_artifact_versions
  ADD CONSTRAINT ck_model_status CHECK (status IN ('READY','UNAVAILABLE','DEPRECATED'));

-- CP-31: Chỉ cho phép tối đa 1 Data_Run ở trạng thái ACTIVE
CREATE UNIQUE INDEX uq_single_active_run ON data_runs ((status)) WHERE status = 'ACTIVE';

-- CP-33: Ràng buộc selected_alternative_id thuộc đúng result_id
-- Thực thi qua UNIQUE (result_id, id) trên recommendation_alternatives
-- và FOREIGN KEY (result_id, selected_alternative_id) REFERENCES recommendation_alternatives (result_id, id);

-- Index tối ưu hiệu năng truy vấn Luồng A
CREATE INDEX idx_snap_run_cat_stock ON product_snapshots (run_id, category_code, stock_status);
CREATE INDEX idx_pred_run_level ON sku_predictions (run_id, similarity_level);
```

> **Lưu ý `CP-34` (Historical Version Handling):** Mọi `shortlists` và `decision_records` cũ **bắt buộc giữ nguyên `run_id` và `model_version` gốc**. Khi Admin kích hoạt `Data_Run` mới (`ACTIVE`), **không** cascade-update các bản ghi lịch sử.
