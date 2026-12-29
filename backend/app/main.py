from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.admin_and_reports import router as admin_reports_router
from app.api.collaboration import router as collab_router
from app.api.inference import router as inference_router
from app.core.config import settings
from app.core.security import create_access_token, get_current_user, require_roles, verify_password
from app.db.models import (
    AprioriRule,
    CategoryVersionThreshold,
    DataRun,
    ProductSKU,
    ProductSnapshot,
    SKUPrediction,
    Shortlist,
    ShortlistItem,
    User,
)
from app.db.session import get_db
from app.services.app_utils import (
    active_run_id,
    audit,
    latest_model,
    latest_prediction,
    model_readiness,
    resolve_sku,
    resolve_sku_or_404,
    sku_search_clause,
)
from app.services.constants import (
    CATEGORY_NAMES,
    DISPLAY_NAMES,
    EX_01_DISCLAIMER,
    SMALL_SAMPLE_CATEGORIES,
)
from app.services.sample_counts import sample_counts
from app.services.dss_engine import build_options_payload, evaluate_sku_rules

app = FastAPI(
    title="HASAKI DSS API",
    version="1.2.1",
    description=(
        "HASAKI DSS V1.2.1 — Internal Retail Hybrid Decision Support System (Modular Monolith). "
        "Flow A: precomputed artifacts; Flow B: frozen live inference (V3.1.0); DSS Engine 11 components."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(collab_router)
app.include_router(inference_router)
app.include_router(admin_reports_router)


# Backwards-compatible alias used by existing modules/tests
def get_active_run_id(db: Session) -> str:
    return active_run_id(db)


class LoginRequest(BaseModel):
    username: str
    password: str


class ShortlistCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    note: Optional[str] = None
    product_ids: list[str] = Field(default_factory=list)


@app.get("/health", tags=["System"])
def health():
    result = {"status": "ok", "version": app.version}
    if (settings.environment_normalized == "test"
            and settings.database_url.split("?", 1)[0].endswith("/hasaki_dss_test")):
        result["isolated_tests"] = True
    return result


@app.post("/api/v1/auth/login", tags=["Auth (S14)"])
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
    if not user.is_active:
        raise HTTPException(status_code=401, detail="Tài khoản đã bị khóa. Liên hệ Administrator.")
    token = create_access_token(user.id, user.username, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.jwt_expire_minutes,
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@app.get("/api/v1/auth/me", tags=["Auth (S14)"])
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "username": user.username, "full_name": user.full_name, "role": user.role}


@app.get("/api/v1/dashboard/summary", tags=["Dashboard (S01)"])
def dashboard_summary(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    run_id = active_run_id(db)
    base = select(func.count()).select_from(ProductSnapshot).where(ProductSnapshot.run_id == run_id)
    total = db.scalar(base) or 0
    in_stock = db.scalar(base.where(ProductSnapshot.stock_status == "IN_STOCK")) or 0
    out_stock = db.scalar(base.where(ProductSnapshot.stock_status == "OUT_OF_STOCK")) or 0
    bs_cnt = db.scalar(base.where(ProductSnapshot.is_best_seller_q80.is_(True))) or 0

    high_join = (
        select(func.count())
        .select_from(ProductSnapshot)
        .join(
            SKUPrediction,
            (ProductSnapshot.run_id == SKUPrediction.run_id)
            & (ProductSnapshot.product_id == SKUPrediction.product_id),
        )
        .where(ProductSnapshot.run_id == run_id, SKUPrediction.similarity_level == "HIGH")
    )
    total_high = db.scalar(high_join) or 0
    high_oos = db.scalar(high_join.where(ProductSnapshot.stock_status == "OUT_OF_STOCK")) or 0
    high_bs = db.scalar(high_join.where(ProductSnapshot.is_best_seller_q80.is_(True))) or 0
    priority_pot = db.scalar(
        high_join.where(
            ProductSnapshot.stock_status == "IN_STOCK",
            ProductSnapshot.is_best_seller_q80.is_(False),
        )
    ) or 0

    rules_cnt = db.scalar(select(func.count()).select_from(AprioriRule).where(AprioriRule.run_id == run_id)) or 0
    main_stable = db.scalar(
        select(func.count())
        .select_from(AprioriRule)
        .where(
            AprioriRule.run_id == run_id,
            AprioriRule.rule_tier == "MAIN_RULE",
            AprioriRule.test_stability == "STABLE_ON_TEST",
        )
    ) or 0
    main_flip = db.scalar(
        select(func.count())
        .select_from(AprioriRule)
        .where(
            AprioriRule.run_id == run_id,
            AprioriRule.rule_tier == "MAIN_RULE",
            AprioriRule.test_stability == "DIRECTION_FLIP_ON_TEST",
        )
    ) or 0
    expl_stable = db.scalar(
        select(func.count())
        .select_from(AprioriRule)
        .where(
            AprioriRule.run_id == run_id,
            AprioriRule.rule_tier == "EXPLORATORY",
            AprioriRule.test_stability == "STABLE_ON_TEST",
        )
    ) or 0
    expl_flip = db.scalar(
        select(func.count())
        .select_from(AprioriRule)
        .where(
            AprioriRule.run_id == run_id,
            AprioriRule.rule_tier == "EXPLORATORY",
            AprioriRule.test_stability == "DIRECTION_FLIP_ON_TEST",
        )
    ) or 0

    mv = latest_model(db)
    run = db.get(DataRun, run_id)
    med = db.scalar(
        select(SKUPrediction).where(SKUPrediction.run_id == run_id).limit(1)
    )
    return {
        "run_id": run_id,
        "run_status": run.status if run else None,
        "started_at": run.started_at if run else None,
        "ended_at": run.ended_at if run else None,
        "region": run.region if run else None,
        "model_version": mv.model_version if mv else None,
        "model_status": mv.status if mv else "UNAVAILABLE",
        "model_checksum_sha256": mv.checksum_sha256 if mv else None,
        "total_skus": int(total),
        "in_stock": int(in_stock),
        "out_of_stock": int(out_stock),
        "best_sellers_q80": int(bs_cnt),
        "total_high_similarity": int(total_high),
        "high_in_stock": int(total_high - high_oos),
        "high_out_of_stock": int(high_oos),
        "high_best_sellers": int(high_bs),
        "priority_potential_skus": int(priority_pot),
        "apriori_rules": int(rules_cnt),
        "main_stable_rules": int(main_stable),
        "main_flip_rules": int(main_flip),
        "exploratory_stable_rules": int(expl_stable),
        "exploratory_flip_rules": int(expl_flip),
        "rules_main_stable_label": f"{int(main_stable)}/{int(rules_cnt)}",
        "p50": mv.similarity_p50 if mv else None,
        "p75": mv.similarity_p75 if mv else None,
        "small_sample_badges": [
            f"Cảnh báo mẫu nhỏ trên tập TEST ({cat}: n={n})" for cat, n in SMALL_SAMPLE_CATEGORIES.items()
        ],
        "disclaimer": EX_01_DISCLAIMER,
    }


@app.get("/api/v1/products", tags=["Catalog (S02/S05)"])
def list_products(
    category_code: Optional[str] = None,
    stock_status: Optional[str] = None,
    cluster_t1: Optional[int] = Query(None, ge=0, le=4),
    similarity_level: Optional[str] = None,
    is_best_seller: Optional[bool] = None,
    only_priority_potential: bool = False,
    q: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    run_id = active_run_id(db)
    stmt = (
        select(ProductSKU, ProductSnapshot, SKUPrediction)
        .join(
            ProductSnapshot,
            (ProductSKU.product_id == ProductSnapshot.product_id) & (ProductSnapshot.run_id == run_id),
        )
        .outerjoin(
            SKUPrediction,
            (SKUPrediction.product_id == ProductSKU.product_id) & (SKUPrediction.run_id == run_id),
        )
        .where(ProductSnapshot.run_id == run_id)
    )
    if category_code:
        stmt = stmt.where(ProductSnapshot.category_code == category_code)
    if stock_status:
        stmt = stmt.where(ProductSnapshot.stock_status == stock_status)
    if cluster_t1 is not None:
        stmt = stmt.where(ProductSnapshot.cluster_t1 == cluster_t1)
    if similarity_level:
        stmt = stmt.where(SKUPrediction.similarity_level == similarity_level)
    if is_best_seller is not None:
        stmt = stmt.where(ProductSnapshot.is_best_seller_q80.is_(bool(is_best_seller)))
    if only_priority_potential:
        stmt = stmt.where(
            ProductSnapshot.stock_status == "IN_STOCK",
            ProductSnapshot.is_best_seller_q80.is_(False),
            SKUPrediction.similarity_level == "HIGH",
        )
    if q:
        stmt = stmt.where(sku_search_clause(f"%{q.strip()}%"))
    stmt = stmt.order_by(
        SKUPrediction.similarity_score_oof.desc().nullslast(),
        ProductSKU.product_id,
    )
    rows = db.execute(stmt.offset(offset).limit(limit)).all()
    out = []
    for sku, snap, pred in rows:
        score = None if pred is None else round(float(pred.similarity_score_oof), 4)
        out.append(
            {
                "product_id": sku.product_id,
                "sku": sku.sku,
                "product_name": sku.product_name,
                "brand_name": sku.brand_name,
                "category_code": snap.category_code or sku.category_code,
                "category_name": CATEGORY_NAMES.get(snap.category_code or sku.category_code, snap.category_code or sku.category_code),
                "category_display_name": DISPLAY_NAMES.get(snap.category_code or sku.category_code),
                "product_url": sku.product_url,
                "stock_status": snap.stock_status,
                "sale_price_num": snap.sale_price_num,
                "market_price_num": snap.market_price_num,
                "discount_percent": snap.discount_percent,
                "monthly_sold_num": snap.monthly_sold_num,
                "is_best_seller_q80": snap.is_best_seller_q80,
                "has_gift": snap.has_gift,
                "has_promo_text_clean": snap.has_promo_text_clean,
                "deep_discount_30pct": snap.deep_discount_30pct,
                "is_combo_pack": snap.is_combo_pack,
                "is_clearance_sale": snap.is_clearance_sale,
                "has_deal": snap.has_deal,
                "deal_progress_raw": snap.deal_progress_raw,
                "cluster_t1": snap.cluster_t1,
                "cluster_t2": snap.cluster_t2,
                "similarity_score_oof": score,
                "similarity_score_100": None if score is None else round(score * 100, 1),
                "similarity_level": None if not pred else pred.similarity_level,
                "score_source": None if not pred else pred.eval_source,
            }
        )
    return out


@app.get("/api/v1/clusters", tags=["Segments (S04)"])
def cluster_profiles(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run_id = active_run_id(db)
    rows = db.execute(
        select(
            ProductSnapshot.cluster_t1,
            func.count().label("total"),
            func.avg(ProductSnapshot.sale_price_num).label("avg_price"),
            func.count().filter(ProductSnapshot.stock_status == "IN_STOCK").label("in_stock"),
            func.count().filter(ProductSnapshot.is_best_seller_q80.is_(True)).label("best_sellers"),
        )
        .where(ProductSnapshot.run_id == run_id)
        .group_by(ProductSnapshot.cluster_t1)
        .order_by(ProductSnapshot.cluster_t1)
    ).all()
    return [
        {
            "cluster_t1": r.cluster_t1,
            "cluster_t2": None,
            "total": int(r.total),
            "avg_price": round(float(r.avg_price or 0), 0),
            "in_stock": int(r.in_stock or 0),
            "best_sellers": int(r.best_sellers or 0),
        }
        for r in rows
    ]


@app.get("/api/v1/rules", tags=["Rules (S07/S08)"])
def list_rules(
    category_code: Optional[str] = None,
    scope: Optional[str] = None,
    rule_tier: Optional[str] = None,
    test_validation_status: Optional[str] = None,
    test_stability: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    run_id = active_run_id(db)
    stmt = select(AprioriRule).where(AprioriRule.run_id == run_id)
    if category_code:
        stmt = stmt.where(AprioriRule.category_code.in_([category_code, "ALL"]))
    if scope:
        if scope.upper() in ("ALL", "ALL_TRAIN"):
            stmt = stmt.where(AprioriRule.scope == "ALL_TRAIN")
        else:
            stmt = stmt.where(AprioriRule.scope == scope)
    if rule_tier:
        stmt = stmt.where(AprioriRule.rule_tier == rule_tier.upper())
    tvs = test_validation_status or test_stability
    if tvs:
        stmt = stmt.where(AprioriRule.test_stability == tvs.upper())
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(AprioriRule.rule_id.ilike(pattern) | AprioriRule.antecedents.ilike(pattern))
    rules = db.scalars(stmt.order_by(AprioriRule.lift.desc(), AprioriRule.rule_id)).all()
    evidence = sample_counts(run_id, rules)
    return [
        {
            **evidence.get(r.rule_id, {}),
            "rule_id": r.rule_id,
            "scope": r.scope,
            "category_code": r.category_code,
            "strategy": r.strategy,
            "antecedents": r.antecedents,
            "consequents": r.consequents,
            "support": round(float(r.support), 4),
            "confidence": round(float(r.confidence), 4),
            "lift": round(float(r.lift), 4),
            "test_lift": None if r.test_lift is None else round(float(r.test_lift), 4),
            "rule_tier": r.rule_tier,
            "rule_quality": r.rule_tier,
            "test_stability": r.test_stability,
            "test_validation_status": r.test_stability,
            "model_version": r.model_version,
            "run_id": r.run_id,
        }
        for r in rules
    ]


@app.get("/api/v1/engine/evaluate/{product_id}", tags=["DSS Engine (S07/S11)"])
def evaluate_sku(
    product_id: str,
    view: str = Query("eligibility", pattern="^(eligibility|promotion)$"),
    shortlist_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    run_id = active_run_id(db)
    sku = resolve_sku_or_404(db, product_id)
    if shortlist_id is not None:
        from app.api.collaboration import _require_shortlist_visible
        sl = _require_shortlist_visible(db.get(Shortlist, shortlist_id), user)
        if not any(it.product_id == sku.product_id for it in sl.items):
            raise HTTPException(400, "SKU không thuộc danh sách.")
        run_id = sl.run_id
        view = "promotion"
    snap = db.scalar(
        select(ProductSnapshot).where(
            ProductSnapshot.run_id == run_id, ProductSnapshot.product_id == sku.product_id
        )
    )
    if not snap:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy snapshot cho SKU {product_id} trong run {run_id}.")
    pred = latest_prediction(db, run_id, sku.product_id)
    rules = db.scalars(
        select(AprioriRule).where(
            AprioriRule.run_id == run_id,
            AprioriRule.category_code.in_([snap.category_code, "ALL"]),
        )
    ).all()
    options = evaluate_sku_rules(snap, pred, list(rules), category_code=snap.category_code, eligibility_only=view=="eligibility")
    evidence = sample_counts(run_id, rules)
    for option in options:
        option.update(evidence.get(option["rule_id"], {}))
    payload = build_options_payload(options, "PROMOTION_SELECTION")
    payload["view"] = view
    identity = snap.identity_json or {}
    return {
        "run_id": run_id,
        "model_version": pred.model_version if pred else None,
        "product_id": sku.product_id,
        "sku": sku.sku,
        "product_name": identity.get("product_name",sku.product_name),
        "brand_name": identity.get("brand_name",sku.brand_name),
        "category_code": snap.category_code,
        "category_name": CATEGORY_NAMES.get(snap.category_code, snap.category_code),
        "stock_status": snap.stock_status,
        "sale_price_num": snap.sale_price_num,
        "market_price_num": snap.market_price_num,
        "is_best_seller_q80": snap.is_best_seller_q80,
        "cluster_t1": snap.cluster_t1,
        "cluster_t2": snap.cluster_t2,
        "similarity_score_oof": None if pred is None else round(float(pred.similarity_score_oof), 4),
        "similarity_score_100": None if pred is None else round(float(pred.similarity_score_oof) * 100, 1),
        "similarity_level": None if pred is None else pred.similarity_level,
        "score_source": None if pred is None else pred.eval_source,
        "category_display_name": DISPLAY_NAMES.get(snap.category_code, snap.category_code),
        "small_sample_warning": snap.category_code in SMALL_SAMPLE_CATEGORIES,
        "disclaimer": EX_01_DISCLAIMER,
        **payload,
    }


@app.post("/api/v1/shortlists", status_code=status.HTTP_201_CREATED, tags=["Shortlist (S06)"])
def create_shortlist(
    body: ShortlistCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Tiêu đề Shortlist không được để trống.")
    run_id = active_run_id(db)
    # CP-26 guard: cấm thêm SKU OUT_OF_STOCK vào Shortlist IN_STOCK
    resolved: list[ProductSKU] = []
    for pid in body.product_ids:
        sku = resolve_sku(db, pid)
        if not sku:
            raise HTTPException(status_code=404, detail=f"SKU {pid} không tồn tại.")
        snap = db.scalar(
            select(ProductSnapshot).where(
                ProductSnapshot.run_id == run_id, ProductSnapshot.product_id == sku.product_id
            )
        )
        if not snap:
            raise HTTPException(status_code=404, detail=f"SKU {pid} không tồn tại trong run {run_id}.")
        if snap.stock_status != "IN_STOCK":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Vi phạm CP-26: Không thể thêm SKU hết hàng ({pid}) vào Shortlist khuyến mãi IN_STOCK."
                ),
            )
        resolved.append(sku)

    sl = Shortlist(
        run_id=run_id,
        title=body.title.strip(),
        note=body.note,
        created_by_id=user.id,
        status="DRAFT",
        version=1,
    )
    db.add(sl)
    db.flush()
    unique_pids = list(dict.fromkeys(s.product_id for s in resolved))
    for pid in unique_pids:
        db.add(ShortlistItem(shortlist_id=sl.id, product_id=pid, item_status="PENDING"))
    audit(
        db,
        user.id,
        "SHORTLIST_CREATED",
        "Shortlist",
        sl.id,
        {"title": sl.title, "product_ids": unique_pids},
    )
    db.commit()
    db.refresh(sl)
    return {
        "id": sl.id,
        "title": sl.title,
        "status": sl.status,
        "status_label": "Nháp",
        "version": sl.version,
        "item_count": len(sl.items),
        "run_id": sl.run_id,
    }


@app.get("/api/v1/shortlists", tags=["Shortlist (S06)"])
def list_shortlists(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    stmt = select(Shortlist)
    if user.role == "CATEGORY_MANAGER":
        stmt = stmt.where(Shortlist.created_by_id == user.id)
    else:
        # MKT only sees shortlists that have been shared (not CAT private drafts)
        stmt = stmt.where(Shortlist.status != "DRAFT",
                          Shortlist.assignee_id == user.id)
    sls = db.scalars(stmt.order_by(Shortlist.created_at.desc(), Shortlist.id.desc())).all()
    out = []
    for s in sls:
        owner = db.get(User, s.created_by_id)
        out.append(
            {
                "id": s.id,
                "title": s.title,
                "status": s.status,
                "status_label": {
                    "DRAFT": "Nháp",
                    "SHARED": "Đã chia sẻ",
                    "IN_REVIEW": "Đang rà soát",
                    "NEEDS_INFO": "Cần bổ sung",
                    "COMPLETED": "Hoàn tất",
                    "ARCHIVED": "Lưu trữ",
                }.get(s.status, s.status),
                "version": s.version,
                "item_count": len(s.items),
                "run_id": s.run_id,
                "created_by": owner.username if owner else None,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
        )
    return out
