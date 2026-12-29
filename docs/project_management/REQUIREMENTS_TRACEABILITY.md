# Đối chiếu yêu cầu 1.2 · 26/12/2026

| Nội dung | Thành phần | Bằng chứng |
| --- | --- | --- |
| Giao diện C và logo gốc | frontend/src/App.tsx, Home.tsx, index.css và public/hasaki.webp | Ảnh trong XEM_TRUOC và đối chiếu byte trong scripts/e2e_v12.cjs |
| S01–S05, phân khúc, sản phẩm | CatalogAndClustersPanel.tsx, App.tsx và business.ts | test_design_c.py và kiểm tra từ danh mục tới ưu đãi |
| S06–S08, so sánh, CP-20 và CP-26 | ShortlistPanel.tsx, PromoAnalysisPanel.tsx, sample_counts.py | Kiểm tra 23 phương án, 55 mục tham chiếu và sản phẩm hết hàng |
| S09–S10, chia quyền và giá thiếu | FlowBPanel.tsx, api/inference.py | test_flow_b.py, verify_inference.py và hai màn hình theo vai trò |
| S11–S12, căn cứ và báo cáo | ReportsPanel.tsx, api/collaboration.py, services/decision_report.py | Lưu trực tiếp, lưu theo danh sách, CSV tiếng Việt và kiểm tra bất đồng phiên bản |
| S13–S14, quản trị và đăng nhập | AdminAndReportsPanel.tsx, App.tsx | Nhật ký, tài khoản và kiểm tra cấm xuất CSV bằng quyền quản trị |
| EX-01 | ui.tsx và xuất báo cáo | Kiểm tra chú thích giới hạn trên màn hình và dòng cuối CSV |

---

> Từ đây là nhật ký của các phiên bản trước. Kết quả kiểm thử và đường dẫn máy cũ chỉ áp dụng cho phiên bản được ghi trong mục đó.

# REQUIREMENTS_TRACEABILITY.md — HASAKI DSS V1.1

> Trạng thái: `IMPLEMENTED`, `VERIFIED` (pytest/API/E2E/parity thực tế), `DOCUMENTED`, `SUPERSEDED`.
> Cập nhật lần cuối: 2026-12-26 — V1.1 sau rà soát `CP-01 → CP-38`, 10 module, 28 chức năng, 14 màn hình, 8 nghiệp vụ, 17 Business Rules, 14 Acceptance Criteria, 10 UAT.
> Bằng chứng chính: `TEST_STATUS.md`, `backend/pytest_results_final.txt` (79 passed), `backend/verify_inference_result.txt` (PASS), `backend/e2e_ui_smoke_result.txt` (101/101), `backend/docker_compose_smoke_result.txt` (29/29), log clean-install `D:\hasaki_dss_db_backup\clean_install_V1.1.log` (chạy tại stage tạm `D:\hasaki_dss_clean_stage\HASAKI_DSS_V1.1`, đã teardown và xóa sau khi ghi log).
> Nguồn chuẩn nghiệp vụ: 14 tài liệu `docs/01` → `docs/14` (giữ nguyên, không sửa).

## 1. Ma trận truy xuất khép kín (`BO → BR → BP → UC → Module → Func → Rule → Data → Screen → AC/UAT`)

