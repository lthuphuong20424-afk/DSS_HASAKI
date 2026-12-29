from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.models import (
    AprioriRule,
    DataRun,
    ModelArtifactVersion,
    NewProductEvaluation,
    ProductSKU,
    ProductSnapshot,
    User,
    WhatIfScenario,
)
from app.db.session import get_db
from app.services.app_utils import active_run_id, audit, latest_model, model_readiness, resolve_sku
from app.services.constants import CATEGORY_NAMES, EX_01_DISCLAIMER, SMALL_SAMPLE_CATEGORIES, VALID_CATEGORIES
from app.services.dss_engine import build_options_payload, evaluate_sku_rules
from app.services.ml_inference import ModelUnavailableError, predict_from_attrs

router = APIRouter(prefix="/api/v1/inference", tags=["Flow B: Live Inference (S09/S10)"])

VALID_CATS = set(VALID_CATEGORIES)


class CampaignInput(BaseModel):
    model_config = {"allow_inf_nan": False}


class NewProductInput(CampaignInput):
    product_name: str
    category_code: str
    sale_price_num: float
    market_price_num: Optional[float] = None
    discount_percent: Optional[float] = None
    deep_discount_30pct: Optional[bool] = None
    is_in_stock: bool = True
    has_gift: bool = False
    has_promo_text_clean: bool = False
    is_combo_pack: Optional[bool] = None
    is_clearance_sale: bool = False
    has_deal: bool = False
    deal_progress_raw: Optional[float] = None


class WhatIfInput(CampaignInput):
    product_id: str
    sale_price_num: Optional[float] = None
    market_price_num: Optional[float] = None
    discount_percent: Optional[float] = None
    deep_discount_30pct: Optional[bool] = None
    is_in_stock: Optional[bool] = None
    has_gift: Optional[bool] = None
    has_promo_text_clean: Optional[bool] = None
    is_combo_pack: Optional[bool] = None
    is_clearance_sale: Optional[bool] = None
    has_deal: Optional[bool] = None
    deal_progress_raw: Optional[float] = None


def _validate_common(
    *,
    sale: Any,
    market: Any,
    discount: Any,
    deal_progress: Any,
    ctx: str,
) -> None:
    if sale is None:
        return
    try:
        sale_f = float(sale)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"[{ctx}] Giá bán không hợp lệ (DV-01).")
    if sale_f <= 0:
        raise HTTPException(status_code=400, detail=f"[{ctx}] Giá bán phải lớn hơn 0 (DV-01).")
    if market is not None:
        try:
            market_f = float(market)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"[{ctx}] Giá thị trường không hợp lệ (DV-01).")
        if market_f <= 0:
            raise HTTPException(status_code=400, detail=f"[{ctx}] Giá thị trường phải lớn hơn 0 (DV-01).")
        if market_f < sale_f:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"[{ctx}] Giá bán không được lớn hơn giá thị trường "
                    f"({sale_f:g} > {market_f:g}) — kiểm tra DV-01."
                ),
            )
    if discount is not None and (float(discount) < 0 or float(discount) > 100):
        raise HTTPException(status_code=400, detail=f"[{ctx}] Tỷ lệ giảm giá phải trong khoảng 0–100 (DV-01).")
    if deal_progress is not None and (float(deal_progress) < 0 or float(deal_progress) > 100):
        raise HTTPException(status_code=400, detail=f"[{ctx}] Deal_Progress_Raw phải trong khoảng 0–100 (DV-01).")


