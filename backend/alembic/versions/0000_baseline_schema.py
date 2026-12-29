"""Baseline V3.1 schema (12 core tables) — enables `alembic upgrade head` on an empty database.

Revision ID: 0000_baseline_schema
Revises:
Create Date: 2026-12-26

All statements are idempotent (`IF NOT EXISTS`) so this revision is also safe on databases where
the V3.1 baseline tables were created outside Alembic. Columns introduced later by
`0001_cp29_36` / `0002_backfill_v31` are intentionally NOT created here.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0000_baseline_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def sql(stmt: str) -> None:
    op.execute(sa.text(stmt))


def upgrade() -> None:
    # ── Core RBAC / reference tables ─────────────────────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(64) NOT NULL,
            full_name VARCHAR(128) NOT NULL,
            role VARCHAR(32) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_users_role CHECK (role IN ('CATEGORY_MANAGER', 'MARKETING_MANAGER', 'ADMINISTRATOR'))
        )
        """
    )
    sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)")

    # Legacy V3.1 had a category-level q80_threshold column; 0002 drops it after backfill.
    sql(
        """
        CREATE TABLE IF NOT EXISTS categories (
            category_code VARCHAR(16) PRIMARY KEY,
            category_name VARCHAR(128) NOT NULL,
            q80_threshold DOUBLE PRECISION
        )
        """
    )

    sql(
        """
        CREATE TABLE IF NOT EXISTS data_runs (
            run_id VARCHAR(64) PRIMARY KEY,
            schema_version VARCHAR(16) NOT NULL,
            region VARCHAR(64) NOT NULL,
            status VARCHAR(24) NOT NULL,
            started_at TIMESTAMPTZ,
            ended_at TIMESTAMPTZ,
            manifest_json JSON,
            activated_at TIMESTAMPTZ
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_data_runs_status ON data_runs (status)")

    sql(
        """
        CREATE TABLE IF NOT EXISTS model_artifact_versions (
            model_version VARCHAR(32) PRIMARY KEY,
            sklearn_version VARCHAR(16) NOT NULL,
            best_threshold_f1 DOUBLE PRECISION NOT NULL,
            similarity_p50 DOUBLE PRECISION NOT NULL,
            similarity_p75 DOUBLE PRECISION NOT NULL,
            metadata_json JSON NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    # ── Catalog & precomputed Flow A tables ──────────────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS product_skus (
            product_id VARCHAR(32) PRIMARY KEY,
            product_name VARCHAR(512) NOT NULL,
            brand_name VARCHAR(128),
            category_code VARCHAR(16) NOT NULL REFERENCES categories(category_code),
            product_url TEXT
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_product_skus_brand_name ON product_skus (brand_name)")
    sql("CREATE INDEX IF NOT EXISTS ix_product_skus_category_code ON product_skus (category_code)")

    sql(
        """
        CREATE TABLE IF NOT EXISTS product_snapshots (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id) ON DELETE CASCADE,
            product_id VARCHAR(32) NOT NULL REFERENCES product_skus(product_id) ON DELETE CASCADE,
            split_set VARCHAR(16) NOT NULL,
            stock_status VARCHAR(24) NOT NULL,
            sale_price_num DOUBLE PRECISION,
            market_price_num DOUBLE PRECISION,
            discount_percent DOUBLE PRECISION,
            monthly_sold_num DOUBLE PRECISION,
            is_best_seller_q80 BOOLEAN NOT NULL,
            has_gift BOOLEAN,
            has_promo_text_clean BOOLEAN,
            deep_discount_30pct BOOLEAN,
            is_combo_pack BOOLEAN,
            is_clearance_sale BOOLEAN,
            cluster_t1 INTEGER,
            cluster_t2 VARCHAR(32),
            CONSTRAINT uq_snapshot_run_product UNIQUE (run_id, product_id),
            CONSTRAINT ck_snapshot_split CHECK (split_set IN ('TRAIN', 'TEST')),
            CONSTRAINT ck_snapshot_stock CHECK (stock_status IN ('IN_STOCK', 'OUT_OF_STOCK'))
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_product_snapshots_cluster_t1 ON product_snapshots (cluster_t1)")
    sql(
        "CREATE INDEX IF NOT EXISTS ix_snapshot_run_stock_bs "
        "ON product_snapshots (run_id, stock_status, is_best_seller_q80)"
    )

    sql(
        """
        CREATE TABLE IF NOT EXISTS sku_predictions (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id) ON DELETE CASCADE,
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version),
            product_id VARCHAR(32) NOT NULL REFERENCES product_skus(product_id) ON DELETE CASCADE,
            eval_source VARCHAR(24) NOT NULL,
            similarity_score_oof DOUBLE PRECISION NOT NULL,
            similarity_level VARCHAR(16) NOT NULL,
            CONSTRAINT ck_pred_sim_level CHECK (similarity_level IN ('LOW', 'MEDIUM', 'HIGH')),
            CONSTRAINT uq_pred_run_model_product UNIQUE (run_id, model_version, product_id),
            CONSTRAINT uq_pred_run_product UNIQUE (run_id, product_id)
        )
        """
    )

    sql(
        """
        CREATE TABLE IF NOT EXISTS apriori_rules (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id) ON DELETE CASCADE,
            rule_id VARCHAR(24) NOT NULL,
            category_code VARCHAR(16) NOT NULL REFERENCES categories(category_code),
            strategy VARCHAR(64) NOT NULL,
            antecedents TEXT NOT NULL,
            consequents TEXT NOT NULL,
            support DOUBLE PRECISION NOT NULL,
            confidence DOUBLE PRECISION NOT NULL,
            lift DOUBLE PRECISION NOT NULL,
            test_lift DOUBLE PRECISION,
            rule_tier VARCHAR(24) NOT NULL,
            test_stability VARCHAR(32) NOT NULL,
            CONSTRAINT uq_rule_run_ruleid UNIQUE (run_id, rule_id),
            CONSTRAINT ck_rule_tier CHECK (rule_tier IN ('MAIN_RULE', 'EXPLORATORY')),
            CONSTRAINT ck_rule_stability CHECK (test_stability IN ('STABLE_ON_TEST', 'DIRECTION_FLIP_ON_TEST'))
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_apriori_rules_category_code ON apriori_rules (category_code)")

    # ── Collaboration / decision / audit ─────────────────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS shortlists (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id),
            title VARCHAR(200) NOT NULL,
            status VARCHAR(24) NOT NULL,
            created_by_id INTEGER NOT NULL REFERENCES users(id),
            note TEXT,
            version INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_shortlist_status CHECK (
                status IN ('DRAFT', 'SHARED', 'IN_REVIEW', 'NEEDS_INFO', 'COMPLETED', 'ARCHIVED')
            )
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_shortlists_status ON shortlists (status)")

    sql(
        """
        CREATE TABLE IF NOT EXISTS shortlist_items (
            id SERIAL PRIMARY KEY,
            shortlist_id INTEGER NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
            product_id VARCHAR(32) NOT NULL REFERENCES product_skus(product_id),
            mkt_note TEXT,
            added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_shortlist_product UNIQUE (shortlist_id, product_id)
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_shortlist_items_shortlist_id ON shortlist_items (shortlist_id)")

    sql(
        """
        CREATE TABLE IF NOT EXISTS decision_records (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id),
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version),
            product_id VARCHAR(32) NOT NULL REFERENCES product_skus(product_id),
            shortlist_id INTEGER REFERENCES shortlists(id) ON DELETE SET NULL,
            objective VARCHAR(48) NOT NULL,
            option_group VARCHAR(24) NOT NULL,
            selected_rule_id VARCHAR(24),
            evidence_json JSON NOT NULL,
            rationale TEXT,
            decided_by_id INTEGER NOT NULL REFERENCES users(id),
            decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_decision_objective CHECK (
                objective IN (
                    'PORTFOLIO_ANALYSIS', 'POTENTIAL_SKU_DISCOVERY', 'PROMOTION_SELECTION',
                    'NEW_PRODUCT_EVALUATION', 'WHAT_IF_ANALYSIS'
                )
            ),
            CONSTRAINT ck_decision_option_group CHECK (
                option_group IN ('BLOCKED', 'REFERENCE_ONLY', 'NEEDS_DATA', 'PRIORITY')
            )
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_decision_records_product_id ON decision_records (product_id)")

    sql(
        """
        CREATE TABLE IF NOT EXISTS audit_logs (
            id SERIAL PRIMARY KEY,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            action VARCHAR(64) NOT NULL,
            entity_type VARCHAR(64) NOT NULL,
            entity_id VARCHAR(128),
            detail_json JSON,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs (action)")


def downgrade() -> None:
    # DESTRUCTIVE: downgrading to base drops all baseline tables (including history).
    # Never run against an operational database without a verified backup.
    for tbl in (
        "audit_logs",
        "decision_records",
        "shortlist_items",
        "shortlists",
        "apriori_rules",
        "sku_predictions",
        "product_snapshots",
        "product_skus",
        "model_artifact_versions",
        "data_runs",
        "categories",
        "users",
    ):
        sql(f"DROP TABLE IF EXISTS {tbl} CASCADE")
