# Trạng thái phát hành 1.2 · 26/12/2026

| Hạng mục | Trạng thái | Kết quả |
| --- | --- | --- |
| Thiết kế C, nhận diện và điều hướng | DONE | Đã chụp giao diện thật trong XEM_TRUOC |
| Tìm kiếm, so sánh ưu đãi, nhận xét, lịch sử | DONE | Đã thử quyết định độc lập và quyết định theo danh sách |
| Kiểm tra dữ liệu, mô hình và phân quyền | DONE | 83 kiểm thử máy chủ đạt trên DB thử độc lập. Mô hình đóng băng tái lập kết quả kiểm tra |
| Gói khởi động Windows | DONE | Có lệnh khởi động, sao chép mật khẩu và dừng. Đã kiểm tra cấu hình Compose |
| Kiểm tra trên Windows với Docker Desktop | NOT_EXECUTED | Môi trường phát triển Linux không có Docker Engine |
| Nghiệm thu người dùng | NOT_EXECUTED | Nhóm đối chiếu trên máy thuyết trình |

Không thay đổi cấu trúc cơ sở dữ liệu, 14 tài liệu gốc, tệp dữ liệu hoặc mô hình. Ảnh minh họa hiện chỉ có cho SKU 422217969. Vùng dữ liệu V1.2 tách biệt với V1.1.

---

> Từ đây là nhật ký của các phiên bản trước. Kết quả kiểm thử và đường dẫn máy cũ chỉ áp dụng cho phiên bản được ghi trong mục đó.

# PROJECT_STATUS.md — HASAKI DSS V1.1

> Cập nhật lần cuối: 2026-12-26 (hoàn tất Task 01 → Task 06, phát hành V1.1)

## 1. Tổng quan
- Trạng thái tổng thể: **DONE** — hoàn thành Task 01 → Task 06 xử lý các lỗi kiểm định độc lập của gói V1.0.
- Nguồn chuẩn nghiệp vụ: 14 tài liệu `docs/01` → `docs/14` — **giữ nguyên, không sửa**; đối chiếu V1.1 đầy đủ trong `REQUIREMENTS_TRACEABILITY.md`.
- Kiến trúc: Modular Monolith — FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16; React + TypeScript + Tailwind v4 + Vite + Apache ECharts. **Không retrain/refit model**; không sửa dữ liệu gốc `artifacts_v31/` hoặc `reference/`.
- Môi trường: `.venv` Python 3.11.7, scikit-learn 1.6.1, pandas 2.2.3, numpy 2.0.2, joblib 1.4.2; Node v24.16.0, npm 12.2.3; PostgreSQL 16 container `hasaki_dss_db` healthy (project `hasaki_dss`, volume `hasaki_dss_pgdata`).
- Database:
  - `hasaki_dss` (vận hành): migrate **`0003_v11_schema_sync (head)`** sau backup `D:\hasaki_dss_db_backup\hasaki_dss_pre_v11_migration_20261226_114506.dump` (541.259 bytes); dữ liệu lịch sử còn nguyên — 6.953 SKU/snapshot/prediction, 55 rules (12 ALL_TRAIN + 43 category), 7 threshold, 1 ACTIVE run `RUN_20261224_233851_HN_SITE_DEFAULT`, model V3.1.0 READY, 3 users, 8 categories, 1 shortlist `Test_01` IN_REVIEW v4, 1 item, 2 decision records, 4 audit logs, 0 `new_product_evaluations` / 0 `what_if_scenarios`.
  - `hasaki_dss_test` (kiểm thử riêng): migrate **`0003_v11_schema_sync (head)`** + ETL đầy đủ; mọi test ghi dữ liệu chạy tại đây dưới hard guard `current_database() = 'hasaki_dss_test'` của `conftest.py`.
  - Cả 2 DB đủ 2 index `ix_data_runs_status`, `ix_shortlist_items_shortlist_id` (schema parity với DB dựng mới từ `0000_baseline_schema`).
