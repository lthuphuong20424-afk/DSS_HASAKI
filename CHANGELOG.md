# Hasaki DSS 1.2.0 · 26/12/2026

- Đưa thiết kế C vào giao diện React của cả ba vai trò. Dùng logo do nhóm gửi ở trang đăng nhập, thanh bên và biểu tượng trình duyệt. Đóng gói cả thư mục tài nguyên khi dựng bằng Docker.
- Cho phép tìm sản phẩm và mở đối chiếu khuyến mãi từ hồ sơ sản phẩm. Bổ sung cỡ mẫu, bộ lọc, so sánh tỷ lệ quan sát, lưu quyết định và đọc lại căn cứ bằng tiếng Việt. Điện thoại xếp nội dung từng ưu đãi thành các hàng gọn hơn.
- Tách quyền nhập sản phẩm mới và so sánh kịch bản. Giữ trạng thái thiếu dữ liệu, giữ các chặn nghiệp vụ, bỏ thông tin mẫu điền sẵn và thay đoạn JSON trên giao diện bằng mô tả có cấu trúc.
- Khớp tên ngành với bảng nguồn, kiểm tra phiên bản khi lưu từ màn hình đối chiếu và thêm CSV tiếng Việt. Hợp đồng CSV gốc được giữ cho ứng dụng tích hợp cũ.
- Thêm cách chạy cục bộ độc lập bằng ba tệp CMD. Xem BAT_DAU.txt.

---

> Từ đây là nhật ký của các phiên bản trước. Kết quả kiểm thử và đường dẫn máy cũ chỉ áp dụng cho phiên bản được ghi trong mục đó.

# CHANGELOG.md — HASAKI DSS V1.1

## [1.1.0] — 2026-12-26 (FINAL)
### Added
- **RBAC Luồng B đúng `docs/05_Permission_Matrix.md`**:
  - `GET /api/v1/inference/new-product/evaluations`, `GET /api/v1/inference/new-product/evaluations/{evaluation_id}`, `GET /api/v1/inference/what-if/scenarios`, `GET /api/v1/inference/what-if/scenarios/{scenario_id}` — CAT/MKT đọc được kết quả đã lưu (object-level theo user), ADMIN `403`, thiếu token `401`, response kèm disclaimer EX-01.
  - `POST /api/v1/inference/new-product` chỉ `CATEGORY_MANAGER` (MKT/ADMIN `403`); `POST /api/v1/inference/what-if` chỉ `MARKETING_MANAGER` (CAT/ADMIN `403`).
- **Security hardening**:
  - `backend/app/core/config.py`: fail-fast khi `ENVIRONMENT` ∈ `production`/`prod` — từ chối JWT secret <32 ký tự/placeholder/dev default, mật khẩu DB yếu/placeholder/dev default, seed password yếu/default/trùng JWT, `CORS_ORIGINS` rỗng hoặc `*`; kiểm tra `JWT_ALGORITHM` ∈ HS256/384/512 và `JWT_EXPIRE_MINUTES` 1–1440 ở mọi môi trường.
  - `backend/app/core/security.py`: bắt buộc `exp`/`sub`, xác minh chữ ký + thuật toán cho phép; token sửa/hết hạn/lạ/`alg=none` → `401`; user inactive bị từ chối kể cả token còn hạn.
  - `backend/app/services/etl_loader.py`: seed password lấy từ `settings.seed_*_password` (`SEED_*_PASSWORD`).
  - `backend/tests/test_security.py`: 19 test (cấu hình production, JWT, inactive user, RBAC matrix Flow B, object-level Shortlist).
- **Docker & Docker Compose**:
  - `backend/Dockerfile` (multi-stage, `python:3.11.7-slim`, user non-root `hasaki` uid 999, healthcheck `/health`, chứa `app/`, `alembic/`, `alembic.ini`, `artifacts_v31/`, `reference/model_outputs/`).
  - `frontend/Dockerfile` (build Vite với `ARG VITE_API_BASE_URL`) + `frontend/nginx.conf` (SPA fallback, `/healthz`, cache asset).
  - `docker-compose.yml`: service `db` (`postgres:16-alpine`, healthcheck), `init` (one-shot `alembic upgrade head` + ETL idempotent), `backend` (chờ `db` healthy + `init` exit 0), `frontend` (chờ backend healthy); project `name: ${COMPOSE_PROJECT_NAME:-hasaki_dss}`; container/volume/port tham số hóa qua `DB_CONTAINER_NAME`, `PGDATA_VOLUME`, `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`, `CORS_ORIGINS`, `VITE_API_BASE_URL`.
  - `.dockerignore` loại `.env`, secrets, `.venv`, `node_modules`, `dist`, cache, tests, docs, dump, backup.
  - `frontend/src/api.ts`: API base URL từ `VITE_API_BASE_URL` (fallback `http://localhost:8000`), thay hardcode trong `App.tsx` và 6 component.