def _normalize_campaign(attrs, fields, ctx):
    # Validate redundant API fields, then compute from the two prices only.
    sale, market = attrs["sale_price_num"], attrs.get("market_price_num")
    if sale is None:
        raise HTTPException(400, f"[{ctx}] Giá bán là bắt buộc.")
    pct = (market - sale) * 100 / market if market is not None else None
    deep = pct >= 30 if pct is not None else None
    sent = attrs.get("discount_percent")
    if (("discount_percent" in fields and sent is not None and (pct is None or abs(sent - pct) > 0.00501))
            or ("deep_discount_30pct" in fields and attrs.get("deep_discount_30pct") is not None
                and attrs["deep_discount_30pct"] != deep)):
        raise HTTPException(400, f"[{ctx}] Mức giảm không khớp giá bán và giá gốc (DV-02).")
    if {"sale_price_num", "market_price_num", "discount_percent", "deep_discount_30pct"} & fields:
        attrs.update(discount_percent=pct, deep_discount_30pct=deep)
    if not attrs.get("has_deal"):
        if "deal_progress_raw" in fields and attrs.get("deal_progress_raw") not in (None, 0):
            raise HTTPException(400, f"[{ctx}] Chỉ nhập tiến độ khi có ưu đãi giới hạn.")
        attrs["deal_progress_raw"] = None


def _model_guard(db: Session) -> ModelArtifactVersion:
    mv, ready, reason = model_readiness(db)
    if not ready:
        raise HTTPException(
            status_code=503,
            detail=f"Luồng B tạm khóa (CP-02/ME-02): {reason or 'Model chưa READY.'}",
        )
    assert mv is not None
    return mv


def _mark_model_unavailable(db: Session, mv: ModelArtifactVersion | None, exc: Exception) -> None:
    """CP-02/ME-02: lỗi nạp .joblib → đánh dấu UNAVAILABLE, không refit."""
    try:
        if mv is not None:
            mv.status = "UNAVAILABLE"
            audit(
                db,
                None,
                "MODEL_UNAVAILABLE",
                "ModelArtifactVersion",
                mv.model_version,
                {"error": str(exc)},
            )
            db.commit()
    except Exception:  # noqa: BLE001 - best effort; never hide the 503
        db.rollback()


