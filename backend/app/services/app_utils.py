"""Small shared helpers for API routers."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    AuditLog,
    DataRun,
    ModelArtifactVersion,
    ProductSKU,
    SKUPrediction,
    User,
)
from app.services.ml_inference import artifacts_available


def get_active_run(db: Session) -> DataRun | None:
    return db.scalar(select(DataRun).where(DataRun.status == "ACTIVE"))


def active_run_id(db: Session) -> str:
    run = get_active_run(db)
    return run.run_id if run else settings.active_run_id


def latest_model(db: Session) -> ModelArtifactVersion | None:
    version = db.scalar(select(SKUPrediction.model_version).where(
        SKUPrediction.run_id == active_run_id(db)).limit(1))
    return db.get(ModelArtifactVersion, version) if version else None


def model_readiness(db: Session) -> tuple[ModelArtifactVersion | None, bool, str | None]:
    mv = latest_model(db)
    if not mv:
        return None, False, "Chưa có ModelArtifactVersion."
    if mv.status != "READY":
        return mv, False, f"Model {mv.model_version} đang ở trạng thái {mv.status} (yêu cầu READY)."
    ok, reason = artifacts_available()
    if not ok:
        return mv, False, reason
    return mv, True, None


def resolve_sku(db: Session, identifier: str) -> ProductSKU | None:
    ident = (identifier or "").strip()
    if not ident:
        return None
    sku = db.get(ProductSKU, ident)
    if sku:
        return sku
    return db.scalar(select(ProductSKU).where(ProductSKU.sku == ident))


def resolve_sku_or_404(db: Session, identifier: str) -> ProductSKU:
    sku = resolve_sku(db, identifier)
    if not sku:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy SKU {identifier}.")
    return sku


def latest_prediction(db: Session, run_id: str, product_id: str) -> SKUPrediction | None:
    return db.scalar(
        select(SKUPrediction).where(SKUPrediction.run_id == run_id, SKUPrediction.product_id == product_id)
    )


def audit(
    db: Session,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    detail: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            detail_json=detail or {},
        )
    )


def sku_search_clause(pattern: str):
    return or_(
        ProductSKU.product_name.ilike(pattern),
        ProductSKU.brand_name.ilike(pattern),
        ProductSKU.sku.ilike(pattern),
        ProductSKU.product_id.ilike(pattern),
    )
