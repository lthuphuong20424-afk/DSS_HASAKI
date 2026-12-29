# Kế hoạch 1.2 · 26/12/2026

- DONE · Đối chiếu bố cục C với ảnh mẫu và tích hợp đúng tệp logo.
- DONE · Dùng dữ liệu API cho bảng khuyến mãi và các biểu đồ. Chuẩn hóa thông điệp, tiền, nhãn, ngày giờ và trạng thái theo vai trò.
- DONE · Giữ nguyên dữ liệu V3.1, kiểm tra mô hình và chạy hồi quy ứng dụng, bổ sung kịch bản ba vai trò.
- DONE · Chuẩn bị trình khởi động Windows tách biệt, tài liệu chạy và ảnh giao diện.
- TODO · Thử trên máy Windows trình chiếu và nghiệm thu bởi nhóm.

---

> Từ đây là nhật ký của các phiên bản trước. Kết quả kiểm thử và đường dẫn máy cũ chỉ áp dụng cho phiên bản được ghi trong mục đó.

# IMPLEMENTATION_PLAN.md — HASAKI DSS V1.1

> Nguyên tắc: mỗi task chỉ chuyển `DONE` khi code + migration (nếu có) + test thật PASS + hồi quy PASS + cập nhật tài liệu quản lý.
> Lịch sử V1.0 (TG-01 → TG-09) giữ nguyên; V1.1 bổ sung Task 01 → Task 06 để xử lý các lỗi kiểm định độc lập của gói V1.0.

## V1.1 — Task 01 → 06 (2026-12-26)

### TASK 01 — RBAC Luồng B & API đọc kết quả đã lưu (`DONE`)
- [x] TASK 01.1 `POST /api/v1/inference/new-product` (S09): chỉ `CATEGORY_MANAGER`; `MARKETING_MANAGER` và `ADMINISTRATOR` nhận `403`.
- [x] TASK 01.2 `POST /api/v1/inference/what-if` (S10): chỉ `MARKETING_MANAGER`; `CATEGORY_MANAGER` và `ADMINISTRATOR` nhận `403`.
- [x] TASK 01.3 Bổ sung API đọc kết quả đã lưu (CAT/MKT được xem, ADMIN `403`, thiếu token `401`, kèm EX-01):
  `GET /api/v1/inference/new-product/evaluations[/{id}]`, `GET /api/v1/inference/what-if/scenarios[/{id}]`.
- [x] TASK 01.4 Cập nhật test hợp đồng `test_flow_b.py`/`test_security.py` theo `docs/05_Permission_Matrix.md`; xóa deviation cũ OI-11/DEF-015; UI MKT vẫn view-only S09.
- [x] TASK 01.5 Xác nhận: `test_flow_b_rbac_matrix_cat_mkt_admin`, `test_new_product_rbac`, `test_saved_flow_b_results_access_rbac`, `test_shortlist_object_level_access` PASS.

### TASK 02 — Security Hardening (`DONE`)
- [x] TASK 02.1 `backend/app/core/config.py`: fail-fast khi `ENVIRONMENT=production|prod` — từ chối JWT secret <32/placeholder/dev default, mật khẩu DB yếu/placeholder/dev default, seed passwords yếu/default/trùng JWT, `CORS_ORIGINS` rỗng hoặc `*`; kiểm tra `JWT_ALGORITHM` ∈ HS256/384/512 và `JWT_EXPIRE_MINUTES` 1–1440 ở mọi môi trường.
- [x] TASK 02.2 `backend/app/core/security.py`: bắt buộc `exp`/`sub`, kiểm tra chữ ký + thuật toán cho phép; token sửa/hết hạn/lạ/`alg=none` trả `401`; user inactive bị từ chối (kể cả token còn hạn).
- [x] TASK 02.3 `backend/app/services/etl_loader.py`: dùng `settings.seed_*_password`; `conftest.py` ép `ENVIRONMENT=test` và đọc seed password từ `.env`.
- [x] TASK 02.4 `.env.example` đầy đủ không secret; `backend/tests/test_security.py` 19 tests PASS (tổng pytest 79).
- [x] TASK 02.5 `scripts/setup.ps1` sinh mật khẩu ngẫu nhiên mạnh (không in ra màn hình), không ghi đè `.env` đã có; E2E `scripts/e2e_ui_smoke.py` đọc `SEED_*_PASSWORD` từ `.env`.