- **Scripts vận hành**: `scripts/setup.ps1` (tạo `.venv`, pip, npm ci, sinh `.env` mật khẩu mạnh ngẫu nhiên nếu chưa có, `docker compose up -d db`, tạo/migrate/ETL `hasaki_dss` & `hasaki_dss_test`; hỗ trợ biến cô lập `COMPOSE_PROJECT_NAME`, `DB_CONTAINER_NAME`, `PGDATA_VOLUME`, `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`, `CORS_ORIGINS`, `VITE_API_BASE_URL`), `scripts/start.ps1`, `scripts/stop.ps1` (`-IncludeDb` chỉ stop container, không xóa volume), `scripts/test.ps1` (pytest + lint + build + verify_inference + tùy chọn `-WithE2E`).
- **Migration**: `backend/alembic/versions/0000_baseline_schema.py` (tạo idempotent 12 bảng baseline cho DB trống) và `0003_v11_schema_sync.py` (bổ sung idempotent `ix_data_runs_status`, `ix_shortlist_items_shortlist_id` cho DB cũ) — head `0003_v11_schema_sync`.
- **Tài liệu**: cập nhật 8 file quản lý V1.1 (`PROJECT_STATUS.md`, `IMPLEMENTATION_PLAN.md`, `TEST_STATUS.md`, `OPEN_ISSUES.md`, `DEFECT_REGISTER.md`, `REQUIREMENTS_TRACEABILITY.md`, `CHANGELOG.md`, `AGENTS.md`), `README.md` (local + Docker Compose + bảo mật + scripts + migration + clean install), `.env.example` đầy đủ không secret (kèm `COMPOSE_PROJECT_NAME`, `DB_CONTAINER_NAME`, `PGDATA_VOLUME`).

### Changed
- `backend/tests/test_flow_b.py`, `test_dss_v1.py`: cập nhật kỳ vọng RBAC Flow B theo `docs/05` (MKT gọi `POST /inference/new-product` → `403`) và bổ sung test API đọc kết quả đã lưu; không xóa assertion trọng yếu, không nới lỏng test.
- `backend/tests/conftest.py`: ép `ENVIRONMENT=test`, đọc `SEED_*_PASSWORD` từ `.env`/env (fallback giá trị dev chỉ cho môi trường test local).
- `scripts/e2e_ui_smoke.py`: đọc seed password từ `.env`/env thay vì hardcode, chạy được với `.env` do `setup.ps1` sinh ngẫu nhiên.
- `frontend`: cập nhật component dùng `apiBaseUrl()`; `ReportsPanel.tsx`/`AdminAndReportsPanel.tsx`/`FlowBPanel.tsx` giữ nguyên hành vi V1.0; build/lint vẫn 0 error/0 warning.
- Tài liệu quản lý ghi nhận V1.1 task 01→06; lịch sử V1.0 giữ nguyên.

### Fixed
- `DEF-015`/`OI-11`: bỏ deviation Low backend MKT gọi `POST /inference/new-product` — chuyển **FIXED/RESOLVED**.
- `DEF-016` (mới): schema drift DB hiện hữu thiếu 2 index baseline — sửa bằng `0003_v11_schema_sync` sau backup `D:\hasaki_dss_db_backup\hasaki_dss_pre_v11_migration_20261226_114506.dump`.
- `DEF-017` (mới): Compose project cố định dễ đụng tài nguyên vận hành, `setup.ps1` hardcode tên container, secret sinh có ký tự `#`, test/E2E hardcode seed password — sửa bằng tham số hóa Compose/env, sinh secret an toàn, đọc seed password từ `.env`.
- `DEF-018` (mới): Clean-install từ ZIP trên DB sạch phát hiện 2 test data-version và E2E S12 phụ thuộc lịch sử `Shortlist id=1`/`DecisionRecord id=1,2`/`Test_01` có sẵn từ DB cũ (pytest 77/79, E2E 100/101) — sửa `test_admin_api.py` và `e2e_ui_smoke.py` tự tạo Shortlist + Decision qua API thật; chạy lại clean-install từ đầu PASS (pytest 79 passed, E2E 101/101).
- `DEF-001..DEF-014`: giữ trạng thái `FIXED`; xác minh lại trong hồi quy V1.1.

