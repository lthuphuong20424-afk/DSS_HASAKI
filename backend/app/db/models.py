from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "role IN ('CATEGORY_MANAGER', 'MARKETING_MANAGER', 'ADMINISTRATOR')",
            name="ck_users_role",
        ),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(128))
    detail_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DataRun(Base):
    __tablename__ = "data_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="STAGING", index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    manifest_json: Mapped[Optional[dict]] = mapped_column(JSON)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "status IN ('STAGING', 'VALIDATED', 'ACTIVE', 'ARCHIVED', 'FAILED')",
            name="ck_data_runs_status",
        ),
        Index(
            "uq_single_active_run",
            "status",
            unique=True,
            postgresql_where=(func.lower(status) == "active"),
        ),
    )


class ModelArtifactVersion(Base):
    __tablename__ = "model_artifact_versions"

    model_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    sklearn_version: Mapped[str] = mapped_column(String(16), nullable=False)
    best_threshold_f1: Mapped[float] = mapped_column(Float, nullable=False)
    similarity_p50: Mapped[float] = mapped_column(Float, nullable=False)
    similarity_p75: Mapped[float] = mapped_column(Float, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="READY")
    checksum_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "status IN ('READY', 'UNAVAILABLE', 'DEPRECATED')",
            name="ck_model_status",
        ),
    )


class CategoryRef(Base):
    __tablename__ = "categories"

    category_code: Mapped[str] = mapped_column(String(16), primary_key=True)
    category_name: Mapped[str] = mapped_column(String(128), nullable=False)


class CategoryVersionThreshold(Base):
    __tablename__ = "category_version_thresholds"

    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id", ondelete="CASCADE"), primary_key=True)
    model_version: Mapped[str] = mapped_column(
        ForeignKey("model_artifact_versions.model_version", ondelete="CASCADE"), primary_key=True
    )
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.category_code"), primary_key=True)
    q80_threshold: Mapped[Optional[float]] = mapped_column(Float)


class ProductSKU(Base):
    __tablename__ = "product_skus"

    product_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    product_name: Mapped[str] = mapped_column(String(512), nullable=False)
    brand_name: Mapped[Optional[str]] = mapped_column(String(128), index=True)
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.category_code"), nullable=False, index=True)
    product_url: Mapped[Optional[str]] = mapped_column(Text)


class ProductSnapshot(Base):
    __tablename__ = "product_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[str] = mapped_column(ForeignKey("product_skus.product_id", ondelete="CASCADE"), nullable=False)
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.category_code"), nullable=False)
    split_set: Mapped[str] = mapped_column(String(16), nullable=False)
    identity_json: Mapped[Optional[dict]] = mapped_column(JSON)
    stock_status: Mapped[str] = mapped_column(String(24), nullable=False)
    sale_price_num: Mapped[float] = mapped_column(Float, nullable=False)
    market_price_num: Mapped[Optional[float]] = mapped_column(Float)
    discount_percent: Mapped[Optional[float]] = mapped_column(Float)
    monthly_sold_num: Mapped[Optional[float]] = mapped_column(Float)
    is_best_seller_q80: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_gift: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_promo_text_clean: Mapped[Optional[bool]] = mapped_column(Boolean)
    deep_discount_30pct: Mapped[Optional[bool]] = mapped_column(Boolean)
    is_combo_pack: Mapped[Optional[bool]] = mapped_column(Boolean)
    is_clearance_sale: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_deal: Mapped[Optional[bool]] = mapped_column(Boolean)
    deal_progress_raw: Mapped[Optional[float]] = mapped_column(Float)
    cluster_t1: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    cluster_t2: Mapped[Optional[str]] = mapped_column(String(32))

    __table_args__ = (
        UniqueConstraint("run_id", "product_id", name="uq_snapshot_run_product"),
        CheckConstraint("split_set IN ('TRAIN', 'TEST')", name="ck_snapshot_split"),
        CheckConstraint("stock_status IN ('IN_STOCK', 'OUT_OF_STOCK')", name="ck_snapshot_stock"),
        CheckConstraint("sale_price_num > 0", name="ck_price_positive"),
        CheckConstraint(
            "market_price_num IS NULL OR market_price_num >= sale_price_num",
            name="ck_market_ge_sale",
        ),
        Index("ix_snapshot_run_stock_bs", "run_id", "stock_status", "is_best_seller_q80"),
        Index("idx_snap_run_cat_stock", "run_id", "category_code", "stock_status"),
    )


class SKUPrediction(Base):
    __tablename__ = "sku_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id", ondelete="CASCADE"), nullable=False)
    model_version: Mapped[str] = mapped_column(ForeignKey("model_artifact_versions.model_version"), nullable=False)
    product_id: Mapped[str] = mapped_column(ForeignKey("product_skus.product_id", ondelete="CASCADE"), nullable=False)
    eval_source: Mapped[str] = mapped_column(String(24), nullable=False)
    similarity_score_oof: Mapped[float] = mapped_column(Float, nullable=False)
    similarity_level: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "model_version", "product_id", name="uq_pred_run_model_product"),
        UniqueConstraint("run_id", "product_id", name="uq_pred_run_product"),
        CheckConstraint("similarity_level IN ('LOW', 'MEDIUM', 'HIGH')", name="ck_pred_sim_level"),
        Index("ix_pred_run_level", "run_id", "similarity_level"),
    )