### TASK 03 — Docker & Docker Compose (`DONE`)
- [x] TASK 03.1 `backend/Dockerfile` (python:3.11.7-slim, user non-root uid 999, copy app + alembic + artifacts_v31 + reference/model_outputs, healthcheck `/health`).
- [x] TASK 03.2 `frontend/Dockerfile` + `frontend/nginx.conf` (Vite build với `ARG VITE_API_BASE_URL`, nginx SPA fallback, `/healthz`).
- [x] TASK 03.3 `docker-compose.yml`: service `db` (`postgres:16-alpine`, healthcheck), `init` (one-shot `alembic upgrade head` + ETL, idempotent), `backend` (chờ `db` healthy + `init` exit 0), `frontend` (chờ backend healthy); project name & resource name cấu hình qua `COMPOSE_PROJECT_NAME`, `DB_CONTAINER_NAME`, `PGDATA_VOLUME`, `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`.
- [x] TASK 03.4 `.dockerignore` loại `.env`, secrets, cache, `node_modules`, `dist`, tests, docs, dump, backup.
- [x] TASK 03.5 Frontend dùng `VITE_API_BASE_URL` qua `frontend/src/api.ts` (fallback `http://localhost:8000`), bỏ hardcode API trong `App.tsx` và 6 component; `npm run lint` 0 error/0 warning, `npm run build` PASS.
- [x] TASK 03.6 Smoke Compose cô lập (project `hasaki_dss_smoke`, container/volume/port riêng, DB trống): `db`/`backend`/`frontend` healthy, `init` exit 0, migrations `0000 → 0001 → 0002 → 0003`, ETL 6953 SKU/55 rules/7 thresholds, API/UI 29/29 PASS; log `backend/docker_compose_smoke_result.txt`.

### TASK 04 — Scripts vận hành & README (`DONE`)
- [x] TASK 04.1 `scripts/setup.ps1` (tạo `.venv`, pip, npm ci, sinh `.env` mạnh nếu chưa có, `docker compose up -d db`, tạo `hasaki_dss_test`, alembic + ETL cả 2 DB; hỗ trợ biến cô lập `COMPOSE_PROJECT_NAME`, `DB_CONTAINER_NAME`, `PGDATA_VOLUME`, `POSTGRES_PORT`, ...).
- [x] TASK 04.2 `scripts/start.ps1`, `scripts/stop.ps1` (chạy/dừng backend + frontend nền bằng PID file trong `.run/`; `stop.ps1 -IncludeDb` chỉ stop container, không xóa volume).
- [x] TASK 04.3 `scripts/test.ps1` (pytest trên `hasaki_dss_test` + lint + build + `verify_inference.py`; tùy chọn `-WithE2E`).
- [x] TASK 04.4 Viết lại `README.md`: cài đặt nhanh từ ZIP, Docker Compose, bảo mật production, cấu trúc thư mục, xử lý sự cố.
- [x] TASK 04.5 Đã chạy thật `setup.ps1 -SkipInstall -SkipFrontend`, `start.ps1` (backend :8000 `/health` ok, frontend :5173 200), `stop.ps1` (đóng PID tree, cổng 8000/5173 closed, DB giữ nguyên).

