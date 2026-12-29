# 09. System Architecture — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Quyết định kiến trúc | **`DEC-06` — Phương án A: Modular Monolith** |
| Backend | `Python 3.11.7` + `FastAPI` (`:8000`, Swagger UI `/docs`) + `SQLAlchemy` + `Alembic` |
| Frontend | `React` + `TypeScript` + `Tailwind CSS v4` + `Apache ECharts` (`Vite :5173`) |
| Database | `PostgreSQL 16-alpine` (Docker Compose, port `5432`) |
| ML / Inference | `scikit-learn==1.6.1`, `pandas==2.2.3`, `numpy==2.0.2`, `joblib==1.4.2` |
| Kiểm thử & Triển khai | `Pytest`, `Playwright`, `VS Code`, `Docker Compose` |

---

## 1. Sơ đồ kiến trúc tổng thể

```mermaid
flowchart LR
    UI["Frontend SPA\nReact + TS + Tailwind v4 + ECharts\n(:5173)"] -->|"REST JSON + JWT Bearer"| API["Backend API\nFastAPI Modular Monolith\n(:8000)"]
    subgraph BACKEND["FastAPI Backend"]
        AUTH["Auth & RBAC\nJWT / bcrypt"]
        CAT["Catalog, Segments & Reports\nS01-S04, S12, S13"]
        COLLAB["Shortlist & Decision Records\nS06, S11 (CP-26, CP-35)"]
        ENG["DSS Engine (11 components)\nCOLLECT + CP-20"]
        ML["Flow B ML Service\nS09, S10 (CP-02, CP-03, CP-15)"]
    end
    API --> AUTH
    API --> CAT
    API --> COLLAB
    API --> ML
    CAT --> ENG
    COLLAB --> ENG
    ML --> ENG
    AUTH --> PG[("PostgreSQL 16-alpine\n(:5432)")]
    CAT --> PG
    COLLAB --> PG
    ML --> ART[("Trusted Model Store\nmodels/*.joblib + metadata.json")]
```

---

## 2. Cấu trúc thư mục chuẩn (`D:\hasaki_dss`)

```text
hasaki_dss/
├── docker-compose.yml              # Container hasaki_dss_db (postgres:16-alpine)
├── docs/                           # Giải nén HASAKI_DSS_APPROVED_DOCUMENTATION.zip vào đây
├── backend/
│   ├── app/
│   │   ├── main.py                 # Entrypoint FastAPI, CORS, routers, /health
│   │   ├── core/
│   │   │   ├── config.py           # Settings đọc từ .env (active_run_id, DB URL, JWT secret)
│   │   │   └── security.py         # bcrypt, JWT create/verify, require_roles(...)
│   │   ├── db/
│   │   │   ├── session.py          # SQLAlchemy Engine & SessionLocal
│   │   │   └── models.py           # Physical ORM models (CP-29..CP-36)
│   │   ├── api/
│   │   │   ├── auth.py             # POST /api/v1/auth/login
│   │   │   ├── dashboard.py        # GET /api/v1/dashboard/summary, /api/v1/products
│   │   │   ├── collaboration.py    # Shortlists, items, comments, decision_records
│   │   │   ├── inference.py        # Flow B: /inference/new-product, /inference/what-if
│   │   │   └── admin_and_reports.py# S03, S04, S12 CSV export, S13 Admin
│   │   └── services/
│   │       ├── dss_engine.py       # 11-component shared DSS Engine (COLLECT + CP-20)
│   │       ├── ml_inference.py     # Load .joblib (sklearn 1.6.1), no auto-refit
│   │       └── etl_loader.py       # Idempotent loader V3.1.0 + 6/6 KPI check
│   ├── tests/
│   │   └── test_dss_v1.py          # Pytest integration tests (5/5 PASSED)
│   └── alembic/                    # Migrations (to harden CP-29..CP-36)
└── frontend/
    └── src/
        ├── App.tsx                 # Auth gate + RBAC nav + S01 Dashboard
        └── components/
            ├── ShortlistPanel.tsx          # S06 + S11
            ├── FlowBPanel.tsx              # S09 + S10
            ├── CatalogAndClustersPanel.tsx # S02 + S03 + S04
            └── AdminAndReportsPanel.tsx    # S12 + S13
```

---

## 3. Biến môi trường mẫu (`.env.example` — **không commit `.env` thật**)

```env
DATABASE_URL=postgresql+psycopg://hasaki_user:CHANGE_ME@localhost:5432/hasaki_dss
JWT_SECRET_KEY=CHANGE_ME_TO_STRONG_RANDOM_SECRET
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=480
ACTIVE_RUN_ID=RUN_20261224_233851_HN_SITE_DEFAULT
MODEL_VERSION=V3.1.0
MODEL_ARTIFACT_DIR=./artifacts/models
CORS_ORIGINS=http://localhost:5173
```

---

## 4. Yêu cầu phi chức năng (NFR) & Nguyên tắc kỹ thuật cho OpenCode + DeepSeek
- **Bảo mật:** Mọi endpoint nghiệp vụ trừ `/health` và `/api/v1/auth/login` bắt buộc xác thực JWT (`401`) và kiểm tra RBAC (`403`). Tuyệt đối không cho upload `.joblib` từ client.
- **Tính toàn vẹn & Idempotency:** Script `etl_loader.py` chạy lại nhiều lần không nhân bản SKU; kích hoạt version mới trong 1 atomic transaction và rollback khi sai schema/checksum.
- **Concurrency:** Optimistic locking bằng cột `version` trên bảng `shortlists` (`HTTP 409` khi conflict — `CP-35`).
- **Fail-safe ML (`CP-02`):** Lỗi load `.joblib` chỉ khóa Luồng B (`503`), không sập backend và không tự động `refit`.
- **Hiệu năng mục tiêu:** Truy vấn Luồng A `< 1s` với `6.953` SKU nhờ index theo `(run_id, category_code)`, `(run_id, stock_status)`, `(run_id, similarity_level)`.
- **Ghi chú Windows PowerShell 5.1:** Không dùng cú pháp heredoc Linux `python - << 'EOF'`; dùng `@' ... '@ | Set-Content` hoặc chạy file `.py`.