### Verification
- `pytest backend/tests`: **79 passed, 1 warning (anyio deprecation), 0 failed, 0 skipped — 82.63s**; log `backend/pytest_results_final.txt`.
- `npm run lint`: **0 error, 0 warning**; `npm run build`: **PASS** (`tsc -b && vite build`).
- `verify_inference.py`: **PASS exit 0** — TEST n=1397 max_abs_diff=0.00005 bad=0; Cluster T1/T2 bad=0/6953; golden khớp; log `backend/verify_inference_result.txt`.
- E2E Chrome headless CDP: **101/101 checks PASS**, 0 console error, 0 page exception; log `backend/e2e_ui_smoke_result.txt`.
- Docker Compose smoke cô lập (project `hasaki_dss_smoke`, DB trống): `init` exit 0 chạy `0000→0003` + ETL, 3 service healthy, API/UI **29/29 PASS**; log `backend/docker_compose_smoke_result.txt`.
- Migration thật: DB trống `hasaki_dss_migtest_v11` → `0003` + ETL PASS; DB cũ `hasaki_dss_migtest_old` (dừng `0001`) → `0003` PASS; DB vận hành `hasaki_dss` nâng `0002→0003` sau backup, 2 index hiện diện, counts giữ nguyên baseline; `hasaki_dss_test` ở `0003`.
- Clean-install từ ZIP: lần 1 FAIL do `DEF-018` (pytest 77 passed/2 failed, E2E 100/101 vì test/E2E phụ thuộc lịch sử DB cũ); sửa test/E2E tự tạo history qua API thật, dựng lại stage ZIP và chạy lại từ đầu **PASS**: `setup.ps1` exit 0 (840.4s, `.venv` + pip + `npm ci` + `.env` random mạnh + migrate `0000→0003` + ETL), `test.ps1 -WithE2E` exit 0 (294.8s: pytest **79 passed** 131.04s, lint 0/0 5.68s, build PASS 20.66s, parity PASS 28.29s, E2E **101/101** 99.66s), `start.ps1` exit 0 + HTTP `/health` 200 & frontend 200, `stop.ps1 -IncludeDb` exit 0; môi trường cô lập (project `hasaki_dss_clean_stage`, container `hasaki_dss_db_clean_stage`, volume `hasaki_dss_pgdata_clean_stage`, port 55433), đã teardown + xóa stage; log `D:\hasaki_dss_db_backup\clean_install_V1.1.log`.
- Đối chiếu SHA-256 với ZIP V1.0: `docs/` 14/14, `artifacts_v31/` 11/11, `reference/` 10/10 file giống hệt — không sửa tài liệu nguồn/dữ liệu gốc/artifact model; không retrain/refit.

### Release
- Gói V1.1: `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.1.zip` (top dir `HASAKI_DSS_V1.1/`, 121 entries; kích thước & SHA-256 ghi trong file `HASAKI_DSS_FINAL_V1.1.zip.sha256` cạnh gói); file SHA-256 kèm cạnh gói.
- Gói V1.0 giữ nguyên không ghi đè: `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.0.zip` (2.777.455 bytes, SHA-256 `c2f2b21ed1f334fbebd125d39396ef2b6394e4220defb03352cb3157438c6bec`).

### Known notes
- Playwright JS package không có sẵn trong `frontend/node_modules`; E2E thực hiện bằng Chrome headless qua CDP (trình duyệt thật, build thật).
- UAT ký xác nhận bởi người dùng nghiệp vụ: `NOT_EXECUTED` (OI-12); các luồng UAT-01..10 đã được phủ tự động PASS.
- OI-13: `.env` vận hành cục bộ vẫn dùng giá trị phát triển (ZIP không chứa `.env`); khi triển khai thật phải đổi `JWT_SECRET_KEY`, mật khẩu PostgreSQL và cập nhật `.env`/secret manager — V1.1 đã fail-fast production và `setup.ps1` sinh secret mạnh cho cài đặt mới.