### TASK 05 — Rà soát & xác minh độc lập (`DONE`)
- [x] TASK 05.1 Rà soát `CP-01 → CP-38`, 10 module (`M01–M10`), 28 chức năng (`F00a–F18b`), 14 màn hình (`S01–S14`), 8 nghiệp vụ (`BP-01–BP-08`), 17 Business Rules (`DV-01–RBAC-01`), 14 Acceptance Criteria (`AC-01–AC-14`), 10 UAT (`UAT-01–UAT-10`): ghi bảng đối chiếu đầy đủ trong `REQUIREMENTS_TRACEABILITY.md`.
- [x] TASK 05.2 Phát hiện & sửa schema drift: DB hiện hữu thiếu 2 index baseline (`ix_data_runs_status`, `ix_shortlist_items_shortlist_id`); thêm migration idempotent `0003_v11_schema_sync` (sau backup `hasaki_dss_pre_v11_migration_20261226_114506.dump`), áp dụng cho `hasaki_dss` và `hasaki_dss_test`; 2 index hiện diện, schema parity với DB dựng mới.
- [x] TASK 05.3 Migration thật: DB trống (`hasaki_dss_migtest_v11`) `upgrade head` → `0000→0001→0002→0003` + ETL PASS; DB cũ (`hasaki_dss_migtest_old` dừng ở `0001` + ETL) `upgrade head` → `0003` PASS, dữ liệu/schema đúng; đã drop DB scratch.
- [x] TASK 05.4 Chạy lại thật: pytest **79 passed**; lint/build PASS; `verify_inference.py` PASS; E2E Chrome CDP **101/101**; Compose smoke cô lập **29/29**; DB vận hành giữ nguyên counts; không retrain/refit, không sửa `artifacts_v31/`/`reference/`.
- [x] TASK 05.5 Clean-install smoke từ gói ZIP dựng trước phát hành (cùng builder/danh sách file với ZIP cuối; khác biệt chỉ ở nội dung tài liệu quản lý cập nhật sau) trong môi trường riêng `D:\hasaki_dss_clean_stage\HASAKI_DSS_V1.1` (project/container/volume/port cô lập, cài thật `.venv` + pip + `npm ci`, setup + test + E2E). Lần 1 FAIL do `DEF-018` (pytest 77/79, E2E 100/101 vì test/E2E phụ thuộc lịch sử DB cũ); đã sửa test/E2E tự tạo history qua API thật, dựng lại gói stage và chạy lại từ đầu **PASS**: `setup.ps1` exit 0, pytest **79 passed**, lint/build PASS, parity PASS, E2E **101/101**, start/stop + HTTP 200/200 — xem `TEST_STATUS.md §3.8` và log `D:\hasaki_dss_db_backup\clean_install_V1.1.log` (đã teardown/xóa stage sau khi chạy).
- [x] TASK 05.6 UAT ký xác nhận người dùng nghiệp vụ giữ `NOT_EXECUTED` (OI-12).

### TASK 06 — Tài liệu quản lý & phát hành gói V1.1 (`DONE`)
- [x] TASK 06.1 Cập nhật 8 file quản lý (`PROJECT_STATUS.md`, `IMPLEMENTATION_PLAN.md`, `TEST_STATUS.md`, `OPEN_ISSUES.md`, `DEFECT_REGISTER.md`, `REQUIREMENTS_TRACEABILITY.md`, `CHANGELOG.md`, `AGENTS.md`) + `README.md`.
- [x] TASK 06.2 Ghi defect V1.1 (`DEF-015` → FIXED; bổ sung `DEF-016`, `DEF-017`, `DEF-018` → FIXED); cập nhật OI-11 `RESOLVED`, OI-12/OI-13 giữ `OPEN`; RTM đầy đủ CP/M/F/S/BP/BR/AC/UAT.
- [x] TASK 06.3 Xuất bản `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.1.zip` (giữ nguyên V1.0 ZIP), kèm kiểm tra integrity, danh sách file, không secrets/`.env`/cache/venv/node_modules/dist, kích thước & SHA-256 (file `.sha256` cạnh gói).
- [x] TASK 06.4 Báo cáo trung thực `PASS/FAIL/SKIPPED/BLOCKED/NOT_EXECUTED`.

---

## V1.0 — Task Group 01 → 09 (lịch sử, `DONE`)