class AprioriRule(Base):
    __tablename__ = "apriori_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id", ondelete="CASCADE"), nullable=False)
    model_version: Mapped[str] = mapped_column(
        ForeignKey("model_artifact_versions.model_version"), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(24), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="ALL_TRAIN")
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.category_code"), nullable=False, index=True)
    sample_count: Mapped[Optional[int]] = mapped_column(Integer)
    seller_count: Mapped[Optional[int]] = mapped_column(Integer)
    strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    antecedents: Mapped[str] = mapped_column(Text, nullable=False)
    consequents: Mapped[str] = mapped_column(Text, nullable=False)
    support: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    lift: Mapped[float] = mapped_column(Float, nullable=False)
    test_lift: Mapped[Optional[float]] = mapped_column(Float)
    rule_tier: Mapped[str] = mapped_column(String(24), nullable=False)
    test_stability: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "rule_id", name="uq_rule_run_ruleid"),
        CheckConstraint("rule_tier IN ('MAIN_RULE', 'EXPLORATORY')", name="ck_rule_tier"),
        CheckConstraint(
            "test_stability IN ('STABLE_ON_TEST', 'DIRECTION_FLIP_ON_TEST')",
            name="ck_rule_stability",
        ),
    )


class Shortlist(Base):
    __tablename__ = "shortlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT", index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    review_round: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # Optimistic lock (CP-35)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["ShortlistItem"]] = relationship(
        back_populates="shortlist", cascade="all, delete-orphan"
    )
    comments: Mapped[list["ShortlistComment"]] = relationship(
        back_populates="shortlist", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'SHARED', 'IN_REVIEW', 'NEEDS_INFO', 'COMPLETED', 'ARCHIVED')",
            name="ck_shortlist_status",
        ),
    )


class ShortlistItem(Base):
    __tablename__ = "shortlist_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shortlist_id: Mapped[int] = mapped_column(
        ForeignKey("shortlists.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(ForeignKey("product_skus.product_id"), nullable=False)
    decision_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    item_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    mkt_note: Mapped[Optional[str]] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    shortlist: Mapped["Shortlist"] = relationship(back_populates="items")

    __table_args__ = (
        UniqueConstraint("shortlist_id", "product_id", name="uq_shortlist_product"),
        CheckConstraint(
            "item_status IN ('PENDING', 'IN_REVIEW', 'NEEDS_INFO', 'DECIDED', 'REJECTED', 'ON_HOLD')",
            name="ck_shortlist_item_status",
        ),
    )


class ShortlistComment(Base):
    __tablename__ = "shortlist_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shortlist_id: Mapped[int] = mapped_column(
        ForeignKey("shortlists.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("product_skus.product_id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="COMMENT", server_default="COMMENT")
    review_round: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    shortlist: Mapped["Shortlist"] = relationship(back_populates="comments")

    __table_args__ = (CheckConstraint("length(trim(body)) > 0", name="ck_comment_body_nonempty"),)


class DecisionResult(Base):
    __tablename__ = "decision_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    objective: Mapped[str] = mapped_column(String(48), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id"), nullable=False)
    model_version: Mapped[str] = mapped_column(ForeignKey("model_artifact_versions.model_version"), nullable=False)
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("product_skus.product_id"))
    shortlist_id: Mapped[Optional[int]] = mapped_column(ForeignKey("shortlists.id", ondelete="SET NULL"))
    score_source: Mapped[str] = mapped_column(String(24), nullable=False)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    result_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    alternatives: Mapped[list["RecommendationAlternative"]] = relationship(
        back_populates="result", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "objective IN ('PORTFOLIO_ANALYSIS', 'POTENTIAL_SKU_DISCOVERY', 'PROMOTION_SELECTION', 'NEW_PRODUCT_EVALUATION', 'WHAT_IF_ANALYSIS')",
            name="ck_result_objective",
        ),
        CheckConstraint(
            "score_source IN ('OOF_TRAIN', 'TEST', 'LIVE_INFERENCE', 'SCENARIO')",
            name="ck_result_score_source",
        ),
    )