| BO | BR | BP | UC | Module | Func | Rule | Data Source / Table | Screen | AC / UAT | Trạng thái V1.1 | Bằng chứng chính |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BO-01 | BR-04 | BP-01 | UC03 | M03 | F04a/b | SG-01 | `product_snapshots` | S04 | AC-07 | **VERIFIED** | `test_clusters_summary_and_detail_are_identical`, `test_ac07_c3_in_stock_not_blocked`; E2E S04 (5 cụm T1/14 cụm con, badge C156 n=13/C103 n=29) |
| BO-02 | BR-02 | BP-01 | UC02 | M01 | F01a/b | EX-01 | `manifest`, `oof_predictions`, `sku_predictions` | S01 | AC-05, UAT-01 | **VERIFIED** | `test_cp21_dashboard_real_kpis` (6953/5494/1459/1372/1734/1076/55/36, P50/P75), E2E S01 (KPI + ECharts + READY + EX-01) |
| BO-02 | BR-03 | BP-01 | UC02 | M02 | F02, F03 | PE-01 | `product_skus`, `product_snapshots` | S02, S03 | AC-05, UAT-04 | **VERIFIED** | `test_products_catalog_filters_and_detail`, `test_golden_skus_resolve_both_sku_and_internal_product_id`; E2E S02/S03 |
| BO-02 | BR-05 | BP-02 | UC04 | M04 | F05 | SS-01, PE-01 | `sku_predictions`, `product_snapshots` | S05 | AC-05 | **VERIFIED** | `/products?only_priority_potential=true` (1076 SKU), E2E S05 (danh sách + drawer gợi ý + CP-20 + EX-01) |
| BO-03 | BR-06 | BP-03 | UC05, UC06 | M08 | F06a–d | SH-01 | `shortlists`, `shortlist_items`, `shortlist_comments` | S06 | AC-06, UAT-05 | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`, `test_cp26_blocks_out_of_stock_in_shortlist`, `test_cp34_rbac_blocks_mkt_creating_shortlist`; E2E S06 |
| BO-03 | BR-07 | BP-03 | UC08 | M05 | F07, F08 | PM-01, PC-01 | `apriori_rules`, `rule_evidence` | S07, S08 | AC-01..04, UAT-02/03 | **VERIFIED** | `test_engine_golden.py` (golden Senka/Torriden/OOS, AC-03/04, scope, RK-01), `test_rules_endpoint_filters_and_rbac`; E2E S07 COLLECT + S08 55 luật |
| BO-03 | BR-08 | BP-03 | UC10 | M08 | F12 | RC-01, RK-01 | `dss_engine.py` | S11 | AC-01, AC-12 | **VERIFIED** | `test_rk01_rank_within_group_is_deterministic`, `test_ac12_empty_options_message_and_unit_helpers`, E2E S03/S05/S11 |
| BO-05 | BR-09 | BP-06, BP-07 | UC10, UC11 | M08, M09 | F13–F15 | DM-01, EX-01 | `decision_records`, `decision_results`, `recommendation_alternatives` | S11, S12 | AC-10, UAT-06 | **VERIFIED** | `test_ac10_decision_immutable_evidence_and_filters`, `test_decision_record_filter_shortlist_id`, `test_reports_export_csv_bom_ex01_filters_and_rbac`; E2E S11/S12 |
| BO-04 | BR-10 | BP-04 | UC07 | M06 | F09, F10 | ME-01, ME-02 | `models/*.joblib`, `model_metadata.json`, `new_product_evaluations` | S09 | AC-11, UAT-09 | **VERIFIED** | `test_flow_b.py` (new-product validation/OOS/persistence/missing price), `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_saved_flow_b_results_access_rbac`; E2E S09 CAT execute + MKT view-only |
| BO-04 | BR-11 | BP-05 | UC09 | M07 | F11a/b | WI-01, DV-02 | `models/*.joblib`, `what_if_scenarios` | S10 | AC-08, UAT-10 | **VERIFIED** | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, `test_what_if_price_change_recomputes_discount_and_deep_discount`, `test_cp15_what_if_errors_stay_in_s10_and_do_not_persist`; E2E S10 |
| BO-05 | BR-12 | BP-08 | UC12–UC14 | M10 | F00a/b, F16–F18 | VC-01, RBAC-01 | `data_runs`, `users`, `audit_logs`, `model_artifact_versions` | S13, S14 | AC-09, AC-14, UAT-07/08 | **VERIFIED** | `test_admin_api.py` (12 tests: data-runs, users, staging/validate/import/rollback, audit, RBAC), `test_ac09_model_load_failure_503_flow_a_still_200`; E2E S13/S14 |
| — | BR-01 | — | UC01 | M10 | F00a | RBAC-01 | `users` | S14 | AC-14 | **VERIFIED** | `test_health_and_auth_required`, `test_tampered_expired_and_foreign_tokens_rejected`, `test_inactive_user_token_rejected`; E2E S14 login/logout 3 vai trò |
| — | BR-02 | — | — | M10 | F18a | EX-01 | `model_artifact_versions` | S13 | — | **VERIFIED** | `test_admin_system_status_and_data_runs` (READY + thresholds), E2E S13 hiển thị V3.1.0 READY + EX-01 |

> Toàn bộ 14 Use Case (`UC01`–`UC14`) đã được phủ qua các dòng trên (UC01→S14/auth; UC02→S01/S02/S03; UC03→S04; UC04→S05; UC05/06→S06; UC07→S09; UC08→S07/S08; UC09→S10; UC10→S11; UC11→S12; UC12→S13 data version; UC13→S13 system/log; UC14→S13 users).

## 2. Acceptance Criteria (`AC-01` → `AC-14`)

| AC | Nội dung | Test / xác nhận V1.1 | Trạng thái |
| --- | --- | --- | --- |
| AC-01 | SKU 223600010 → R_044 Nhóm 1 "Ưu tiên xem xét", CANDIDATE, FEASIBLE, cờ NEEDS_MANAGER_CONFIRMATION | `test_engine_golden.py::test_golden_senka_223600010_r044_group1`; E2E S07/S03 | **PASS** |
| AC-02 | SKU 422217969 → R_043 Nhóm 1 + R_044 Nhóm 2 CONDITIONAL (thiếu Market_Price) | `test_engine_golden.py::test_golden_torriden_422217969_collect_r043_and_r044`; E2E S07 | **PASS** |
| AC-03 | SKU đủ antecedent → MATCHED | `test_engine_golden.py::test_ac03_matched_and_ac04_reference_only` | **PASS** |
| AC-04 | EXPLORATORY / DIRECTION_FLIP_ON_TEST → REFERENCE_ONLY (Nhóm 3) | `test_engine_golden.py::test_ac03_matched_and_ac04_reference_only` | **PASS** |
| AC-05 | KPI Dashboard 6953/5494/1459/1372/1734/1076/55 + 36/55 + P50/P75 | `test_dss_v1.py::test_cp21_dashboard_real_kpis`, Compose smoke 29/29, E2E S01 | **PASS** |
| AC-06 | Shortlist chặn OOS (CP-26); khóa sửa SKU sau SHARED (SH-01) | `test_cp26_blocks_out_of_stock_in_shortlist`, `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26` | **PASS** |
| AC-07 | 20 SKU C3 IN_STOCK không bị chặn cứng (C3 chỉ là mô tả) | `test_engine_golden.py::test_ac07_c3_in_stock_not_blocked`, `test_golden_oos_422447916_blocked_but_cluster_and_score_visible` | **PASS** |
| AC-08 | What-if baseline/scenario cùng model/pipeline + delta score/cluster/rule | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, `test_what_if_price_change_recomputes_discount_and_deep_discount`; E2E S10 | **PASS** |
| AC-09 | Lỗi load `.joblib` → 503 + UNAVAILABLE, không refit, Luồng A vẫn 200 | `test_flow_b.py::test_ac09_model_load_failure_503_flow_a_still_200` | **PASS** |
| AC-10 | Decision bất biến kèm run/model/score_source/evidence | `test_ac10_decision_immutable_evidence_and_filters`, `test_decision_record_filter_shortlist_id` | **PASS** |
| AC-11 | SP mới `Is_Best_Seller=NULL` đi trọn luồng, `LIVE_INFERENCE` | `test_new_product_live_inference_persists_and_returns_options`, `test_new_product_missing_market_price_keeps_null_and_flags_needs_data`, E2E S09 | **PASS** |
| AC-12 | Không có luật phù hợp → thông báo rỗng lịch sự, không ép đề xuất | `test_engine_golden.py::test_ac12_empty_options_message_and_unit_helpers` + component `OptionGroups` render `empty_message` | **PASS** |
| AC-13 | JOIN `2_preprocessing` ↔ `3_final_data_2` giữ 34.765 dòng strategy grain | Baseline data audit (`reference/` + `docs/06`); không sửa dữ liệu gốc | **VERIFIED (data audit)** |
| AC-14 | RBAC backend trả 401/403 đúng vai trò + object-level | `test_health_and_auth_required`, `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_new_product_rbac`, `test_saved_flow_b_results_access_rbac`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`, `test_cp34_rbac_blocks_mkt_creating_shortlist`, `test_engine_evaluate_rbac_and_unknown_sku`, `test_admin_endpoints_forbidden_for_non_admin`, `test_reports_export_csv_bom_ex01_filters_and_rbac`, `test_shortlist_object_level_access`; E2E ẩn/hiện menu + nút theo vai trò | **PASS** |

## 3. Rà soát Change Proposals (`CP-01` → `CP-38`)

| CP | Nội dung (rút gọn) | Kết quả triển khai V1.1 | Trạng thái V1.1 | Bằng chứng |
| --- | --- | --- | --- | --- |
| CP-01 | Chuẩn hóa trạng thái luật Apriori — tách 3 chiều độc lập | `dss_engine.py` trả 3 chiều `Rule_Match_Status` / `Rule_Quality` / `TEST_Validation_Status`; `apriori_rules.scope` lưu scope gốc | **VERIFIED** | `test_engine_golden.py` (golden + scope), `test_rules_endpoint_filters_and_rbac`, E2E S03/S05/S07 |
| CP-02 | Không tự động refit khi model lỗi — khóa Luồng B 503, giữ Luồng A | `ml_inference.py` không refit; load/predict lỗi → `503` + `UNAVAILABLE` + audit | **VERIFIED** | `test_ac09_model_load_failure_503_flow_a_still_200` |
| CP-03 | Chuẩn hóa `Score_Source` What-if — baseline/scenario cùng pipeline | Baseline `LIVE_INFERENCE`, Scenario `SCENARIO`, cùng `InferencePreprocessor` + model version | **VERIFIED** | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, `test_what_if_price_change_recomputes_discount_and_deep_discount`; E2E S10 |
| CP-04 | Không chặn cứng theo Cluster C3 — phân tách Hard/Soft/Segment/Warning | C3 IN_STOCK không bị chặn; OOS 422447916 bị BLOCKED vì hết hàng, không vì C3 | **VERIFIED** | `test_ac07_c3_in_stock_not_blocked`, `test_golden_oos_422447916_blocked_but_cluster_and_score_visible` |
| CP-05 | Tách NV6 thành NV6/NV7/NV8 — 8 nghiệp vụ `BP-01..BP-08` | Tài liệu `docs/03` chốt 8 BP; RTM §7 map đủ 8 BP | **DOCUMENTED** | `docs/03_Business_Processes.md`, `REQUIREMENTS_TRACEABILITY.md §7` |
| CP-06 | Quản lý khóa `(Run_ID, Model_Version)` — không JOIN chỉ bằng SKU | Models/migrations có `run_id`, `model_version`; snapshot pin theo bản ghi; `Decision_Record` lưu version gốc | **VERIFIED** | `backend/app/db/models.py`, migration `0001/0002`, `test_ac10_decision_immutable_evidence_and_filters`, `test_shortlist_full_lifecycle_and_lock_after_shared` |
| CP-07 | Làm rõ FEASIBLE & REFERENCE_ONLY — cờ `NEEDS_MANAGER_CONFIRMATION` | Engine gắn cảnh báo cho nhóm 1; UI hiển thị "Cần xác nhận ngân sách" | **VERIFIED** | `test_engine_golden.py` (golden), E2E S03/S05/S07 |
| CP-08 | Tách Decision Table theo 5 Objective — chỉ gọi đúng mô hình cần thiết | `dss_engine.py` xử lý 5 objective theo `docs/04 §4`; Flow A/B gọi engine chung | **VERIFIED** | `test_engine_golden.py`, `test_flow_b.py`, `docs/04 §4` |
| CP-09 | Bổ sung ngoại lệ & `COLLECT` — tránh bỏ sót R_044 ở 422217969 | `COLLECT` gom tất cả phương án hợp lệ, không dừng ở match đầu tiên | **VERIFIED** | `test_golden_torriden_422217969_collect_r043_and_r044` |
| CP-10 | Chuẩn hóa Product Eligibility — IN_STOCK / OUT_OF_STOCK / UNKNOWN | `PE-01` chặn đẩy bán với OOS; `Shortlist` chặn OOS (CP-26) | **VERIFIED** | `test_golden_oos_422447916_blocked_but_cluster_and_score_visible`, `test_cp26_blocks_out_of_stock_in_shortlist`, `test_new_product_out_of_stock_blocks_all_options` |
| CP-11 | Phân 4 nhóm trước khi xếp hạng — không trọng số tùy ý | Thứ tự `BLOCKED → REFERENCE_ONLY → NEEDS_DATA → PRIORITY`; `RK-01` deterministic không trọng số | **VERIFIED** | `test_engine_golden.py`, `test_rk01_rank_within_group_is_deterministic`, E2E S03/S05 |
| CP-12 | Cấu trúc phân cấp Recommendation Output — 4 thực thể logic | Bảng `decision_records`, `decision_results`, `recommendation_alternatives`, `rule_evidence` + quan hệ | **VERIFIED** | migration `0001/0002`, `models.py`, `test_shortlist_decision.py` |
| CP-13 | Chuẩn hóa grain & cardinality JOIN — 1:5 strategy grain 34.765 dòng | Baseline data audit xác nhận 34.765 dòng; hệ thống không JOIN chỉ bằng SKU; dữ liệu gốc giữ nguyên | **VERIFIED (data audit)** | `docs/06_Data_Specification.md`, `reference/` (không sửa) |
| CP-14 | Hoàn thiện Swimlane ngoại lệ — lỗi, SP mới & What-if độc lập | `docs/03 §3.3`; Flow B tách S09/S10, lỗi S10 không điều hướng S09; 401/403/503/400/409 đúng | **VERIFIED** | `test_flow_b.py` (CP-15, AC-08/09), `test_security.py`, E2E S09/S10 |
| CP-15 | Tách ngoại lệ What-if & Category độc lập — không đẩy lỗi What-if về form SP mới | Lỗi S10 trả `400` nêu `[S10]`, không lưu scenario, không điều hướng S09 | **VERIFIED** | `test_what_if_price_change_recomputes_discount_and_deep_discount`, `test_cp15_what_if_errors_stay_in_s10_and_do_not_persist`, E2E S10 |
| CP-16 | Bổ sung `Shortlist` & `Shortlist_Item` — vòng đời 6 trạng thái | `collaboration.py` + bảng `shortlists`/`shortlist_items`; 6 trạng thái, transition RBAC | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`; E2E S06 |
| CP-17 | Chuẩn hóa UML Use Case PlantUML | Bị thay thế bởi CP-25 | **SUPERSEDED (CP-25)** | `docs/02`, `docs/12` |
| CP-18 | Phân rã FR 15 nhóm trên 10 module — 28 mã FR (`F00a–F18b`) | Code/API/UI map đủ 10 module & 28 function; bảng §4–§5 dưới | **VERIFIED** | RTM §4, §5; `docs/02` |
| CP-19 | Đưa Auth/Shortlist/History cơ bản vào P0 | Auth JWT + login `is_active`, Shortlist, Decision history, Reports có test + UI | **VERIFIED** | `test_security.py`, `test_shortlist_decision.py`, `test_flow_b.py`, E2E S06/S11/S12/S14 |
| CP-20 | Thứ tự phân nhóm `BLOCKED→REF→NEEDS_DATA→PRIO` | `dss_engine.py` áp đúng thứ tự; nhãn UI `BLOCKED→REFERENCE_ONLY→NEEDS_DATA→PRIORITY` | **VERIFIED** | `test_engine_golden.py`, E2E S03/S05/S07 |
| CP-21 | Kiểm chứng KPI Dashboard — tách 1.734 High vs 1.076 Tiềm năng ưu tiên | `/dashboard/summary` trả đủ KPI: 6953/5494/1459/1372/1734/1076/55/36 + 36/55 | **VERIFIED** | `test_cp21_dashboard_real_kpis`, Compose smoke, E2E S01 |
| CP-22 | Chuẩn hóa lưu 0–1, hiển thị 0–100, tooltip P50/P75 | DB/API lưu 0–1; UI nhân 100 + tooltip P50=19.35/P75=36.17; ngưỡng 0.1935/0.3617 | **VERIFIED** | `test_admin_api.py` thresholds, E2E S02/S03 |
| CP-23 | Đổi tên Nhóm 1 "Ưu tiên xem xét" | `GROUP_LABELS.PRIORITY = "Ưu tiên xem xét"` + badge "Cần xác nhận ngân sách" | **VERIFIED** | `test_engine_golden.py`, Compose smoke, E2E S03/S05 |
| CP-24 | Trả kết quả đúng Actor/Workspace | V1.1: S09 chỉ CAT thực thi; S10 chỉ MKT; kết quả lưu cho CAT/MKT xem; ADMIN không vào Flow B; RBAC backend 401/403 | **VERIFIED** | `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_new_product_rbac`, `test_saved_flow_b_results_access_rbac`, E2E S09/S10 |
| CP-25 | Bỏ `<<extend>>` sai & UC15 nội bộ — 14 Use Case thuần nghiệp vụ | `docs/02` chốt `UC01–UC14`; RTM map đủ 14 UC | **DOCUMENTED** | `docs/02`, RTM §1 |
| CP-26 | Sửa kịch bản Demo Shortlist IN_STOCK — tách SKU OOS | API chặn OOS vào Shortlist (`400` kèm SKU); SKU 422447916 tra cứu riêng BLOCKED | **VERIFIED** | `test_cp26_blocks_out_of_stock_in_shortlist`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`, E2E S02/S03/S06 |
| CP-27 | Hoàn thiện `Shortlist_Item` & Comments — khóa sửa SKU sau SHARED | Bảng `shortlist_items.item_status`, `shortlist_comments`; khóa add/remove sau SHARED; comments append-only | **VERIFIED** | migration `0001/0002`, `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26` |
| CP-28 | Wireframe chi tiết S01–S14 & UI Matrix | 14 màn hình React + Tailwind v4 + ECharts; E2E 101/101 PASS | **VERIFIED** | `frontend/src/`, `backend/e2e_ui_smoke_result.txt`, RTM §6 |
| CP-29 | Referential Integrity & Composite FK (Alembic) | Migration `0001_cp29_36_hardening`: composite FK, check constraint, unique index; schema parity fresh vs nâng cấp | **VERIFIED** | `0001_cp29_36_hardening.py`, `0003_v11_schema_sync.py`, `test_admin_api.py`, Task 05 migration tests |
| CP-30 | Tách Q80/P50/P75 theo phiên bản — không để Q80 ở `categories` | Bảng `category_version_thresholds` (7 category) + `model_artifact_versions`; drop `categories.q80_threshold` | **VERIFIED** | `0001/0002`, `test_admin_system_status_and_data_runs` (thresholds 0.1935/0.3617) |
| CP-31 | Active Version Integrity — bỏ dư thừa `status` vs `is_active` | Unique index ACTIVE cho `sku_predictions`; `data_runs.status` single ACTIVE + test import/rollback | **VERIFIED** | migration `0001/0002`, `test_data_version_atomic_import_activates_new_run`, `test_data_version_stage_validate_rollback_without_changing_history` |
| CP-32 | New Product Input Persistence — bảng lưu input & feature SP mới | `new_product_evaluations`, `what_if_scenarios`; lưu input/feature/output + score_source | **VERIFIED** | `test_new_product_live_inference_persists_and_returns_options`, `test_ac08_...`, `test_saved_flow_b_results_access_rbac` |
| CP-33 | Decision Record Integrity — `selected_alt` thuộc đúng `result_id` | Bảng `decision_results`, `recommendation_alternatives`, `rule_evidence`; validate objective/option_group/rule/evidence | **VERIFIED** | migration `0001`, `test_ac10_decision_immutable_evidence_and_filters` |
| CP-34 | Historical Version Handling / RBAC Shortlist — shortlist cũ giữ version gốc; chặn MKT tạo Shortlist | Snapshot `run_id`/`model_version`/`score_source` trên Shortlist/Decision; `POST /shortlists` chỉ CAT; V1.1 siết thêm RBAC Flow B (S09 CAT, S10 MKT) | **VERIFIED** | `test_cp34_rbac_blocks_mkt_creating_shortlist`, `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_ac10_...`, `test_flow_b_rbac_matrix_cat_mkt_admin` |
| CP-35 | Optimistic Locking & Complete API Spec — cột `version` trả 409; Swagger/OpenAPI | `expected_version` sai → `409`; routes chuẩn + alias; `/openapi.json` sống | **VERIFIED** | `test_shortlist_draft_crud_rbac_object_level_and_cp26`, `test_health_openapi_and_auth_basics` |
| CP-36 | Enum & State Transition SQL Constraints | CheckConstraint enum/state trong migration `0001`; schema parity | **VERIFIED** | `0001_cp29_36_hardening.py`, migration tests, `test_shortlist_decision.py`, `test_flow_b.py`, `test_admin_api.py` |
| CP-37 | Live Inference Verification — chạy `verify_inference.py` trên Windows | `verify_inference.py` portable PASS exit 0: TEST n=1397 max_abs_diff 0.00005 bad=0; T1/T2 bad=0/6953; golden khớp | **VERIFIED / PASS** | `backend/verify_inference_result.txt` |
| CP-38 | Complete Technical Deliverables | Code + 14 docs + 8 quản lý + 79 pytest + E2E 101/101 + Docker/Compose + scripts + README + ZIP V1.1; clean-install cô lập từ ZIP trên DB sạch PASS (sau khi sửa DEF-018) | **DONE** | `TEST_STATUS.md`, `backend/*_result.txt`, `D:\hasaki_dss_db_backup\clean_install_V1.1.log`, `HASAKI_DSS_FINAL_V1.1.zip` |

## 4. Đối chiếu 10 Module (`M01` → `M10`)

| Module | Tên | Functions | Screens | Backend / Frontend | Trạng thái V1.1 | Bằng chứng |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | Dashboard | F01a, F01b | S01 | `/api/v1/dashboard/summary`; `App.tsx` dashboard + ECharts | **VERIFIED** | `test_cp21_dashboard_real_kpis`, E2E S01 |
| M02 | Product Management (Tra cứu) | F02, F03 | S02, S03 | `/api/v1/products`, `/api/v1/products/{id|sku}`; `CatalogAndClustersPanel.tsx` | **VERIFIED** | `test_products_catalog_filters_and_detail`, E2E S02/S03 |
| M03 | Segmentation Analysis | F04a, F04b | S04 | `/api/v1/clusters/summary`, `/clusters/detail`; `CatalogAndClustersPanel.tsx` | **VERIFIED** | `test_clusters_summary_and_detail_are_identical`, E2E S04 |
| M04 | Potential SKU Discovery | F05 | S05 | `/api/v1/products?only_priority_potential=true`; danh sách + drawer gợi ý | **VERIFIED** | `test_products_catalog_filters_and_detail`, E2E S05 |
| M05 | Promotion Intelligence | F07, F08 | S07, S08 | `/api/v1/rules`, `/api/v1/engine/evaluate/{product_id|sku}`; `PromoAnalysisPanel.tsx` | **VERIFIED** | `test_rules_endpoint_filters_and_rbac`, `test_engine_golden.py`, E2E S07/S08 |
| M06 | New Product Evaluation | F09, F10 | S09 | `POST/GET /api/v1/inference/new-product*`; `FlowBPanel.tsx` (CAT execute, MKT view-only) | **VERIFIED** | `test_flow_b.py`, `test_security.py` RBAC, E2E S09 |
| M07 | What-if Simulator | F11a, F11b | S10 | `POST/GET /api/v1/inference/what-if*`; `FlowBPanel.tsx` | **VERIFIED** | `test_flow_b.py` (What-if), E2E S10 |
| M08 | Decision Workspace | F06a–d, F12, F13 | S06, S11 | `/api/v1/shortlists*`, `/api/v1/decisions*`; `ShortlistPanel.tsx` | **VERIFIED** | `test_shortlist_decision.py`, E2E S06/S11 |
| M09 | Reports & Decision History | F14a/b, F15 | S12 | `/api/v1/decisions`, `/api/v1/reports/decisions/export`, legacy `.csv`; `ReportsPanel.tsx` | **VERIFIED** | `test_reports_export_csv_bom_ex01_filters_and_rbac`, `test_decision_record_filter_shortlist_id`, E2E S12 |
| M10 | System Administration | F00a/b, F16–F18b | S13, S14 | `/api/v1/auth/*`, `/api/v1/admin/*`; `AdminAndReportsPanel.tsx`, `App.tsx` login | **VERIFIED** | `test_admin_api.py`, `test_security.py`, E2E S13/S14 |

## 5. Đối chiếu 28 Function (`F00a` → `F18b`)

| Func ID | Module | Chức năng | Screen | RBAC (CAT / MKT / ADMIN) | Trạng thái V1.1 | Bằng chứng |
| --- | --- | --- | --- | --- | --- | --- |
| F00a | M10 | Đăng nhập / Đăng xuất | S14 | Execute / Execute / Execute | **VERIFIED** | `test_health_and_auth_required`, `test_tampered_expired_and_foreign_tokens_rejected`, E2E S14 3 vai trò |
| F00b | M10 | Phân quyền RBAC backend | All | Enforced / Enforced / Enforced | **VERIFIED** | `test_admin_endpoints_forbidden_for_non_admin`, `test_engine_evaluate_rbac_and_unknown_sku`, `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_shortlist_object_level_access` |
| F01a | M01 | KPI tổng quan Dashboard | S01 | View / View / View | **VERIFIED** | `test_cp21_dashboard_real_kpis`, E2E S01 |
| F01b | M01 | Biểu đồ ngành & trạng thái model | S01 | View / View / View | **VERIFIED** | E2E S01 ECharts canvas + READY + C156/C103 |
| F02 | M02 | Tìm kiếm & lọc đa chiều SKU | S02 | View / View / View | **VERIFIED** | `test_products_catalog_filters_and_detail`, E2E S02 |
| F03 | M02 | Xem hồ sơ chi tiết SKU | S03 | View / View / View | **VERIFIED** | `test_products_catalog_filters_and_detail`, E2E S03 |
| F04a | M03 | Hồ sơ 5 cụm Tier 1 | S04 | View / View / View | **VERIFIED** | `test_clusters_summary_and_detail_are_identical`, E2E S04 |
| F04b | M03 | Khoan sâu 14 cụm con Tier 2 | S04 | View / View / View | **VERIFIED** | `test_clusters_summary_and_detail_are_identical`, E2E S04 |
| F05 | M04 | Khám phá & xếp hạng SKU tiềm năng | S05 | Execute, View / View / — | **VERIFIED** | `/products?only_priority_potential=true` (1076), E2E S05 (CAT) & MKT ẩn S05 |
| F06a | M08 | Tạo/sửa/xóa Shortlist DRAFT | S06 | Create, Edit, Delete (owner) / — (403) / — | **VERIFIED** | `test_shortlist_draft_crud_rbac_object_level_and_cp26`, `test_cp34_rbac_blocks_mkt_creating_shortlist` |
| F06b | M08 | Chia sẻ & Tiếp nhận Shortlist | S06 | Share (owner) / Accept (assignee) / — | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared`, E2E S06 |
| F06c | M08 | Yêu cầu & phản hồi NEEDS_INFO | S06, S11 | Reply / Request, Reply / — | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared` (comment thread), E2E S06 |
| F06d | M08 | Lưu trữ Shortlist ARCHIVED | S06 | Archive / Archive / — | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared` (ARCHIVED), E2E S06 |
| F07 | M05 | Thư viện 55 luật Apriori | S08 | View / View / — | **VERIFIED** | `test_rules_endpoint_filters_and_rbac`, E2E S08 |
| F08 | M05 | Đối chiếu động 3 chiều luật | S07, S11 | View / Execute, View / — | **VERIFIED** | `test_engine_golden.py`, E2E S07 + S11 |
| F09 | M06 | Form nhập & validate SP mới | S09 | Execute, Create / View / — (V1.1: POST chỉ CAT) | **VERIFIED** | `test_new_product_validation_errors`, `test_new_product_rbac`, `test_flow_b_rbac_matrix_cat_mkt_admin`, E2E S09 |
| F10 | M06 | Suy luận SP mới & sinh đề xuất | S09, S11 | Execute, Create / View / — | **VERIFIED** | `test_new_product_live_inference_persists_and_returns_options`, `test_saved_flow_b_results_access_rbac`, E2E S09 |
| F11a | M07 | Tạo Baseline/Scenario What-if | S10 | View / Execute / — | **VERIFIED** | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, E2E S10 |
| F11b | M07 | So sánh Delta điểm/cụm/luật | S10 | View / Execute / — | **VERIFIED** | `test_cp15_what_if_errors_stay_in_s10_and_do_not_persist`, E2E S10 (Delta Score/Cluster/Rule Change) |
| F12 | M08 | So sánh 4 nhóm phương án CP-20 | S11 | View, Save / View, Save / No Edit | **VERIFIED** | `test_engine_golden.py`, `test_ac10_...`, E2E S11 |
| F13 | M08 | Lưu Decision_Record | S11 | View, Save / View, Save / No Edit | **VERIFIED** | `test_ac10_decision_immutable_evidence_and_filters`, E2E S11 |
| F14a | M09 | Xem lịch sử quyết định cơ bản | S12 | View / View / View (read-only) | **VERIFIED** | `test_decision_record_filter_shortlist_id`, E2E S12 |
| F14b | M09 | Bộ lọc lịch sử nâng cao | S12 | View / View / View (read-only) | **VERIFIED** | `test_decision_record_filter_shortlist_id` (date/actor/category/status/shortlist), E2E S12 |
| F15 | M09 | Xuất báo cáo CSV/Excel/PDF (CSV bắt buộc) | S12 | Export / Export / — | **VERIFIED** (CSV; Excel/PDF tùy chọn theo docs 02) | `test_reports_export_csv_bom_ex01_filters_and_rbac`, E2E S12 CAT/MKT export + ADMIN không nút xuất |
| F16 | M10 | Nạp/validate/kích hoạt Version | S13 | — (403) / — (403) / Manage, Activate | **VERIFIED** | `test_data_version_stage_validate_rollback_without_changing_history`, `test_data_version_atomic_import_activates_new_run`, `test_data_version_import_rejects_mismatch_checksum_and_missing_model` |
| F17 | M10 | CRUD tài khoản & phân quyền | S13 | — (403) / — (403) / Manage | **VERIFIED** | `test_admin_users_crud_toggle_and_audit`, `test_admin_delete_user_hard_vs_soft_delete_preserves_history`, E2E S13 tab Người dùng |
| F18a | M10 | Xem trạng thái khả dụng model | S13 | View (status) / View (status) / View (full) | **VERIFIED** | `test_admin_system_status_and_data_runs` (READY/UNAVAILABLE), E2E S13 V3.1.0 READY |
| F18b | M10 | Nhật ký lỗi hệ thống / Audit Log | S13 | — / — / View (full) | **VERIFIED** (audit log; stack trace chi tiết ngoài AC) | `test_admin_users_crud_toggle_and_audit`, E2E S13 tab Audit Log |

## 6. Đối chiếu 14 Màn hình (`S01` → `S14`)

| Screen | Tên màn hình | Actor / Workspace | Functions | Trạng thái V1.1 | Bằng chứng E2E (Chrome CDP 101/101) |
| --- | --- | --- | --- | --- | --- |
| S01 | Tổng quan điều hành | CAT, MKT, ADM — dùng chung | F01a/b | **VERIFIED** | KPI 6953/5494/1372/1734/1076/36/55, READY, C156 n=13/C103 n=29, ECharts, EX-01 |
| S02 | Tra cứu sản phẩm | CAT, MKT — dùng chung | F02 | **VERIFIED** | Tìm SKU 223600010, lọc, mở drawer S03 |
| S03 | Chi tiết sản phẩm (Drawer) | CAT, MKT — dùng chung | F03 | **VERIFIED** | Snapshot, dữ liệu NULL minh bạch, CP-23 "Ưu tiên xem xét", EX-01 |
| S04 | Phân tích phân khúc | CAT, MKT — Category | F04a/b | **VERIFIED** | 5 cụm T1 + 14 cụm con, badge C156/C103 |
| S05 | Khám phá SKU tiềm năng | CAT (+ MKT View API) — Category | F05 | **VERIFIED** | Danh sách ≥3 dòng, drawer gợi ý KM, CP-20; MKT ẩn S05 |
| S06 | Quản lý Shortlist | CAT, MKT — dùng chung | F06a–d | **VERIFIED** | Tạo/chia sẻ/tiếp nhận/review/comment/ARCHIVED; khóa sau SHARED; MKT không có nút tạo |
| S07 | Phân tích khuyến mãi | MKT — Marketing | F08 | **VERIFIED** | Chạy COLLECT trả 4 nhóm CP-20 |
| S08 | Thư viện luật Apriori | MKT — Marketing (tab S07) | F07 | **VERIFIED** | 55 luật, nhãn ổn định TEST, lọc scope/tier/validation |
| S09 | Đánh giá sản phẩm mới | CAT execute; MKT view-only — Category | F09, F10 | **VERIFIED** | CAT chạy thật → LIVE_INFERENCE, Is_Best_Seller=NULL, EX-01; MKT chỉ xem, nút bị khóa |
| S10 | What-if Simulator | MKT — Marketing | F11a/b | **VERIFIED** | Baseline LIVE_INFERENCE vs SCENARIO + Rule Change/Delta |
| S11 | Decision Workspace | CAT, MKT — dùng chung | F12, F13 | **VERIFIED** | 4 nhóm phương án, lưu Decision_Record (bất biến), EX-01 |
| S12 | Lịch sử & Báo cáo | CAT, MKT export; ADM read-only | F14a/b, F15 | **VERIFIED** | Bộ lọc, xuất CSV (CAT/MKT); ADMIN chỉ đọc, không nút xuất |
| S13 | Quản trị hệ thống (3 tab) | ADM — Admin | F16–F18 | **VERIFIED** | Tab Dữ liệu & Model (run ACTIVE, V3.1.0 READY, EX-01), Người dùng, Audit Log |
| S14 | Đăng nhập | All | F00a | **VERIFIED** | Login 3 vai trò, EX-01, logout, lỗi đăng nhập |

## 7. Đối chiếu 8 Nghiệp vụ (`BP-01` → `BP-08`)

| BP | Tên nghiệp vụ | Actor | Code / API / UI | Trạng thái V1.1 | Bằng chứng |
| --- | --- | --- | --- | --- | --- |
| BP-01 | Phân tích danh mục & phân khúc | CAT (phối hợp MKT) | Dashboard S01, Catalog S02–S03, Clusters S04; `/dashboard/summary`, `/products`, `/clusters/*` | **VERIFIED** | `test_admin_api.py`, E2E S01–S04 |
| BP-02 | Khám phá SKU tiềm năng | CAT | S05; `/products?only_priority_potential=true` và filter `cluster_t1`/`is_best_seller` | **VERIFIED** | E2E S05, `test_products_catalog_filters_and_detail` |
| BP-03 | Phối hợp Shortlist & Khuyến mãi | CAT ↔ MKT | S06/S07/S08/S11; `/shortlists*`, `/rules`, `/engine/evaluate` | **VERIFIED** | `test_shortlist_decision.py`, `test_engine_golden.py`, E2E S06/S07/S08/S11 |
| BP-04 | Đánh giá sản phẩm mới (Luồng B) | CAT | S09; `POST/GET /inference/new-product*`; `ml_inference.py` 4 artifacts | **VERIFIED** | `test_flow_b.py`, `test_security.py`, `verify_inference.py`, E2E S09 |
| BP-05 | Mô phỏng kịch bản What-if (Luồng B) | MKT | S10; `POST/GET /inference/what-if*`; baseline `LIVE_INFERENCE` vs scenario `SCENARIO` | **VERIFIED** | `test_flow_b.py` (AC-08/CP-15), E2E S10 |
| BP-06 | Lưu & Quản lý lịch sử quyết định | CAT, MKT | S11/S12; `/decisions` immutable + filter; ADMIN read-only | **VERIFIED** | `test_shortlist_decision.py`, E2E S11/S12 |
| BP-07 | Báo cáo & Xuất kết quả phân tích | CAT, MKT | S12; `/reports/decisions/export` + legacy `/reports/decisions.csv` (UTF-8 BOM + EX-01) | **VERIFIED** | `test_reports_export_csv_bom_ex01_filters_and_rbac`, E2E S12 |
| BP-08 | Quản trị dữ liệu & phiên bản model | ADM | S13; `/admin/data-runs`, `/admin/data-versions/import`, `/admin/system-status`, `/admin/audit-logs` | **VERIFIED** | `test_admin_api.py` (import/staging/rollback/audit), Compose smoke, E2E S13 |

## 8. Đối chiếu 17 Business Rules (`DV-01` → `RBAC-01`)

| Rule ID | Tên / nội dung | Hiện thực V1.1 | Trạng thái | Bằng chứng |
| --- | --- | --- | --- | --- |
| DV-01 | Kiểm tra giá hợp lệ (`Sale_Price > 0`; nếu có `Market_Price` thì `>= Sale_Price`) | Validate S09/S10; lỗi `400` theo `[S09]`/`[S10]` | **VERIFIED** | `test_new_product_validation_errors`, `test_flow_b.py` (CP-15 params), `test_what_if_price_change_recomputes_discount_and_deep_discount` |
| DV-02 | Tính lại biến phụ thuộc (`Log_Sale_Price`, `Discount_Percent`, `Deep_Discount_30pct`; giữ NULL nếu thiếu) | `InferencePreprocessor`/`ml_inference.py`; không điền 0 cho thiếu | **VERIFIED** | `test_new_product_missing_market_price_keeps_null_and_flags_needs_data`, `test_what_if_price_change_recomputes_discount_and_deep_discount`, `verify_inference.py` |
| VC-01 | Khóa đồng bộ phiên bản (`Run_ID` & `Model_Version` khớp) | Validate import manifest/checksum; giữ ACTIVE cũ khi lỗi | **VERIFIED** | `test_data_version_import_rejects_mismatch_checksum_and_missing_model`, `test_data_version_stage_validate_rollback_without_changing_history` |
| ME-01 | Phạm vi 7 ngành Luồng B (`C4,C23,C96,C12,C103,C2049,C156`) | Validate category_code trong S09/S10; ngoài phạm vi `400`/`NOT_ELIGIBLE` | **VERIFIED** | `test_new_product_validation_errors` (category), `test_flow_b.py` |
| ME-02 | Không tự động refit khi lỗi model | Lỗi load/predict → `503` + `UNAVAILABLE`, không refit; Luồng A vẫn 200 | **VERIFIED** | `test_ac09_model_load_failure_503_flow_a_still_200`, `test_security.py` production config |
| PE-01 | Tồn kho theo mục tiêu — OOS chặn đẩy bán, không chặn xem phân khúc/điểm/luật | OOS → `BLOCKED`; CP-26 chặn vào Shortlist; vẫn xem S03/S04 | **VERIFIED** | `test_golden_oos_422447916_blocked_but_cluster_and_score_visible`, `test_cp26_blocks_out_of_stock_in_shortlist`, `test_new_product_out_of_stock_blocks_all_options` |
| SG-01 | Không chặn cứng theo Cluster — C3 chỉ mô tả | `dss_engine.py` không loại C3; 20 SKU C3 IN_STOCK vẫn xử lý | **VERIFIED** | `test_ac07_c3_in_stock_not_blocked` |
| SS-01 | Phân mức tương đồng OOF (`P50=0.1935`, `P75=0.3617`) | `High/Medium/Low/UNSCORED`; UI 0–100; thresholds trong DB versioned | **VERIFIED** | `test_admin_api.py` thresholds, `test_engine_golden.py`, E2E S02/S03 |
| PM-01 | Tách 3 chiều đánh giá luật (`Rule_Match_Status`, `Rule_Quality`, `TEST_Validation_Status`) | `dss_engine.py` trả độc lập 3 chiều; filter `/rules` | **VERIFIED** | `test_engine_golden.py`, `test_rules_endpoint_filters_and_rbac` |
| PC-01 | Thiếu giá gốc & chiến lược `Deep_Discount_30pct` → `CONDITIONAL` (`NEEDS_DATA`) | `dss_engine.py` kiểm tra `Market_Price_Num=NULL` → Nhóm 2 | **VERIFIED** | `test_golden_torriden_422217969_collect_r043_and_r044`, `test_new_product_missing_market_price_keeps_null_and_flags_needs_data` |
| RC-01 | Cơ chế `COLLECT` & thứ tự nhóm `BLOCKED → REFERENCE_ONLY → NEEDS_DATA → PRIORITY` | `dss_engine.py` gom tất cả phương án + precedence CP-20 | **VERIFIED** | `test_engine_golden.py`, E2E S03/S05/S07 |
| RK-01 | Xếp hạng không trọng số trong nhóm | Sort deterministic: category rule → ALL_TRAIN → STABLE_ON_TEST → ít điều kiện đổi → Lift → Confidence | **VERIFIED** | `test_rk01_rank_within_group_is_deterministic` |
| EX-01 | Cảnh báo khoa học bắt buộc mọi màn hình/báo cáo | Backend trả `disclaimer`; frontend banner toàn cục + CSV header/footer | **VERIFIED** | `test_admin_api.py` disclaimer, `test_reports_export_csv_bom_ex01_filters_and_rbac`, E2E S01/S03/S13/S14, Compose smoke |
| SH-01 | Khóa sửa SKU gốc sau `SHARED` | `collaboration.py`: chặn add/remove khi `status != DRAFT`/sau SHARED; chỉ comment | **VERIFIED** | `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26` |
| DM-01 | Lưu bất biến quyết định kèm Run_ID/Model_Version/Score_Source/Rule_Evidence | `decision_records` immutable, snapshot version, validate evidence; `decided_by = current_user` | **VERIFIED** | `test_ac10_decision_immutable_evidence_and_filters` |
| WI-01 | Đồng nhất Pipeline What-if baseline/scenario | Cùng model version & preprocessor; baseline `LIVE_INFERENCE`, scenario `SCENARIO` | **VERIFIED** | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, `test_what_if_price_change_recomputes_discount_and_deep_discount` |
| RBAC-01 | Phân quyền backend role + object-level (`401`/`403`) | `require_roles` trên mọi API bảo vệ + object-level Shortlist; V1.1 siết Flow B S09/S10 & API đọc kết quả; token có `exp`/`sub`, user inactive bị chặn | **VERIFIED** | `test_security.py` (19 tests), `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_new_product_rbac`, `test_saved_flow_b_results_access_rbac`, `test_shortlist_object_level_access`, `test_admin_endpoints_forbidden_for_non_admin` |

## 9. UAT nghiệp vụ (`UAT-01` → `UAT-10`)

| UAT | Nội dung kiểm tra | Phủ tự động V1.1 | Kết quả tự động | Ký xác nhận người dùng |
| --- | --- | --- | --- | --- |
| UAT-01 | KPI Dashboard khớp số liệu thật | `test_cp21_dashboard_real_kpis`, Compose smoke, E2E S01 | **PASS** | NOT_EXECUTED |
| UAT-02 | COLLECT SKU 422217969 → R_043 Nhóm 1 + R_044 Nhóm 2 | `test_golden_torriden_422217969_collect_r043_and_r044`, E2E S07 | **PASS** | NOT_EXECUTED |
| UAT-03 | SKU 223600010 → R_044 Nhóm 1, gợi ý Has_Gift | `test_golden_senka_223600010_r044_group1`, E2E S07/S03 | **PASS** | NOT_EXECUTED |
| UAT-04 | SKU OOS 422447916 vẫn xem cụm/điểm, đề xuất đẩy bán BLOCKED | `test_golden_oos_422447916_blocked_but_cluster_and_score_visible`, E2E S02/S03 | **PASS** | NOT_EXECUTED |
| UAT-05 | Shortlist CAT → MKT, 6 trạng thái, khóa sửa sau SHARED | `test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`, E2E S06 | **PASS** | NOT_EXECUTED |
| UAT-06 | Lưu Decision Record ON_HOLD/REJECTED kèm Run_ID/Model_Version | `test_ac10_decision_immutable_evidence_and_filters`, E2E S11/S12 | **PASS** | NOT_EXECUTED |
| UAT-07 | Import bộ file lệch Run_ID bị chặn, ACTIVE cũ giữ nguyên | `test_data_version_import_rejects_mismatch_checksum_and_missing_model`, `test_data_version_stage_validate_rollback_without_changing_history`, E2E S13 | **PASS** | NOT_EXECUTED |
| UAT-08 | RBAC backend: MKT gọi `/shortlists` hoặc `/admin/*` → 403; V1.1 bổ sung MKT gọi S09 `POST /new-product` → 403, CAT/ADMIN gọi S10 → 403 | `test_cp34_rbac_blocks_mkt_creating_shortlist`, `test_admin_endpoints_forbidden_for_non_admin`, `test_flow_b_rbac_matrix_cat_mkt_admin`, E2E menu RBAC | **PASS** | NOT_EXECUTED |
| UAT-09 | Đánh giá SP mới Luồng B trả cụm + LIVE_INFERENCE, BS=NULL | `test_new_product_live_inference_persists_and_returns_options`, `test_saved_flow_b_results_access_rbac`, E2E S09 | **PASS** | NOT_EXECUTED |
| UAT-10 | What-if SKU 223600010 bật Has_Gift → Baseline/Scenario + Delta | `test_ac08_what_if_baseline_scenario_rule_changes_and_persistence`, `test_what_if_price_change_recomputes_discount_and_deep_discount`, E2E S10 | **PASS** | NOT_EXECUTED |

## 10. Kết luận đối chiếu V1.1

- **Change Proposals:** 38/38 đã xử lý (37 CP active `VERIFIED/DONE`, `CP-17` được thay thế bởi `CP-25` theo tài liệu nguồn).
- **Kiến trúc chức năng:** 10/10 module (`M01–M10`), 28/28 function (`F00a–F18b`), 14/14 màn hình (`S01–S14`), 8/8 nghiệp vụ (`BP-01–BP-08`), 17/17 Business Rules (`DV-01–RBAC-01`), 14/14 Acceptance Criteria (`AC-01–AC-14`), 10/10 UAT (`UAT-01–UAT-10`) đã được đối chiếu với code/API/DB/UI và phủ test thật (pytest + E2E + parity + Compose smoke + clean-install).
- **Đồng bộ tài liệu/code/API/DB/UI:** đã bổ sung migration `0000_baseline_schema`, `0003_v11_schema_sync`; schema DB nâng cấp tương đương DB dựng mới; `docs/` giữ nguyên làm nguồn chuẩn; khác biệt V1.0 (deviation RBAC Luồng B OI-11/DEF-015) đã được xử lý dứt điểm, không còn deviation.
- **Ghi chú phạm vi:** `F15` đã có xuất CSV bắt buộc (UTF-8 BOM + EX-01); Excel/PDF là tùy chọn theo `docs/02` và không thuộc AC. `F18b` có audit log đầy đủ; stack trace chi tiết ngoài AC. Không có khoảng trống mức High/Critical.
- **Trung thực UAT:** các luồng UAT-01..10 đều `PASS` ở mức tự động (API + trình duyệt thật Chrome CDP); **chữ ký xác nhận của người dùng nghiệp vụ vẫn `NOT_EXECUTED`** (theo dõi tại `OPEN_ISSUES.md` OI-12).