## [1.0.0] — 2026-12-26 (FINAL)
### Added
- **Database hardening**: Alembic config + 2 migrations idempotent `0001_cp29_36_hardening` và `0002_backfill_v31` (7 bảng mới `shortlist_comments`, `decision_results`, `recommendation_alternatives`, `rule_evidence`, `new_product_evaluations`, `what_if_scenarios`, `category_version_thresholds`; cột `product_skus.sku`, `apriori_rules.scope`, snapshot `has_deal`/`deal_progress_raw`/`category_code`, model `status`/`checksum_sha256`, enum/check constraints, composite FK, unique index ACTIVE, indexes).
- **Tests**: `backend/tests/conftest.py` cô lập DB kiểm thử `hasaki_dss_test` + 5 bộ test (`test_dss_v1.py`, `test_engine_golden.py`, `test_shortlist_decision.py`, `test_flow_b.py`, `test_admin_api.py`) — tổng 59 test.
- **E2E trình duyệt thật**: `scripts/e2e_ui_smoke.py` (Chrome headless CDP, không cần Playwright package) phủ S01–S14 cho 3 vai trò; log `backend/e2e_ui_smoke_result.txt` 101/101 PASS.
- **Tài liệu bàn giao**: 8 file quản lý (`AGENTS.md`, `PROJECT_STATUS.md`, `IMPLEMENTATION_PLAN.md`, `DEFECT_REGISTER.md`, `REQUIREMENTS_TRACEABILITY.md`, `TEST_STATUS.md`, `OPEN_ISSUES.md`, `CHANGELOG.md`), `README.md`, `.env.example` (không secret).
- **Backend APIs**: `/dashboard/summary` đủ KPI 6953/5494/1459/1372/1734/1076/55/36 + P50/P75 + small-sample badges; `/products` filter `cluster_t1`/`is_best_seller`, trả `sku`; `/clusters/summary` + `/clusters/detail`; `/engine/evaluate/{product_id|sku}`; `/rules` filter scope/category/tier/validation; `/shortlists` CRUD + lifecycle + optimistic lock + comments; `/decisions` immutable + filter; `/reports/decisions/export` + legacy `/reports/decisions.csv` (UTF-8 BOM + EX-01); `/inference/new-product`, `/inference/what-if` persistence; `/admin/data-runs`, `/admin/users` CRUD + `toggle-active` (+ legacy `/toggle`), `/admin/data-versions/import` stage/validate/atomic activate/rollback, `/admin/audit-logs`, `/admin/system-status`.
- **Frontend UI S01–S14**: dashboard 6 KPI + ECharts + model status + badges C156/C103; catalog & drawer S03; clusters S04; S05 SKU tiềm năng + drawer; Shortlist/Decision S06/S11; Promo & Rules S07/S08; Flow B S09/S10 tách quyền; Reports S12 (ADMIN read-only); Admin S13 3 tab; login S14; menu RBAC theo vai trò; EX-01 toàn cục.

### Changed
- `etl_loader.py`: parse `Scope` (`ALL_TRAIN`→`ALL`, `CAT_C*`→`C*`), lưu `scope` gốc, đọc CSV `utf-8-sig`, upsert chunk 500, version metadata + verify KPIs.
- `dss_engine.py`: viết lại 11 thành phần — 3 chiều độc lập, CP-20 `BLOCKED→REFERENCE_ONLY→NEEDS_DATA→PRIORITY`, PC-01, RK-01 deterministic không trọng số, lọc rule theo scope category, warnings, `empty_message`, EX-01, trả `groups` + alias `option_groups`.
- `ml_inference.py`: dùng đủ 4 artifact gồm `kmeans_t2.joblib` dict 5 cụm với scaler riêng từng cụm; kiểm tra `ModelArtifactVersion.status=READY`; lỗi load/predict → 503 + đánh dấu `UNAVAILABLE` + audit, không refit; cache invalidation.
- `inference.py`: New Product (`LIVE_INFERENCE`, `Is_Best_Seller=NULL`, lưu `new_product_evaluations`, options DSS); What-if baseline `LIVE_INFERENCE` vs scenario `SCENARIO` cùng pipeline, kế thừa baseline, tính lại discount/deep_discount, delta + rule change, lỗi S10 400, SKU lạ 400 `[S10]`, lưu `what_if_scenarios`.
- `collaboration.py` & `admin_and_reports.py`: Shortlist chỉ CAT tạo, 6 trạng thái, owner/assignee, 409 optimistic lock, khóa sửa SKU sau SHARED, CP-26 chặn OOS; Decision immutable snapshot `run_id`/`model_version`/`score_source`; export CSV CAT/MKT; admin-only routes + audit; xóa user có tham chiếu lịch sử → soft-deactivate.
- `core/config.py`, `core/security.py`, `main.py`: config/env, JWT + login kiểm tra `is_active`, CORS, đăng ký routes chuẩn + alias tương thích.
- `verify_inference.py`: portable theo workspace, hỗ trợ `--artifacts-dir`/`HASAKI_ARTIFACTS_DIR`.
- Frontend: sửa toàn bộ lint warnings, `ReportsPanel.tsx` mới, `AdminAndReportsPanel.tsx` 3 tab, `FlowBPanel.tsx` khóa S09 view-only cho MKT, `ShortlistPanel.tsx` bổ sung EX-01, `CatalogAndClustersPanel.tsx`/`PromoAnalysisPanel.tsx` dọn EX-01 trùng lặp; build production PASS.