def _predict_guarded(db: Session, attrs: dict[str, Any], mv: ModelArtifactVersion | None) -> dict[str, Any]:
    try:
        result = predict_from_attrs(attrs)
        if mv is None or result["model_version"] != mv.model_version:
            raise HTTPException(503, "Phiên bản mô hình chưa đồng bộ. Vui lòng kiểm tra lại.")
        return result
    except ModelUnavailableError as exc:
        _mark_model_unavailable(db, mv, exc)
        raise HTTPException(
            status_code=503,
            detail=f"Luồng B tạm khóa (CP-02/ME-02): {exc}. Không tự động refit model.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _rules_for(db: Session, run_id: str, category_code: str) -> list[AprioriRule]:
    return list(
        db.scalars(
            select(AprioriRule)
            .where(
                AprioriRule.run_id == run_id,
                AprioriRule.category_code.in_([category_code, "ALL"]),
            )
            .order_by(AprioriRule.rule_id)
        ).all()
    )


def _pseudo_snapshot(category_code: str, attrs: dict[str, Any], derived: dict[str, Any]) -> SimpleNamespace:
    in_stock = bool(attrs.get("is_in_stock", True))
    market = derived.get("market_price_num")
    deep = derived.get("deep_discount_30pct")
    return SimpleNamespace(
        category_code=category_code,
        stock_status="IN_STOCK" if in_stock else "OUT_OF_STOCK",
        market_price_num=market,
        has_gift=attrs.get("has_gift"),
        has_promo_text_clean=attrs.get("has_promo_text_clean"),
        deep_discount_30pct=deep,
        is_combo_pack=attrs.get("is_combo_pack"),
        is_clearance_sale=attrs.get("is_clearance_sale"),
    )


def _pseudo_prediction(pred: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        similarity_score_oof=pred.get("similarity_score"),
        similarity_level=pred.get("similarity_level"),
    )


def _evaluate_live(
    db: Session,
    run_id: str,
    category_code: str,
    attrs: dict[str, Any],
    pred: dict[str, Any],
) -> dict[str, Any]:
    rules = _rules_for(db, run_id, category_code)
    snap = _pseudo_snapshot(category_code, attrs, pred.get("derived") or {})
    options = evaluate_sku_rules(snap, _pseudo_prediction(pred), rules, category_code=category_code)
    return build_options_payload(options, "PROMOTION_SELECTION")


@router.post("/new-product")
def evaluate_new_product(
    body: NewProductInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    """S09 (F09–F10): chỉ CATEGORY_MANAGER được tạo/chạy đánh giá sản phẩm mới.

    MARKETING_MANAGER chỉ có quyền View (đọc kết quả đã lưu), mọi POST trả 403.
    """
    cat = (body.category_code or "").strip().upper()
    if cat not in VALID_CATS:
        raise HTTPException(
            status_code=400,
            detail=f"[S09] NOT_ELIGIBLE (ME-01): Ngành hàng {body.category_code!r} ngoài phạm vi 7 ngành hỗ trợ.",
        )
    if not (body.product_name or "").strip():
        raise HTTPException(status_code=400, detail="[S09] Tên sản phẩm không được để trống.")
    if len(body.product_name.strip()) > 256:
        raise HTTPException(status_code=400, detail="[S09] Tên sản phẩm tối đa 256 ký tự.")
    _validate_common(
        sale=body.sale_price_num,
        market=body.market_price_num,
        discount=body.discount_percent,
        deal_progress=body.deal_progress_raw,
        ctx="S09",
    )

    mv = _model_guard(db)
    attrs = body.model_dump()
    attrs["category_code"] = cat
    _normalize_campaign(attrs, body.model_fields_set, "S09")
    pred = _predict_guarded(db, attrs, mv)

    run_id = active_run_id(db)
    payload = _evaluate_live(db, run_id, cat, attrs, pred)

    result_snapshot = {
        "model_version": pred["model_version"],
        "score_source": "LIVE_INFERENCE",
        "is_best_seller_q80": None,
        "similarity_score": pred["similarity_score"],
        "similarity_level": pred["similarity_level"],
        "cluster_t1": pred["cluster_t1"],
        "cluster_t2": pred["cluster_t2"],
        "counts": payload["counts"],
        "options": payload["options"],
    }
    evaluation = NewProductEvaluation(
        run_id=run_id,
        model_version=pred["model_version"],
        created_by_id=user.id,
        product_name=body.product_name.strip(),
        category_code=cat,
        score_source="LIVE_INFERENCE",
        is_best_seller_q80=None,
        similarity_score=pred["similarity_score"],
        similarity_level=pred["similarity_level"],
        cluster_t1=pred["cluster_t1"],
        cluster_t2=pred["cluster_t2"],
        input_json=attrs,
        derived_json=pred["derived"],
        result_json=result_snapshot,
    )
    db.add(evaluation)
    db.flush()
    audit(
        db,
        user.id,
        "NEW_PRODUCT_EVALUATED",
        "NewProductEvaluation",
        evaluation.id,
        {
            "category_code": cat,
            "similarity_score": pred["similarity_score"],
            "similarity_level": pred["similarity_level"],
            "cluster_t1": pred["cluster_t1"],
            "cluster_t2": pred["cluster_t2"],
            "model_version": pred["model_version"],
        },
    )
    db.commit()
    db.refresh(evaluation)

    return {
        "mode": "NEW_PRODUCT_EVALUATION",
        "evaluation_id": evaluation.id,
        "run_id": run_id,
        "model_version": pred["model_version"],
        "product_name": body.product_name.strip(),
        "category_code": cat,
        "category_name": CATEGORY_NAMES.get(cat, cat),
        "stock_status": "IN_STOCK" if body.is_in_stock else "OUT_OF_STOCK",
        "score_source": "LIVE_INFERENCE",
        # AC-11: sản phẩm mới chưa có nhãn bán chạy
        "is_best_seller_q80": None,
        "is_best_seller": None,
        "similarity_score": pred["similarity_score"],
        "similarity_score_100": round(pred["similarity_score"] * 100, 1),
        "similarity_score_oof": pred["similarity_score"],
        "similarity_level": pred["similarity_level"],
        "cluster_t1": pred["cluster_t1"],
        "cluster_t2": pred["cluster_t2"],
        "p50": pred["p50"],
        "p75": pred["p75"],
        "computed_discount_percent": pred["computed_discount_percent"],
        "deep_discount_30pct": pred["deep_discount_30pct"],
        "derived": pred["derived"],
        "small_sample_warning": cat in SMALL_SAMPLE_CATEGORIES,
        "warnings": ["LOW_SAMPLE"] if cat in SMALL_SAMPLE_CATEGORIES else [],
        "options": payload["options"],
        "option_groups": payload["groups"],
        "groups": payload["groups"],
        "counts": payload["counts"],
        "group_order": payload["group_order"],
        "group_labels": payload["group_labels"],
        "empty_message": payload["empty_message"],
        "disclaimer": EX_01_DISCLAIMER,
        "note": (
            "Kết quả suy luận trực tiếp từ mô hình V3.1.0 (scikit-learn 1.6.1) trên 4 artifact đã đóng băng. "
            "Không khẳng định doanh số tương lai."
        ),
    }


def _serialize_new_product_evaluation(row: NewProductEvaluation, db: Session) -> dict[str, Any]:
    creator = db.get(User, row.created_by_id) if row.created_by_id else None
    return {
        "evaluation_id": row.id,
        "run_id": row.run_id,
        "model_version": row.model_version,
        "product_name": row.product_name,
        "category_code": row.category_code,
        "category_name": CATEGORY_NAMES.get(row.category_code, row.category_code),
        "score_source": row.score_source,
        # AC-11: kết quả sản phẩm mới không có nhãn bán chạy
        "is_best_seller_q80": row.is_best_seller_q80,
        "is_best_seller": row.is_best_seller_q80,
        "similarity_score": row.similarity_score,
        "similarity_score_100": (
            None if row.similarity_score is None else round(float(row.similarity_score) * 100, 1)
        ),
        "similarity_level": row.similarity_level,
        "cluster_t1": row.cluster_t1,
        "cluster_t2": row.cluster_t2,
        "input": row.input_json,
        "derived": row.derived_json,
        "result": row.result_json,
        "created_by_id": row.created_by_id,
        "created_by": creator.username if creator else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "disclaimer": EX_01_DISCLAIMER,
    }


@router.get("/new-product/evaluations")
def list_new_product_evaluations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    """S09 read-only history — CAT (execute/view) và MKT (view) đều xem được; ADMIN 403."""
    rows = db.scalars(
        select(NewProductEvaluation)
        .order_by(NewProductEvaluation.created_at.desc(), NewProductEvaluation.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [_serialize_new_product_evaluation(r, db) for r in rows]


@router.get("/new-product/evaluations/{evaluation_id}")
def get_new_product_evaluation(
    evaluation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    row = db.get(NewProductEvaluation, evaluation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy kết quả đánh giá sản phẩm mới.")
    return _serialize_new_product_evaluation(row, db)


def _rule_changes(base_payload: dict[str, Any], scen_payload: dict[str, Any]) -> list[dict[str, Any]]:
    base_map = {o["rule_id"]: o for o in base_payload["options"]}
    scen_map = {o["rule_id"]: o for o in scen_payload["options"]}
    changes: list[dict[str, Any]] = []
    for rid in sorted(set(base_map) | set(scen_map)):
        b = base_map.get(rid)
        s = scen_map.get(rid)
        b_group = b["option_group"] if b else None
        s_group = s["option_group"] if s else None
        b_match = b["match_status"] if b else None
        s_match = s["match_status"] if s else None
        if b_group != s_group or b_match != s_match:
            ref = s or b
            changes.append(
                {
                    "rule_id": rid,
                    "scope": ref.get("scope") if ref else None,
                    "antecedents": ref.get("antecedents") if ref else None,
                    "baseline_group": b_group,
                    "scenario_group": s_group,
                    "baseline_match_status": b_match,
                    "scenario_match_status": s_match,
                    "changed_group": b_group != s_group,
                    "changed_match_status": b_match != s_match,
                }
            )
    return changes


@router.post("/what-if")
def simulate_what_if(
    body: WhatIfInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["MARKETING_MANAGER"])),
):
    """S10 — CP-15: mọi lỗi tham số What-if nêu rõ [S10] và giữ nguyên ngữ cảnh S10."""
    run_id = active_run_id(db)
    run = db.get(DataRun, run_id)
    if not run:
        raise HTTPException(status_code=503, detail="[S10] Chưa có DataRun ACTIVE cho mô phỏng What-if.")

    sku = resolve_sku(db, body.product_id or "")
    if not sku:
        raise HTTPException(
            status_code=400,
            detail=f"[S10] Không tìm thấy SKU {body.product_id!r} để tạo Baseline What-if.",
        )
    if sku.category_code not in VALID_CATS:
        raise HTTPException(
            status_code=400,
            detail=f"[S10] NOT_ELIGIBLE (ME-01): Ngành hàng {sku.category_code} ngoài phạm vi 7 ngành.",
        )
    snap = db.scalar(
        select(ProductSnapshot).where(
            ProductSnapshot.run_id == run_id, ProductSnapshot.product_id == sku.product_id
        )
    )
    if not snap:
        raise HTTPException(
            status_code=400,
            detail=f"[S10] Không tìm thấy snapshot dữ liệu cho SKU {body.product_id} trong run {run_id}.",
        )

    fields_set = set(body.model_fields_set)
    if not fields_set - {"product_id"}:
        raise HTTPException(400, "[S10] Cần ít nhất một thay đổi.")
    for field in fields_set - {"market_price_num", "discount_percent", "deep_discount_30pct", "deal_progress_raw", "is_combo_pack"}:
        if getattr(body, field) is None:
            raise HTTPException(400, f"[S10] Không được bỏ trống {field}.")
    base_attrs: dict[str, Any] = {
        "category_code": sku.category_code,
        "sale_price_num": snap.sale_price_num,
        "market_price_num": snap.market_price_num,
        "discount_percent": snap.discount_percent,
        "deep_discount_30pct": snap.deep_discount_30pct,
        "is_in_stock": snap.stock_status == "IN_STOCK",
        "has_gift": snap.has_gift,
        "has_promo_text_clean": snap.has_promo_text_clean,
        "is_combo_pack": snap.is_combo_pack,
        "is_clearance_sale": snap.is_clearance_sale,
        "has_deal": snap.has_deal,
        "deal_progress_raw": snap.deal_progress_raw,
    }

    # Scenario inherits baseline attributes unless explicitly overridden.
    scen_attrs: dict[str, Any] = dict(base_attrs)
    price_changed = ("sale_price_num" in fields_set) or ("market_price_num" in fields_set)
    for key in (
        "sale_price_num",
        "market_price_num",
        "is_in_stock",
        "has_gift",
        "has_promo_text_clean",
        "is_combo_pack",
        "is_clearance_sale",
        "has_deal",
        "deal_progress_raw",
    ):
        if key in fields_set:
            scen_attrs[key] = getattr(body, key)
    scen_attrs["category_code"] = sku.category_code

    # Discount / Deep_Discount are derived, not blindly inherited when price changes.
    if "discount_percent" in fields_set:
        scen_attrs["discount_percent"] = body.discount_percent
    elif price_changed:
        scen_attrs["discount_percent"] = None
    if "deep_discount_30pct" in fields_set:
        scen_attrs["deep_discount_30pct"] = body.deep_discount_30pct
    elif ("discount_percent" in fields_set) or price_changed:
        scen_attrs["deep_discount_30pct"] = None

    # CP-15 / DV-01 validation for scenario (all errors explicitly belong to S10).
    _validate_common(
        sale=scen_attrs.get("sale_price_num"),
        market=scen_attrs.get("market_price_num"),
        discount=scen_attrs.get("discount_percent"),
        deal_progress=scen_attrs.get("deal_progress_raw"),
        ctx="S10",
    )
    _normalize_campaign(scen_attrs, fields_set, "S10")
    base_market = base_attrs.get("market_price_num")
    if base_market is not None and base_attrs.get("sale_price_num") is not None:
        if float(base_attrs["sale_price_num"]) > float(base_market):
            raise HTTPException(
                status_code=400,
                detail="[S10] Dữ liệu Baseline không hợp lệ: giá bán lớn hơn giá thị trường (DV-01).",
            )

    mv = _model_guard(db)
    baseline = _predict_guarded(db, base_attrs, mv)
    scenario = _predict_guarded(db, scen_attrs, mv)

    base_payload = _evaluate_live(db, run_id, sku.category_code, base_attrs, baseline)
    scen_payload = _evaluate_live(db, run_id, sku.category_code, scen_attrs, scenario)

    delta_score = round(float(scenario["similarity_score"]) - float(baseline["similarity_score"]), 4)
    rule_changes = _rule_changes(base_payload, scen_payload)
    delta = {
        "similarity_score_delta": delta_score,
        "similarity_score_delta_100": round(delta_score * 100, 1),
        "level_changed": baseline["similarity_level"] != scenario["similarity_level"],
        "cluster_changed": baseline["cluster_t1"] != scenario["cluster_t1"],
        "cluster_t2_changed": baseline["cluster_t2"] != scenario["cluster_t2"],
        "counts_delta": {
            g: int(scen_payload["counts"].get(g, 0)) - int(base_payload["counts"].get(g, 0))
            for g in ("BLOCKED", "REFERENCE_ONLY", "NEEDS_DATA", "PRIORITY")
        },
        "rule_changed_count": len(rule_changes),
        "rule_changes": rule_changes,
    }

    def _side(pred: dict[str, Any], attrs: dict[str, Any], payload: dict[str, Any], score_source: str) -> dict[str, Any]:
        return {
            "score_source": score_source,
            "model_version": pred["model_version"],
            "similarity_score": pred["similarity_score"],
            "similarity_score_100": round(pred["similarity_score"] * 100, 1),
            "similarity_level": pred["similarity_level"],
            "cluster_t1": pred["cluster_t1"],
            "cluster_t2": pred["cluster_t2"],
            "computed_discount_percent": pred["computed_discount_percent"],
            "deep_discount_30pct": pred["deep_discount_30pct"],
            "stock_status": "IN_STOCK" if attrs.get("is_in_stock") else "OUT_OF_STOCK",
            "attributes": {
                "sale_price_num": attrs.get("sale_price_num"),
                "market_price_num": attrs.get("market_price_num"),
                "discount_percent": pred["computed_discount_percent"],
                "is_in_stock": bool(attrs.get("is_in_stock")),
                "has_gift": attrs.get("has_gift"),
                "has_promo_text_clean": attrs.get("has_promo_text_clean"),
                "is_combo_pack": attrs.get("is_combo_pack"),
                "is_clearance_sale": attrs.get("is_clearance_sale"),
                "has_deal": attrs.get("has_deal"),
                "deal_progress_raw": attrs.get("deal_progress_raw"),
            },
            "options": payload["options"],
            "option_groups": payload["groups"],
            "groups": payload["groups"],
            "counts": payload["counts"],
            "group_order": payload["group_order"],
            "group_labels": payload["group_labels"],
            "empty_message": payload["empty_message"],
            "warnings": [],
        }

    baseline_out = _side(baseline, base_attrs, base_payload, "LIVE_INFERENCE")
    scenario_out = _side(scenario, scen_attrs, scen_payload, "SCENARIO")
    baseline_out["warnings"] = [w for w in (["LOW_SAMPLE"] if sku.category_code in SMALL_SAMPLE_CATEGORIES else [])]
    scenario_out["warnings"] = list(baseline_out["warnings"])

    persisted = WhatIfScenario(
        product_id=sku.product_id,
        run_id=run_id,
        model_version=scenario["model_version"],
        created_by_id=user.id,
        input_json=body.model_dump(),
        baseline_json={k: v for k, v in baseline_out.items() if k not in ("options", "option_groups", "groups")},
        scenario_json={**{k: v for k, v in scenario_out.items() if k not in ("options", "option_groups", "groups")},
                       "decision_options": scenario_out["options"]},
        delta_json=delta,
    )
    db.add(persisted)
    db.flush()
    audit(
        db,
        user.id,
        "WHAT_IF_SIMULATED",
        "WhatIfScenario",
        persisted.id,
        {
            "product_id": sku.product_id,
            "model_version": scenario["model_version"],
            "delta": delta_score,
            "rule_changed_count": len(rule_changes),
        },
    )
    db.commit()
    db.refresh(persisted)

    return {
        "scenario_id": persisted.id,
        "run_id": run_id,
        "model_version": baseline["model_version"],
        "product_id": sku.product_id,
        "sku": sku.sku,
        "product_name": sku.product_name,
        "category_code": sku.category_code,
        "category_name": CATEGORY_NAMES.get(sku.category_code, sku.category_code),
        "score_source": {"baseline": "LIVE_INFERENCE", "scenario": "SCENARIO"},
        "baseline": baseline_out,
        "scenario": scenario_out,
        "delta": delta,
        "rule_change": {
            "changed_count": len(rule_changes),
            "changes": rule_changes,
            "summary": (
                f"{len(rule_changes)} luật thay đổi nhóm/trạng thái khớp giữa Baseline và Scenario."
                if rule_changes
                else "Không có luật nào thay đổi nhóm/trạng thái khớp giữa Baseline và Scenario."
            ),
        },
        "small_sample_warning": sku.category_code in SMALL_SAMPLE_CATEGORIES,
        "warnings": list(baseline_out["warnings"]),
        "disclaimer": EX_01_DISCLAIMER,
        "note": (
            "Baseline (LIVE_INFERENCE) và Scenario (SCENARIO) đi qua cùng một pipeline tiền xử lý và cùng "
            f"Model_Version {baseline['model_version']} (CP-03/WI-01). Không tự động refit model."
        ),
    }


def _serialize_what_if_scenario(row: WhatIfScenario, db: Session) -> dict[str, Any]:
    sku = db.get(ProductSKU, row.product_id)
    snap = db.scalar(select(ProductSnapshot).where(ProductSnapshot.product_id==row.product_id,
                                                    ProductSnapshot.run_id==row.run_id))
    frozen = (snap.identity_json or {}) if snap else {}
    category = snap.category_code if snap else (sku.category_code if sku else None)
    creator = db.get(User, row.created_by_id) if row.created_by_id else None
    return {
        "scenario_id": row.id,
        "run_id": row.run_id,
        "model_version": row.model_version,
        "product_id": row.product_id,
        "sku": sku.sku if sku else None,
        "product_name": frozen.get("product_name", sku.product_name if sku else row.product_id),
        "category_code": category,
        "category_name": CATEGORY_NAMES.get(category, category),
        "score_source": {"baseline": "LIVE_INFERENCE", "scenario": "SCENARIO"},
        "input": row.input_json,
        "baseline": row.baseline_json,
        "scenario": row.scenario_json,
        "delta": row.delta_json,
        "created_by_id": row.created_by_id,
        "created_by": creator.username if creator else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "disclaimer": EX_01_DISCLAIMER,
    }


@router.get("/what-if/scenarios")
def list_what_if_scenarios(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    """S10 saved scenarios — MKT (execute/view) và CAT (view); ADMIN 403."""
    rows = db.scalars(
        select(WhatIfScenario)
        .order_by(WhatIfScenario.created_at.desc(), WhatIfScenario.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [_serialize_what_if_scenario(r, db) for r in rows]


@router.get("/what-if/scenarios/{scenario_id}")
def get_what_if_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    row = db.get(WhatIfScenario, scenario_id)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy kịch bản What-if đã lưu.")
    return _serialize_what_if_scenario(row, db)
