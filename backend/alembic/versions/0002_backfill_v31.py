"""Backfill V3.1 metadata + fix Apriori Scope normalization (DEF-001).

Reads canonical artifacts from ARTIFACTS_DIR (default <repo>/artifacts_v31) and
updates existing rows in place without deleting snapshots, shortlists or decisions.

Revision ID: 0002_backfill_v31
Revises: 0001_cp29_36
Create Date: 2026-12-25
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence, Union

import pandas as pd
from alembic import op
import sqlalchemy as sa

revision: str = "0002_backfill_v31"
down_revision: Union[str, None] = "0001_cp29_36"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROOT_DIR = Path(__file__).resolve().parents[3]
VALID_CATS = {"C4", "C23", "C96", "C12", "C103", "C2049", "C156"}


def _artifacts_dir() -> Path:
    raw = os.environ.get("ARTIFACTS_DIR")
    if not raw:
        env_file = ROOT_DIR / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("ARTIFACTS_DIR="):
                    raw = line.split("=", 1)[1].strip()
                    break
    p = Path(raw) if raw else ROOT_DIR / "artifacts_v31"
    return p if p.is_absolute() else (ROOT_DIR / p).resolve()


def norm_scope(raw: Any) -> tuple[str, str]:
    """Return (raw_scope, normalized_category_code)."""
    scope = str(raw or "").strip().upper()
    if scope in ("ALL", "ALL_TRAIN"):
        return ("ALL_TRAIN" if scope == "ALL" else scope), "ALL"
    if scope.startswith("CAT_C"):
        code = "C" + scope[len("CAT_C") :]
    elif scope.startswith("CAT_"):
        code = scope[len("CAT_") :]
    else:
        code = scope
    if code not in VALID_CATS:
        raise ValueError(f"Invalid Apriori Scope in canonical CSV: {raw!r}")
    return scope, code


def _norm_id(val: Any) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip()
    return s[:-2] if s.endswith(".0") else s


def _opt_bool(val: Any) -> bool | None:
    if pd.isna(val):
        return None
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None


def _opt_float(val: Any) -> float | None:
    if pd.isna(val):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _parse_dt(val: Any) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val))
    except ValueError:
        return None


def _sha256_models(model_dir: Path) -> str | None:
    import hashlib

    files = ["dt_model.joblib", "kmeans_t1.joblib", "kmeans_t2.joblib", "scaler_t1.joblib"]
    if not all((model_dir / f).exists() for f in files):
        return None
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(f.encode("utf-8"))
        h.update((model_dir / f).read_bytes())
    return h.hexdigest()


def upgrade() -> None:
    bind = op.get_bind()
    art = _artifacts_dir()
    data_dir = art / "data"
    model_dir = art / "models"
    if not data_dir.exists() or not model_dir.exists():
        raise RuntimeError(f"Canonical artifacts not found at {art}")

    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    meta = json.loads((model_dir / "model_metadata.json").read_text(encoding="utf-8"))
    run_id = str(manifest["Run_ID"])
    model_version = str(meta["model_version"])

    # 1) DataRun metadata & ModelArtifactVersion status/checksum
    bind.execute(
        sa.text(
            """
            UPDATE data_runs
               SET status = 'ACTIVE',
                   manifest_json = CAST(:manifest AS json),
                   started_at = COALESCE(started_at, :started_at),
                   ended_at = COALESCE(ended_at, :ended_at),
                   activated_at = COALESCE(activated_at, now())
             WHERE run_id = :run_id
            """
        ),
        {
            "manifest": json.dumps(manifest, ensure_ascii=False),
            "started_at": _parse_dt(manifest.get("Started_At")),
            "ended_at": _parse_dt(manifest.get("Ended_At")),
            "run_id": run_id,
        },
    )
    bind.execute(
        sa.text(
            """
            UPDATE model_artifact_versions
               SET status = 'READY',
                   checksum_sha256 = COALESCE(:checksum, checksum_sha256)
             WHERE model_version = :model_version
            """
        ),
        {"checksum": _sha256_models(model_dir), "model_version": model_version},
    )

    cleaned = pd.read_csv(data_dir / "2_preprocessing_Hasaki_Cleaned.csv")
    feat = pd.read_csv(data_dir / "2c_model_ready_features.csv")
    rules = pd.read_csv(data_dir / "3c_apriori_rules.csv", encoding="utf-8-sig")
    for df in (cleaned, feat):
        df["Product_ID"] = df["Product_ID"].apply(_norm_id)

    # 2) product_skus.sku backfill (skipped on a brand-new empty DB; ETL loads values afterwards)
    sku_count = int(bind.execute(sa.text("SELECT count(*) FROM product_skus")).scalar_one())
    if sku_count > 0:
        sku_rows = cleaned[["Product_ID", "SKU"]].drop_duplicates(subset=["Product_ID"])
        if len(sku_rows) != sku_count:
            raise RuntimeError("Cleaned CSV does not cover all product_skus rows; refusing partial migration.")
        sku_data = [{"pid": r.Product_ID, "sku": _norm_id(r.SKU)} for r in sku_rows.itertuples(index=False)]
        bind.execute(sa.text("UPDATE product_skus SET sku = :sku WHERE product_id = :pid"), sku_data)
        missing_sku = bind.execute(sa.text("SELECT count(*) FROM product_skus WHERE sku IS NULL OR sku = ''")).scalar_one()
        dup_sku = bind.execute(
            sa.text("SELECT count(*) FROM (SELECT sku FROM product_skus GROUP BY sku HAVING count(*) > 1) t")
        ).scalar_one()
        if missing_sku or dup_sku:
            raise RuntimeError(f"SKU backfill invalid: missing={missing_sku}, duplicate={dup_sku}")
    bind.execute(sa.text("ALTER TABLE product_skus ALTER COLUMN sku SET NOT NULL"))
    bind.execute(sa.text("CREATE UNIQUE INDEX IF NOT EXISTS ix_product_skus_sku ON product_skus (sku)"))

    # 3) product_snapshots category_code + deal fields backfill (skip data updates on empty DB)
    snap_count = int(bind.execute(sa.text("SELECT count(*) FROM product_snapshots")).scalar_one())
    if snap_count > 0:
        feat_cols = ["Product_ID", "Category_L1", "Has_Deal", "Deal_Progress_Raw"]
        snap_src = feat[feat_cols].drop_duplicates(subset=["Product_ID"])
        snap_data = [
            {
                "pid": r.Product_ID,
                "category_code": str(r.Category_L1),
                "has_deal": _opt_bool(r.Has_Deal),
                "deal_progress_raw": _opt_float(r.Deal_Progress_Raw),
                "run_id": run_id,
            }
            for r in snap_src.itertuples(index=False)
        ]
        bind.execute(
            sa.text(
                """
                UPDATE product_snapshots
                   SET category_code = :category_code,
                       has_deal = :has_deal,
                       deal_progress_raw = :deal_progress_raw
                 WHERE run_id = :run_id AND product_id = :pid
                """
            ),
            snap_data,
        )
        missing_cat = bind.execute(
            sa.text("SELECT count(*) FROM product_snapshots WHERE category_code IS NULL")
        ).scalar_one()
        if missing_cat:
            raise RuntimeError(f"Snapshot category_code backfill left {missing_cat} NULL rows")
    bind.execute(sa.text("ALTER TABLE product_snapshots ALTER COLUMN category_code SET NOT NULL"))
    bind.execute(
        sa.text(
            """
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_snapshot_category') THEN
                    ALTER TABLE product_snapshots ADD CONSTRAINT fk_snapshot_category
                    FOREIGN KEY (category_code) REFERENCES categories(category_code);
                END IF;
            END $$;
            """
        )
    )

    # 4) apriori_rules scope/model_version normalization (DEF-001; skip data updates on empty DB)
    rule_count = int(bind.execute(sa.text("SELECT count(*) FROM apriori_rules")).scalar_one())
    if rule_count > 0:
        rule_data = []
        for r in rules.itertuples(index=False):
            raw_scope, code = norm_scope(getattr(r, "Scope", None))
            rule_data.append(
                {
                    "run_id": run_id,
                    "rule_id": str(getattr(r, "Rule_ID")).strip(),
                    "scope": raw_scope,
                    "category_code": code,
                    "model_version": model_version,
                }
            )
        bind.execute(
            sa.text(
                """
                UPDATE apriori_rules
                   SET scope = :scope,
                       category_code = :category_code,
                       model_version = :model_version
                 WHERE run_id = :run_id AND rule_id = :rule_id
                """
            ),
            rule_data,
        )
        bad_rules = bind.execute(
            sa.text(
                "SELECT count(*) FROM apriori_rules WHERE run_id = :run_id AND scope IS NOT NULL"
                " AND ((scope = 'ALL_TRAIN' AND category_code <> 'ALL')"
                " OR (scope LIKE 'CAT_%' AND category_code <> substring(scope from 5)))"
            ),
            {"run_id": run_id},
        ).scalar_one()
        if bad_rules:
            raise RuntimeError(f"Rule scope normalization mismatch on {bad_rules} rows")
    bind.execute(sa.text("ALTER TABLE apriori_rules ALTER COLUMN scope SET NOT NULL"))
    bind.execute(sa.text("ALTER TABLE apriori_rules ALTER COLUMN model_version SET NOT NULL"))
    bind.execute(
        sa.text(
            """
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_apriori_rules_model_version') THEN
                    ALTER TABLE apriori_rules ADD CONSTRAINT fk_apriori_rules_model_version
                    FOREIGN KEY (model_version) REFERENCES model_artifact_versions(model_version);
                END IF;
            END $$;
            """
        )
    )

    # 5) CP-30: versioned Q80 thresholds (only when parent run/model rows exist; ETL seeds empty DB), then drop legacy column
    if sku_count > 0 or snap_count > 0 or rule_count > 0:
        for code, q80 in (meta.get("q80_table") or {}).items():
            bind.execute(
                sa.text(
                    """
                    INSERT INTO category_version_thresholds (run_id, model_version, category_code, q80_threshold)
                    VALUES (:run_id, :model_version, :category_code, :q80_threshold)
                    ON CONFLICT (run_id, model_version, category_code)
                    DO UPDATE SET q80_threshold = EXCLUDED.q80_threshold
                    """
                ),
                {
                    "run_id": run_id,
                    "model_version": model_version,
                    "category_code": code,
                    "q80_threshold": float(q80) if q80 is not None else None,
                },
            )
    bind.execute(sa.text("ALTER TABLE categories DROP COLUMN IF EXISTS q80_threshold"))


def downgrade() -> None:
    # Data backfill is intentionally irreversible; schema is retained by design.
    pass