### Task Group 01 — Governance, Frontend build, Apriori Scope
- [x] TG-01.1 Tạo 8 file quản lý tiến độ (`AGENTS.md`, `PROJECT_STATUS.md`, `IMPLEMENTATION_PLAN.md`, `DEFECT_REGISTER.md`, `REQUIREMENTS_TRACEABILITY.md`, `TEST_STATUS.md`, `OPEN_ISSUES.md`, `CHANGELOG.md`).
- [x] TG-01.2 Fix `TS6133` `CatalogAndClustersPanel.tsx`, xử lý 8 lint warnings, `npm run lint` + `npm run build` PASS (lint 0 error/0 warning, build PASS).
- [x] TG-01.3 Sửa `etl_loader.py` parse `Scope` (`ALL_TRAIN`→`ALL`, `CAT_C*`→`C*`) + lưu `scope` gốc; bổ sung test 55 luật theo scope (12 ALL_TRAIN + 43 rule theo category).
- [x] TG-01.4 Backup DB, migration cập nhật scope 55 luật hiện hữu an toàn (không xóa snapshot/shortlist/decision); xác nhận counts (giữ nguyên baseline).
- [x] TG-01.5 Thiết lập database kiểm thử riêng `hasaki_dss_test` + `conftest.py` cô lập (ép `DATABASE_URL`, hard guard `current_database() = hasaki_dss_test`, cleanup autouse); chạy pytest thật.

### Task Group 02 — Database Hardening (CP-29..CP-36)
- [x] TG-02.1 Bổ sung ORM models: `shortlist_comments`, `decision_results`, `recommendation_alternatives`, `rule_evidence`, `new_product_evaluations`, `what_if_scenarios`, `category_version_thresholds`; cột `shortlist_items.item_status`, `decision_records.decision_status/score_source/result_id/selected_alternative_id`, `product_snapshots.has_deal/deal_progress_raw/category_code`, `product_skus.sku`, `apriori_rules.scope`, `model_artifact_versions.status/checksum_sha256`, `data_runs` status enum.
- [x] TG-02.2 Alembic config + migration idempotent CP-29..CP-36: `0001_cp29_36_hardening`, `0002_backfill_v31`; composite FKs, Q80/P50/P75 versioned, single ACTIVE index, checks giá, enum checks, indexes performance, decision integrity. (V1.1 bổ sung `0000_baseline_schema` + `0003_v11_schema_sync`.)
- [x] TG-02.3 ETL idempotent + version metadata (timestamps, checksum, model READY, scope, SKU, has_deal/deal_progress); upsert chunk 500 chạy PASS trên DB test.
- [x] TG-02.4 Test migration/check constraints/indexes trên DB test và DB vận hành; downgrade 0002 cố ý không đảo dữ liệu.

### Task Group 03 — DSS Engine & Golden Skus
- [x] TG-03.1 Viết lại `dss_engine.py` 11 thành phần: 3 chiều độc lập, CP-20 precedence, PC-01, RK-01 không trọng số, warnings, EX-01, 4 nhóm (trả `groups` + alias `option_groups`).
- [x] TG-03.2 Resolve SKU theo `product_id` hoặc `sku`; lọc rules theo category + ALL; `GET /rules` filter scope/category_code/rule_tier/test_validation_status.
- [x] TG-03.3 Test Golden SKU: `223600010` (R_044 PRIORITY/CANDIDATE), `422217969` (R_043 PRIORITY + R_044 NEEDS_DATA/CONDITIONAL), `422447916` (BLOCKED do OOS, không do C3).
- [x] TG-03.4 Test AC-03 MATCHED, AC-04 exploratory/flip REFERENCE_ONLY, AC-07 C3 IN_STOCK không bị chặn, AC-12 không ép đề xuất.

### Task Group 04 — Shortlist Collaboration
- [x] TG-04.1 State machine đúng RBAC (bỏ ADMIN khỏi transition; owner/assignee), `SH-01` khóa sửa SKU sau SHARED.
- [x] TG-04.2 CRUD DRAFT owner only, update/delete, add/remove item kèm expected_version optimistic lock (409), comments append-only.
- [x] TG-04.3 Archive, participant/ownership checks, audit logs; xóa user có tham chiếu lịch sử chuyển soft-deactivate.
- [x] TG-04.4 Tests CP-26/CP-27/CP-34/CP-35, 6 trạng thái, comment, 409 conflict, 403 (`test_shortlist_full_lifecycle_and_lock_after_shared`, `test_shortlist_draft_crud_rbac_object_level_and_cp26`).