### Fixed
- DEF-001..DEF-014 chuyển `FIXED`; chi tiết nguyên nhân gốc, fix và test tại `DEFECT_REGISTER.md`.
- DEF-015 (Low) ghi nhận `ACCEPTED_DEVIATION` cho tương thích backend MKT new-product (OI-11) — sau đó được xử lý dứt điểm trong V1.1.

### Verification
- `pytest backend/tests`: **59 passed, 1 warning (anyio deprecation), 0 failed, 0 skipped — 79,37s**; log `backend/pytest_results_final.txt`.
- `npm run lint`: **0 error, 0 warning**; `npm run build`: **PASS** (`tsc -b && vite build`).
- `verify_inference.py`: **PASS** exit 0 — TEST max_abs_diff 0.00005 / bad=0; Cluster T1/T2 bad=0/6953; TRAIN OOF-vs-live diff 0.56339623 (dự kiến).
- Live API smoke uvicorn: **PASS**; DB vận hành `hasaki_dss` giữ nguyên counts baseline, alembic head `0002_backfill_v31`.
- E2E Chrome headless CDP: **101/101 checks PASS**, 0 console error, 0 page exception; log `backend/e2e_ui_smoke_result.txt`.

### Known notes
- Playwright JS package không có sẵn trong `frontend/node_modules`; E2E thực hiện bằng Chrome headless qua CDP (trình duyệt thật, build thật).
- UAT ký xác nhận bởi người dùng nghiệp vụ: `NOT_EXECUTED` (OI-12); các luồng UAT-01..10 đã được phủ tự động PASS.
- `.env` cục bộ dùng giá trị phát triển mặc định trùng fallback baseline; ZIP không chứa `.env`, nhưng khi triển khai thật phải đổi `JWT_SECRET_KEY` và mật khẩu PostgreSQL (OI-13).
- Gói bàn giao: `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.0.zip` (loại `.env`, secrets, `.venv`, `node_modules`, cache, `dist`).

## [Unreleased] — 2026-12-25 (khởi tạo)
### Added
- Tạo bộ 8 tài liệu quản lý tiến độ dự án phục vụ triển khai Task Group 01 → 09.
- Backup toàn bộ DB vận hành trước thay đổi: `D:\hasaki_dss_db_backup\hasaki_dss_pre_task01_20261225_231214.dump` (463.874 bytes, pg_dump custom format) và backup trước migration `D:\hasaki_dss_db_backup\hasaki_dss_pre_migration_20261225_233105.dump`.

### Baseline (trước thay đổi)
- Kiểm kê hoàn tất: 6.953 SKU, 55 rules, 1 ACTIVE run, model V3.1.0; backend pytest 5 passed; frontend lint 8 warnings, build FAIL `TS6133`.
- Phát hiện 14 defect DEF-001..DEF-014 ghi trong `DEFECT_REGISTER.md`.

<!-- HASAKI-UAT-121 -->

## V1.2.1 · 28/12/2026

Chuyển luật không vượt mức nền sang tham khảo trên màn ra quyết định. Bổ sung giao Marketing, hỏi đáp theo SKU, khóa danh sách khi chốt, liên kết lần đánh giá và kịch bản, đối chiếu mức giảm, kiểm tra nhập và khôi phục dữ liệu. Migration 0004_review. Không sửa mô hình hoặc tệp dữ liệu gốc.
