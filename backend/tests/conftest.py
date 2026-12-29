"""Pytest bootstrap — forces every test to run against `hasaki_dss_test`.

Must be imported before `app.main` / `app.core.config` so Settings picks up the
test database. Never allow tests to touch the operational `hasaki_dss` DB.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

TEST_DB_NAME = "hasaki_dss_test"


def _read_dotenv() -> dict[str, str]:
    env_path = ROOT / ".env"
    out: dict[str, str] = {}
    if env_path.exists():
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            out[key.strip()] = val.strip().strip('"').strip("'")
    return out


def _test_database_url() -> str:
    file_vals = _read_dotenv()
    url = os.environ.get("DATABASE_URL") or file_vals.get("DATABASE_URL") or (
        "postgresql+psycopg://hasaki:hasaki_dev_change_me@localhost:5432/hasaki_dss"
    )
    # Replace final database name segment with the dedicated test database.
    base, _, _old = url.rpartition("/")
    test_url = f"{base}/{TEST_DB_NAME}"
    if re.search(r"/hasaki_dss$", url):
        test_url = re.sub(r"/hasaki_dss$", f"/{TEST_DB_NAME}", url)
    return test_url


# ── Environment must be finalised BEFORE importing app.core.config ──────────
os.environ["ENVIRONMENT"] = "test"
_file_vals = _read_dotenv()
for _key in ("JWT_SECRET_KEY", "ACTIVE_RUN_ID", "SEED_CAT_PASSWORD", "SEED_MKT_PASSWORD", "SEED_ADMIN_PASSWORD"):
    if not os.environ.get(_key) and _file_vals.get(_key):
        os.environ[_key] = _file_vals[_key]
SEED_CAT_PASSWORD = os.environ.get("SEED_CAT_PASSWORD") or "Hasaki@123"
SEED_MKT_PASSWORD = os.environ.get("SEED_MKT_PASSWORD") or "Hasaki@123"
SEED_ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD") or "Admin@123"
os.environ["DATABASE_URL"] = _test_database_url()
_art = os.environ.get("ARTIFACTS_DIR") or _file_vals.get("ARTIFACTS_DIR") or str(ROOT / "artifacts_v31")
_art_path = Path(_art)
if not _art_path.is_absolute():
    _art_path = (ROOT / _art_path).resolve()
os.environ["ARTIFACTS_DIR"] = str(_art_path)
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

if TEST_DB_NAME not in os.environ["DATABASE_URL"]:
    raise RuntimeError(f"Tests must use {TEST_DB_NAME}, got {os.environ['DATABASE_URL']!r}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402

from app.db.models import (  # noqa: E402
    AuditLog,
    CategoryRef,
    CategoryVersionThreshold,
    DataRun,
    DecisionRecord,
    DecisionResult,
    ModelArtifactVersion,
    NewProductEvaluation,
    RecommendationAlternative,
    RuleEvidence,
    Shortlist,
    ShortlistComment,
    ShortlistItem,
    User,
    WhatIfScenario,
)
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ml_inference import clear_model_cache  # noqa: E402

# Hard guard: abort collection if somehow pointed at the operational DB.
with engine.connect() as _conn:
    _dbname = _conn.execute(text("SELECT current_database()")).scalar()
if _dbname != TEST_DB_NAME:
    raise RuntimeError(f"Refusing to run tests on database {_dbname!r}; expected {TEST_DB_NAME!r}")

client = TestClient(app)

BASELINE_TABLES = [
    ("rule_evidence", RuleEvidence),
    ("decision_records", DecisionRecord),
    ("recommendation_alternatives", RecommendationAlternative),
    ("decision_results", DecisionResult),
    ("shortlist_comments", ShortlistComment),
    ("shortlist_items", ShortlistItem),
    ("shortlists", Shortlist),
    ("new_product_evaluations", NewProductEvaluation),
    ("what_if_scenarios", WhatIfScenario),
    ("audit_logs", AuditLog),
    ("users", User),
]


def _max_ids() -> dict[str, int]:
    with SessionLocal() as db:
        out = {}
        for table, model in BASELINE_TABLES:
            out[table] = int(db.scalar(select(func.coalesce(func.max(model.id), 0))) or 0)
        out["data_runs"] = 0
        return out


_BASELINE_MAX = _max_ids()
_BASELINE_RUNS: dict[str, str] = {}
with SessionLocal() as _db:
    _BASELINE_RUNS = {r.run_id: r.status for r in _db.scalars(select(DataRun)).all()}
    _BASELINE_MODELS = {m.model_version for m in _db.scalars(select(ModelArtifactVersion)).all()}
    _BASELINE_CATEGORIES = {c.category_code for c in _db.scalars(select(CategoryRef)).all()}
    _BASELINE_THRESHOLDS = {
        (t.run_id, t.model_version, t.category_code)
        for t in _db.scalars(select(CategoryVersionThreshold)).all()
    }


@pytest.fixture(autouse=True)
def _restore_db_after_each_test():
    """Remove rows created by each test so the test DB stays deterministic."""
    yield
    clear_model_cache()
    with SessionLocal() as db:
        for table, model in BASELINE_TABLES:
            db.query(model).filter(model.id > _BASELINE_MAX[table]).delete(synchronize_session=False)
        for run_id in list(db.scalars(select(DataRun.run_id)).all()):
            if run_id not in _BASELINE_RUNS:
                run = db.get(DataRun, run_id)
                if run is not None:
                    db.delete(run)
                db.flush()
        for run_id, status in _BASELINE_RUNS.items():
            run = db.get(DataRun, run_id)
            if run is not None and run.status != status:
                run.status = status
        for mv in db.scalars(select(ModelArtifactVersion)).all():
            if mv.model_version not in _BASELINE_MODELS:
                db.delete(mv)
        db.flush()
        mv = db.get(ModelArtifactVersion, "V3.1.0")
        if mv is not None and mv.status != "READY":
            mv.status = "READY"
        for th in db.scalars(select(CategoryVersionThreshold)).all():
            if (th.run_id, th.model_version, th.category_code) not in _BASELINE_THRESHOLDS:
                db.delete(th)
        for c in db.scalars(select(CategoryRef)).all():
            if c.category_code not in _BASELINE_CATEGORIES:
                db.delete(c)
        db.commit()


@pytest.fixture(scope="session")
def test_client() -> TestClient:
    return client


def login(username: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth_headers(username: str, password: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {login(username, password)}"}


@pytest.fixture(scope="session")
def cat_headers() -> dict[str, str]:
    return auth_headers("cat_manager", SEED_CAT_PASSWORD)


@pytest.fixture(scope="session")
def mkt_headers() -> dict[str, str]:
    return auth_headers("mkt_manager", SEED_MKT_PASSWORD)


@pytest.fixture(scope="session")
def admin_headers() -> dict[str, str]:
    return auth_headers("admin", SEED_ADMIN_PASSWORD)