### Task Group 05 — Decision Records & Reports
- [x] TG-05.1 Decision validation: objective/option_group/rule/evidence, snapshot `run_id`/`model_version`/`score_source`, immutable (no update/delete), `decision_status`, `decided_by = current_user`, RBAC CAT/MKT only.
- [x] TG-05.2 Lịch sử quyết định filter ngày/actor/category/status; trả evidence; export `GET /reports/decisions/export` + legacy `/reports/decisions.csv`, RBAC CAT/MKT, EX-01 header/footer UTF-8 BOM.
- [x] TG-05.3 Tests AC-10/UAT-06, immutability, filters, RBAC export (`test_ac10_decision_immutable_evidence_and_filters`, `test_decision_record_filter_shortlist_id`, `test_reports_export_csv_bom_ex01_filters_and_rbac`).

### Task Group 06 — Flow B (S09/S10)
- [x] TG-06.1 `ml_inference.py` dùng đủ 4 artifact (gồm `kmeans_t2` dict 5 cụm với scaler riêng từng cụm), fail-safe load, model readiness status, cache invalidation; không refit.
- [x] TG-06.2 `inference.py` RBAC theo `docs/05` (V1.1: S09 chỉ CAT, S10 chỉ MKT; ADMIN 403; bổ sung API đọc kết quả đã lưu cho CAT/MKT), validate DV-01/ME-01, 503 khi UNAVAILABLE, `Is_Best_Seller=NULL`, `score_source`, options DSS.
- [x] TG-06.3 What-if baseline/scenario cùng pipeline, field đầy đủ (deal/has_deal/deep_discount), delta cluster/rule, lỗi S10 400, SKU không tồn tại 400 (CP-15).
- [x] TG-06.4 Lưu `new_product_evaluations`, `what_if_scenarios`; tests AC-08/09/11, CP-02, CP-15, parity TEST (`test_flow_b.py` PASS; `verify_inference.py` PASS).

### Task Group 07 — Admin & Data Version Staging
- [x] TG-07.1 Endpoints chuẩn `/admin/data-runs`, `/admin/users/{id}/toggle-active`, user update/delete, `/admin/data-versions/import` staging/validate/atomic activate/rollback.
- [x] TG-07.2 Validate manifest/checksum/Run_ID/Model_Version đồng nhất; lỗi giữ nguyên ACTIVE cũ; audit log.
- [x] TG-07.3 Tests UAT-07 (lệch Run_ID bị chặn), RBAC admin-only, toggle active chặn login user khóa (`test_admin_api.py` PASS; login kiểm tra `is_active`).

### Task Group 08 — API Alignment & Catalog
- [x] TG-08.1 Dashboard summary trả đủ KPI `1734` High, `1076` priority, `36/55` main stable, model status, small-sample badges C156 n=13/C103 n=29.
- [x] TG-08.2 `/products` filter `cluster_t1`, `is_best_seller`, trả `sku`; `/clusters/summary` + giữ `/clusters`; `/clusters/detail`; `/products/{id}` snapshot flags + sku.
- [x] TG-08.3 Reports/filter, audit, OpenAPI tags/version; test endpoint parity (live uvicorn smoke + `test_admin_api.py`).

### Task Group 09 — UI, Regression, Deliverables
- [x] TG-09.1 Frontend: 14 màn hình, nhãn tiếng Việt, CP-22 (0–100 tooltip P50/P75), CP-23 "Ưu tiên xem xét", badge C156/C103, EX-01 mọi màn hình, tách S09/S10, RBAC UI, S13 3 tab, S12 read-only cho ADMIN.
- [x] TG-09.2 `verify_inference.py` portable (relative/fallback workspace), chạy parity test thật PASS.
- [x] TG-09.3 Chạy toàn bộ pytest, lint, build, E2E Chrome CDP 101/101 PASS; rà soát bảo mật/secrets; cập nhật tài liệu trạng thái & RTM; UAT ký người dùng `NOT_EXECUTED`.
- [x] TG-09.4 Tạo ZIP ngoài source `HASAKI_DSS_FINAL_V1.0.zip`; kiểm tra toàn vẹn, SHA-256, dung lượng (V1.0 được giữ nguyên trong V1.1).