class RecommendationAlternative(Base):
    __tablename__ = "recommendation_alternatives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    result_id: Mapped[int] = mapped_column(
        ForeignKey("decision_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alternative_group: Mapped[str] = mapped_column(String(24), nullable=False)
    option_group: Mapped[str] = mapped_column(String(24), nullable=False)
    rule_id: Mapped[Optional[str]] = mapped_column(String(24))
    rank_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    match_status: Mapped[Optional[str]] = mapped_column(String(24))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    alternative_json: Mapped[Optional[dict]] = mapped_column(JSON)

    result: Mapped["DecisionResult"] = relationship(back_populates="alternatives")
    evidence: Mapped[list["RuleEvidence"]] = relationship(
        back_populates="alternative", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("result_id", "id", name="uq_alt_result_id"),
        CheckConstraint(
            "option_group IN ('BLOCKED', 'REFERENCE_ONLY', 'NEEDS_DATA', 'PRIORITY')",
            name="ck_alt_option_group",
        ),
        CheckConstraint(
            "alternative_group IN ('PRIORITY', 'CONDITIONAL', 'REFERENCE_ONLY', 'NOT_APPLICABLE')",
            name="ck_alt_group",
        ),
    )


class RuleEvidence(Base):
    __tablename__ = "rule_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alternative_id: Mapped[int] = mapped_column(
        ForeignKey("recommendation_alternatives.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    alternative: Mapped["RecommendationAlternative"] = relationship(back_populates="evidence")


class DecisionRecord(Base):
    __tablename__ = "decision_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id"), nullable=False)
    model_version: Mapped[str] = mapped_column(
        ForeignKey("model_artifact_versions.model_version"), nullable=False
    )
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("product_skus.product_id"), nullable=True, index=True)
    evaluation_id: Mapped[Optional[int]] = mapped_column(ForeignKey("new_product_evaluations.id"))
    scenario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("what_if_scenarios.id"))
    shortlist_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("shortlists.id", ondelete="SET NULL")
    )
    result_id: Mapped[Optional[int]] = mapped_column(ForeignKey("decision_results.id", ondelete="SET NULL"))
    selected_alternative_id: Mapped[Optional[int]] = mapped_column(Integer)
    objective: Mapped[str] = mapped_column(String(48), nullable=False)
    option_group: Mapped[str] = mapped_column(String(24), nullable=False)
    decision_status: Mapped[str] = mapped_column(String(24), nullable=False, default="SELECTED")
    score_source: Mapped[str] = mapped_column(String(24), nullable=False, default="OOF_TRAIN")
    selected_rule_id: Mapped[Optional[str]] = mapped_column(String(24))
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    note: Mapped[Optional[str]] = mapped_column(Text)
    decided_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "objective IN ('PORTFOLIO_ANALYSIS', 'POTENTIAL_SKU_DISCOVERY', 'PROMOTION_SELECTION', 'NEW_PRODUCT_EVALUATION', 'WHAT_IF_ANALYSIS')",
            name="ck_decision_objective",
        ),
        CheckConstraint(
            "option_group IN ('BLOCKED', 'REFERENCE_ONLY', 'NEEDS_DATA', 'PRIORITY')",
            name="ck_decision_option_group",
        ),
        CheckConstraint(
            "decision_status IN ('SELECTED', 'REJECTED', 'ON_HOLD', 'NEEDS_INFO')",
            name="ck_decision_status",
        ),
        CheckConstraint(
            "score_source IN ('OOF_TRAIN', 'TEST', 'LIVE_INFERENCE', 'SCENARIO')",
            name="ck_decision_score_source",
        ),
        ForeignKeyConstraint(
            ["result_id", "selected_alternative_id"],
            ["recommendation_alternatives.result_id", "recommendation_alternatives.id"],
            name="fk_decision_selected_alternative",
        ),
    )


class NewProductEvaluation(Base):
    __tablename__ = "new_product_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id"), nullable=False)
    model_version: Mapped[str] = mapped_column(ForeignKey("model_artifact_versions.model_version"), nullable=False)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    product_name: Mapped[str] = mapped_column(String(256), nullable=False)
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.category_code"), nullable=False)
    score_source: Mapped[str] = mapped_column(String(24), nullable=False, default="LIVE_INFERENCE")
    is_best_seller_q80: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=None)
    similarity_score: Mapped[Optional[float]] = mapped_column(Float)
    similarity_level: Mapped[Optional[str]] = mapped_column(String(16))
    cluster_t1: Mapped[Optional[int]] = mapped_column(Integer)
    cluster_t2: Mapped[Optional[str]] = mapped_column(String(32))
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    derived_json: Mapped[Optional[dict]] = mapped_column(JSON)
    result_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("score_source = 'LIVE_INFERENCE'", name="ck_new_product_score_source"),
        CheckConstraint("is_best_seller_q80 IS NULL", name="ck_new_product_bs_null"),
        CheckConstraint(
            "similarity_level IN ('LOW', 'MEDIUM', 'HIGH') OR similarity_level IS NULL",
            name="ck_new_product_sim_level",
        ),
    )


class WhatIfScenario(Base):
    __tablename__ = "what_if_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("product_skus.product_id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("data_runs.run_id"), nullable=False)
    model_version: Mapped[str] = mapped_column(ForeignKey("model_artifact_versions.model_version"), nullable=False)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    baseline_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    scenario_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    delta_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