- Không phải Git repository.
- Gói V1.0 cũ **giữ nguyên**: `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.0.zip` (2.777.455 bytes, SHA-256 `c2f2b21ed1f334fbebd125d39396ef2b6394e4220defb03352cb3157438c6bec`).
- Gói V1.1: `D:\hasaki_dss_db_backup\HASAKI_DSS_FINAL_V1.1.zip` (top dir `HASAKI_DSS_V1.1/`, 121 entries; kích thước & SHA-256 ghi trong file `HASAKI_DSS_FINAL_V1.1.zip.sha256` cạnh gói)

## 2. Kết quả chính V1.1
| Hạng mục | V1.0 | Kết quả V1.1 | Trạng thái |
| --- | --- | --- | --- |
| RBAC Luồng B (S09/S10) | MKT gọi `POST /inference/new-product` được 200 (deviation OI-11); thiếu API đọc kết quả đã lưu | `POST /inference/new-product` chỉ CAT; `POST /inference/what-if` chỉ MKT; bổ sung `GET /inference/new-product/evaluations[/{id}]` & `GET /inference/what-if/scenarios[/{id}]` cho CAT/MKT (ADMIN 403, anon 401, kèm EX-01) | **DONE — VERIFIED** |
| Security hardening | `Settings` không fail-fast; token không bắt `exp`/`sub`; seed password hardcode | `config.py` fail-fast production (JWT secret <32/placeholder/dev default, DB/seed password yếu, CORS rỗng/`*`, JWT alg ngoài HS256/384/512, expire ngoài 1–1440); `security.py` bắt `exp`/`sub` + verify chữ ký/thuật toán; seed password lấy từ `SEED_*_PASSWORD`; `test_security.py` **19 tests** | **DONE — VERIFIED** |
| Docker & Docker Compose | Chưa có Dockerfile/Compose hoàn chỉnh | `backend/Dockerfile` (non-root uid 999), `frontend/Dockerfile` + `nginx.conf`, `docker-compose.yml` 4 service `db`/`init`/`backend`/`frontend`; project/container/volume/port tham số hóa (`COMPOSE_PROJECT_NAME`, `DB_CONTAINER_NAME`, `PGDATA_VOLUME`, ...) | **DONE — VERIFIED (smoke 29/29)** |
| Scripts vận hành & README | Chưa có | `scripts/setup.ps1`, `start.ps1`, `stop.ps1`, `test.ps1`; `README.md` hướng dẫn local + Docker + bảo mật + migration; `.env.example` đầy đủ không secret | **DONE — VERIFIED** |
| Migration DB trống | `0002` chạy trên DB đã tồn tại, chưa dựng được từ DB trống | Thêm `0000_baseline_schema` (12 bảng baseline idempotent); DB trống `upgrade head` → `0000→0001→0002→0003` + ETL PASS | **DONE — VERIFIED** |
| Migration DB cũ | DB vận hành thiếu 2 index baseline | `0003_v11_schema_sync` idempotent (chỉ `CREATE INDEX IF NOT EXISTS`, no-op trên DB dựng mới); đã áp dụng `hasaki_dss` & `hasaki_dss_test`; DB cũ từ `0001` + ETL → `upgrade head` PASS | **DONE — VERIFIED** |
| Backend pytest | 59 passed (chưa có `test_security.py`) | **79 passed, 1 warning, 0 failed, 0 skipped** (82,63s) trên `hasaki_dss_test`; log `backend/pytest_results_final.txt` | **PASS** |
| Frontend lint/build | lint 0 error/0 warning, build PASS | `npm run lint` **0 error/0 warning**; `npm run build` **PASS** (`tsc -b && vite build`) | **PASS** |
| Model parity | PASS (portable) | `verify_inference.py` **PASS exit 0** — TEST n=1397 max_abs_diff=0.00005 bad=0; Cluster T1/T2 bad=0/6953; golden khớp; log `backend/verify_inference_result.txt` | **PASS** |
| E2E trình duyệt thật | 101/101 (Chrome headless CDP) | `scripts/e2e_ui_smoke.py` **101/101 checks PASS**, 0 console error, 0 page exception; log `backend/e2e_ui_smoke_result.txt` | **PASS** |
| Docker Compose smoke cô lập | — | Project `hasaki_dss_smoke` (container/volume/port riêng, DB trống): `init` exit 0 (`0000→0003` + ETL), `db`/`backend`/`frontend` healthy, API/UI **29/29 PASS**; log `backend/docker_compose_smoke_result.txt` | **PASS** |
| Clean-install từ ZIP | — | **PASS** — `D:\hasaki_dss_db_backup\clean_install_V1.1.log` (setup exit 0; pytest 79 passed; lint/build/parity PASS; E2E 101/101; start/stop + HTTP 200/200; teardown sạch; lần đầu FAIL do DEF-018 đã sửa) | **VERIFIED / PASS** |
| Tài liệu quản lý & đối chiếu | V1.0 (còn deviation OI-11) | 8 file quản lý cập nhật V1.1; RTM đối chiếu 38 CP / 10 module / 28 FR / 14 màn hình / 8 BP / 17 BR / 14 AC / 10 UAT; DEF-015 → FIXED, bổ sung DEF-016/017/018 → FIXED; OI-11 RESOLVED | **DONE** |
| Dữ liệu gốc & tài liệu nguồn | — | `docs/`, `artifacts_v31/`, `reference/` không đổi so với V1.0 (đối chiếu SHA-256 theo ZIP V1.0) | **VERIFIED** |

