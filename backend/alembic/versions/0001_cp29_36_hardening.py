"""CP-29..CP-36 database hardening (idempotent on existing V3.1 baseline).

Revision ID: 0001_cp29_36
Revises:
Create Date: 2026-12-25
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_cp29_36"
down_revision: Union[str, None] = "0000_baseline_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def sql(stmt: str) -> None:
    op.execute(sa.text(stmt))


def upgrade() -> None:
    # ── Columns (idempotent) ────────────────────────────────────────────────
    sql("ALTER TABLE data_runs ALTER COLUMN status SET DEFAULT 'STAGING'")
    sql("ALTER TABLE model_artifact_versions ADD COLUMN IF NOT EXISTS status VARCHAR(24) NOT NULL DEFAULT 'READY'")
    sql("ALTER TABLE model_artifact_versions ADD COLUMN IF NOT EXISTS checksum_sha256 VARCHAR(64)")
    sql("ALTER TABLE product_skus ADD COLUMN IF NOT EXISTS sku VARCHAR(64)")
    sql("ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS category_code VARCHAR(16)")
    sql("ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS has_deal BOOLEAN")
    sql("ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS deal_progress_raw DOUBLE PRECISION")
    sql("ALTER TABLE apriori_rules ADD COLUMN IF NOT EXISTS scope VARCHAR(32)")
    sql("ALTER TABLE apriori_rules ADD COLUMN IF NOT EXISTS model_version VARCHAR(32)")
    sql("ALTER TABLE shortlist_items ADD COLUMN IF NOT EXISTS item_status VARCHAR(24) NOT NULL DEFAULT 'PENDING'")
    sql("ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS result_id INTEGER")
    sql("ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS selected_alternative_id INTEGER")
    sql("ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS decision_status VARCHAR(24) NOT NULL DEFAULT 'SELECTED'")
    sql("ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS score_source VARCHAR(24) NOT NULL DEFAULT 'OOF_TRAIN'")
    sql("ALTER TABLE decision_records ADD COLUMN IF NOT EXISTS note TEXT")

    # ── CP-30: versioned Q80 thresholds ─────────────────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS category_version_thresholds (
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id) ON DELETE CASCADE,
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version) ON DELETE CASCADE,
            category_code VARCHAR(16) NOT NULL REFERENCES categories(category_code),
            q80_threshold DOUBLE PRECISION,
            PRIMARY KEY (run_id, model_version, category_code)
        )
        """
    )

    # ── CP-27/CP-29: shortlist comments + item status ───────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS shortlist_comments (
            id SERIAL PRIMARY KEY,
            shortlist_id INTEGER NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
            product_id VARCHAR(32) REFERENCES product_skus(product_id),
            author_id INTEGER NOT NULL REFERENCES users(id),
            body TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_comment_body_nonempty CHECK (length(trim(body)) > 0)
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_shortlist_comments_shortlist_id ON shortlist_comments (shortlist_id)")
    sql(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_shortlist_item_status') THEN
                ALTER TABLE shortlist_items ADD CONSTRAINT ck_shortlist_item_status
                CHECK (item_status IN ('PENDING','IN_REVIEW','NEEDS_INFO','DECIDED','REJECTED','ON_HOLD'));
            END IF;
        END $$;
        """
    )

    # ── CP-12/CP-29/CP-33: Decision result hierarchy ────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS decision_results (
            id SERIAL PRIMARY KEY,
            objective VARCHAR(48) NOT NULL,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id),
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version),
            product_id VARCHAR(32) REFERENCES product_skus(product_id),
            shortlist_id INTEGER REFERENCES shortlists(id) ON DELETE SET NULL,
            score_source VARCHAR(24) NOT NULL,
            created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            result_json JSON,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_result_objective CHECK (objective IN ('PORTFOLIO_ANALYSIS','POTENTIAL_SKU_DISCOVERY','PROMOTION_SELECTION','NEW_PRODUCT_EVALUATION','WHAT_IF_ANALYSIS')),
            CONSTRAINT ck_result_score_source CHECK (score_source IN ('OOF_TRAIN','TEST','LIVE_INFERENCE','SCENARIO'))
        )
        """
    )
    sql(
        """
        CREATE TABLE IF NOT EXISTS recommendation_alternatives (
            id SERIAL PRIMARY KEY,
            result_id INTEGER NOT NULL REFERENCES decision_results(id) ON DELETE CASCADE,
            alternative_group VARCHAR(24) NOT NULL,
            option_group VARCHAR(24) NOT NULL,
            rule_id VARCHAR(24),
            rank_order INTEGER NOT NULL DEFAULT 1,
            match_status VARCHAR(24),
            reason TEXT,
            alternative_json JSON,
            CONSTRAINT uq_alt_result_id UNIQUE (result_id, id),
            CONSTRAINT ck_alt_option_group CHECK (option_group IN ('BLOCKED','REFERENCE_ONLY','NEEDS_DATA','PRIORITY')),
            CONSTRAINT ck_alt_group CHECK (alternative_group IN ('PRIORITY','CONDITIONAL','REFERENCE_ONLY','NOT_APPLICABLE'))
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_recommendation_alternatives_result_id ON recommendation_alternatives (result_id)")
    sql(
        """
        CREATE TABLE IF NOT EXISTS rule_evidence (
            id SERIAL PRIMARY KEY,
            alternative_id INTEGER NOT NULL REFERENCES recommendation_alternatives(id) ON DELETE CASCADE,
            rule_id VARCHAR(24) NOT NULL,
            evidence_json JSON NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_rule_evidence_alternative_id ON rule_evidence (alternative_id)")

    # ── CP-32: Persistence for Flow B ───────────────────────────────────────
    sql(
        """
        CREATE TABLE IF NOT EXISTS new_product_evaluations (
            id SERIAL PRIMARY KEY,
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id),
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version),
            created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            product_name VARCHAR(256) NOT NULL,
            category_code VARCHAR(16) NOT NULL REFERENCES categories(category_code),
            score_source VARCHAR(24) NOT NULL DEFAULT 'LIVE_INFERENCE',
            is_best_seller_q80 BOOLEAN NULL,
            similarity_score DOUBLE PRECISION,
            similarity_level VARCHAR(16),
            cluster_t1 INTEGER,
            cluster_t2 VARCHAR(32),
            input_json JSON NOT NULL,
            derived_json JSON,
            result_json JSON,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_new_product_score_source CHECK (score_source = 'LIVE_INFERENCE'),
            CONSTRAINT ck_new_product_bs_null CHECK (is_best_seller_q80 IS NULL),
            CONSTRAINT ck_new_product_sim_level CHECK (similarity_level IN ('LOW','MEDIUM','HIGH') OR similarity_level IS NULL)
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_new_product_evaluations_category_code ON new_product_evaluations (category_code)")
    sql(
        """
        CREATE TABLE IF NOT EXISTS what_if_scenarios (
            id SERIAL PRIMARY KEY,
            product_id VARCHAR(32) NOT NULL REFERENCES product_skus(product_id),
            run_id VARCHAR(64) NOT NULL REFERENCES data_runs(run_id),
            model_version VARCHAR(32) NOT NULL REFERENCES model_artifact_versions(model_version),
            created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            input_json JSON NOT NULL,
            baseline_json JSON NOT NULL,
            scenario_json JSON NOT NULL,
            delta_json JSON NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_what_if_scenarios_product_id ON what_if_scenarios (product_id)")

    # ── CP-31/CP-36: status enums & single ACTIVE run ───────────────────────
    sql(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_data_runs_status') THEN
                ALTER TABLE data_runs DROP CONSTRAINT ck_data_runs_status;
            END IF;
            ALTER TABLE data_runs ADD CONSTRAINT ck_data_runs_status
            CHECK (status IN ('STAGING','VALIDATED','ACTIVE','ARCHIVED','FAILED'));
        END $$;
        """
    )
    sql("CREATE UNIQUE INDEX IF NOT EXISTS uq_single_active_run ON data_runs ((status)) WHERE status = 'ACTIVE'")
    sql(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_model_status') THEN
                ALTER TABLE model_artifact_versions ADD CONSTRAINT ck_model_status
                CHECK (status IN ('READY','UNAVAILABLE','DEPRECATED'));
            END IF;
        END $$;
        """
    )

    # ── CP-30/DV-01: price checks + snapshot category index ─────────────────
    sql(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_price_positive') THEN
                ALTER TABLE product_snapshots ADD CONSTRAINT ck_price_positive CHECK (sale_price_num > 0);
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_market_ge_sale') THEN
                ALTER TABLE product_snapshots ADD CONSTRAINT ck_market_ge_sale
                CHECK (market_price_num IS NULL OR market_price_num >= sale_price_num);
            END IF;
        END $$;
        """
    )
    sql("CREATE INDEX IF NOT EXISTS idx_snap_run_cat_stock ON product_snapshots (run_id, category_code, stock_status)")
    sql("CREATE INDEX IF NOT EXISTS ix_pred_run_level ON sku_predictions (run_id, similarity_level)")
    sql(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_pred_run_model_product') THEN
                ALTER TABLE sku_predictions ADD CONSTRAINT uq_pred_run_model_product
                UNIQUE (run_id, model_version, product_id);
            END IF;
        END $$;
        """
    )

    # ── CP-33: decision status / score source / composite FK ────────────────
    sql(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_decision_status') THEN
                ALTER TABLE decision_records ADD CONSTRAINT ck_decision_status
                CHECK (decision_status IN ('SELECTED','REJECTED','ON_HOLD','NEEDS_INFO'));
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_decision_score_source') THEN
                ALTER TABLE decision_records ADD CONSTRAINT ck_decision_score_source
                CHECK (score_source IN ('OOF_TRAIN','TEST','LIVE_INFERENCE','SCENARIO'));
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_decision_result') THEN
                ALTER TABLE decision_records ADD CONSTRAINT fk_decision_result
                FOREIGN KEY (result_id) REFERENCES decision_results(id) ON DELETE SET NULL;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_decision_selected_alternative') THEN
                ALTER TABLE decision_records ADD CONSTRAINT fk_decision_selected_alternative
                FOREIGN KEY (result_id, selected_alternative_id)
                REFERENCES recommendation_alternatives(result_id, id);
            END IF;
        END $$;
        """
    )
    sql("CREATE INDEX IF NOT EXISTS ix_decision_records_decided_at ON decision_records (decided_at)")
    sql("CREATE INDEX IF NOT EXISTS ix_shortlists_created_by_id ON shortlists (created_by_id)")


def downgrade() -> None:
    # Non-destructive downgrade: drop only objects introduced by this revision.
    # Data columns are intentionally retained to avoid losing historical decisions.
    for idx in (
        "ix_shortlists_created_by_id",
        "ix_decision_records_decided_at",
        "idx_snap_run_cat_stock",
        "uq_single_active_run",
    ):
        sql(f"DROP INDEX IF EXISTS {idx}")
    for tbl in (
        "what_if_scenarios",
        "new_product_evaluations",
        "rule_evidence",
        "recommendation_alternatives",
        "decision_results",
        "shortlist_comments",
        "category_version_thresholds",
    ):
        sql(f"DROP TABLE IF EXISTS {tbl} CASCADE")
