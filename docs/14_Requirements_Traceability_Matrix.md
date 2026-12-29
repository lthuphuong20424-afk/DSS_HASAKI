# 14. Requirements Traceability Matrix (RTM) — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Chuỗi truy xuất | `BO → BR → BP → UC → Module → Func ID → Rule ID → Data Source → Screen → AC / UAT → Phase → Latest Status` |

---

## 1. Ma trận truy xuất khép kín (End-to-End RTM)

| BO | BR | BP | UC | Module | Func ID | Rule ID | Data Source / Table | Screen | AC / UAT | Phase | Latest Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BO-01` | `BR-04` | `BP-01` | `UC03` | `M03` | `F04a/b` | `SG-01` | `3_final_data_1` (`product_snapshots`) | `S04` | `AC-07` | Phase 4 | Implemented (confirm UI) |
| `BO-02` | `BR-02` | `BP-01` | `UC02` | `M01` | `F01a/b` | `EX-01` | `manifest`, `2d`, `oof` | `S01` | `AC-05`, `UAT-01` | Phase 4 | **`VERIFIED (API + UI)`** |
| `BO-02` | `BR-03` | `BP-01` | `UC02` | `M02` | `F02`, `F03` | `PE-01` | `2_preprocessing` (`product_skus`, `snapshots`) | `S02`, `S03` | `AC-05`, `UAT-04` | Phase 4 | Implemented (confirm UI) |
| `BO-02` | `BR-05` | `BP-02` | `UC04` | `M04` | `F05` | `SS-01`, `PE-01` | `oof_predictions` (`sku_predictions`) | `S05` | `AC-05` | Phase 5 | Implemented |
| `BO-03` | `BR-06` | `BP-03` | `UC05`, `UC06` | `M08` | `F06a–d` | `SH-01` | `shortlists`, `shortlist_items`, `comments` | `S06` | `AC-06`, `UAT-05` | Phase 5 | **`VERIFIED (API)`** |
| `BO-03` | `BR-07` | `BP-03` | `UC08` | `M05` | `F07`, `F08` | `PM-01`, `PC-01` | `3c_apriori_rules` (`apriori_rules`) | `S07`, `S08` | `AC-01..04`, `UAT-02..03` | Phase 6 | Implemented (add Golden pytest) |
| `BO-03` | `BR-08` | `BP-03` | `UC10` | `M08` | `F12` | `RC-01`, `RK-01` | DSS Engine (`dss_engine.py`) | `S11` | `AC-01`, `AC-12` | Phase 7 | Implemented |
| `BO-05` | `BR-09` | `BP-06`, `BP-07` | `UC10`, `UC11` | `M08`, `M09` | `F13–F15` | `DM-01`, `EX-01` | `decision_records` | `S11`, `S12` | `AC-10`, `UAT-06` | Phase 7 | Implemented (CSV export) |
| `BO-04` | `BR-10` | `BP-04` | `UC07` | `M06` | `F09`, `F10` | `ME-01`, `ME-02` | `models/*.joblib`, `metadata.json` | `S09` | `AC-11`, `UAT-09` | Phase 8 | **`VERIFIED (API + UI)`** |
| `BO-04` | `BR-11` | `BP-05` | `UC09` | `M07` | `F11a/b` | `WI-01`, `DV-02` | `models/*.joblib`, `metadata.json` | `S10` | `AC-08`, `UAT-10` | Phase 8 | **`VERIFIED (CP-15 API)`** |
| `BO-05` | `BR-12` | `BP-08` | `UC12–UC14` | `M10` | `F00a/b`, `F16–F18` | `VC-01`, `RBAC-01` | `data_runs`, `users`, `audit_logs` | `S13`, `S14` | `AC-09`, `AC-14`, `UAT-07..08` | Phase 2–3 | Partial (Alembic + staging upload pending) |

---

## 2. Checklist bàn giao ưu tiên cho OpenCode + DeepSeek

1. **Xác nhận UI trình duyệt** cho `CatalogAndClustersPanel.tsx` (`S02`, `S03`, `S04`) sau khi sửa lỗi import Vite (`image_e3fbf5.jpg`).
2. **Hoàn thiện Alembic migration** cho nhóm `PENDING` DB hardening: **`CP-29`**, **`CP-30`**, **`CP-31`**, **`CP-32`**, **`CP-33`**, **`CP-36`**.
3. **Hoàn thiện staging upload & rollback** ở endpoint `POST /api/v1/admin/data-versions/import` (`BR-12` / `F16`).
4. **Mở rộng test suite** (`backend/tests/` + Playwright E2E) để phủ đủ `AC-01..AC-04`, `AC-07`, `AC-09`, `AC-10` và toàn bộ `UAT-01..UAT-10`.