## 3. Tiến độ Task 01 → Task 06
| Task | Tên | Trạng thái | Bằng chứng chính |
| --- | --- | --- | --- |
| TASK 01 | RBAC Luồng B & API đọc kết quả đã lưu | **DONE** | `backend/app/api/inference.py`, `backend/tests/test_flow_b.py` (27), `test_dss_v1.py` (5), `test_security.py` |
| TASK 02 | Security hardening | **DONE** | `backend/app/core/config.py`, `security.py`, `etl_loader.py`, `conftest.py`, `test_security.py` (19), `.env.example` |
| TASK 03 | Docker & Docker Compose | **DONE** | `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, `.dockerignore`, `frontend/src/api.ts`; `docker_compose_smoke_result.txt` 29/29 |
| TASK 04 | Scripts vận hành & README | **DONE** | `scripts/setup.ps1`, `start.ps1`, `stop.ps1`, `test.ps1`; `README.md`; đã chạy thật setup/start/stop/test |
| TASK 05 | Rà soát & xác minh độc lập | **DONE** | `REQUIREMENTS_TRACEABILITY.md`; migration `0000/0003`; pytest 79; E2E 101/101; parity PASS; clean-install PASS sau sửa DEF-018 (lần đầu FAIL do test/E2E phụ thuộc history DB cũ) |
| TASK 06 | Tài liệu quản lý & phát hành ZIP V1.1 | **DONE** | 8 file quản lý V1.1; `HASAKI_DSS_FINAL_V1.0.zip` giữ nguyên; phát hành `HASAKI_DSS_FINAL_V1.1.zip` (121 entries; SHA-256 file `.sha256` cạnh gói) |

## 4. Lịch sử V1.0 (giữ nguyên)
- TG-01 → TG-09: **DONE**; Quality Gate V1.0 đạt; gói `HASAKI_DSS_FINAL_V1.0.zip`; chi tiết trong `IMPLEMENTATION_PLAN.md` phần lịch sử và `TEST_STATUS.md`.

## 5. Blocker / rủi ro còn lại
- **Không còn defect High/Critical mở**; OI-11/DEF-015 đã đóng, DEF-016/DEF-017/DEF-018 đã sửa.
- **UAT ký xác nhận của người dùng nghiệp vụ (OI-12)**: `NOT_EXECUTED` — các luồng UAT-01..10 đã được phủ test tự động + E2E trình duyệt thật, nhưng chưa có chữ ký stakeholder.
- **OI-13 (triển khai thật)**: `.env` vận hành cục bộ vẫn chứa giá trị phát triển (không nằm trong ZIP); V1.1 đã fail-fast production và `setup.ps1` sinh secret mạnh cho cài đặt mới, nhưng trước khi đưa hệ thống đang chạy lên môi trường thật phải đổi `JWT_SECRET_KEY`, mật khẩu PostgreSQL và cập nhật `.env`/secret manager.
- Playwright JS package không có trong `frontend/node_modules`; E2E dùng Chrome headless qua CDP thật (`scripts/e2e_ui_smoke.py`).
