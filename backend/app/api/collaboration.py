from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from app.services.sample_counts import sample_counts
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from types import SimpleNamespace
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.models import (
    AprioriRule,
    NewProductEvaluation, WhatIfScenario,
    DataRun,
    DecisionRecord,
    DecisionResult,
    ModelArtifactVersion,
    ProductSKU,
    ProductSnapshot,
    RecommendationAlternative,
    RuleEvidence,
    Shortlist,
    ShortlistComment,
    ShortlistItem,
    SKUPrediction,
    User,
)
from app.db.session import get_db
from app.services.app_utils import (
    active_run_id,
    audit,
    latest_model,
    latest_prediction,
    resolve_sku,
    resolve_sku_or_404,
)
from app.services.constants import (
    ALTERNATIVE_GROUP_BY_OPTION,
    CATEGORY_NAMES, DISPLAY_NAMES,
    DECISION_OBJECTIVES,
    DECISION_STATUSES,
    EX_01_DISCLAIMER,
    OPTION_GROUPS,
    SCORE_SOURCES,
    SHORTLIST_STATUS_VI,
)
from app.services.dss_engine import build_options_payload, evaluate_sku_rules

router = APIRouter(prefix="/api/v1", tags=["Shortlist & Decision (S06/S11/S12)"])

# State machine — ADMINISTRATOR intentionally excluded (Permission Matrix F06a-d)
ALLOWED_TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "DRAFT": {"SHARED": {"CATEGORY_MANAGER"}},
    "SHARED": {"IN_REVIEW": {"MARKETING_MANAGER"}},
    "IN_REVIEW": {
        "NEEDS_INFO": {"MARKETING_MANAGER"},
        "COMPLETED": {"MARKETING_MANAGER", "CATEGORY_MANAGER"},
    },
    "NEEDS_INFO": {"IN_REVIEW": {"CATEGORY_MANAGER"}},
    "COMPLETED": {"ARCHIVED": {"CATEGORY_MANAGER", "MARKETING_MANAGER"}},
    "ARCHIVED": {},
}
STATUS_VI = SHORTLIST_STATUS_VI
FINAL_ITEM_STATUSES = {"DECIDED", "REJECTED", "ON_HOLD"}
ITEM_STATUS_BY_DECISION = {
    "SELECTED": "DECIDED",
    "REJECTED": "REJECTED",
    "ON_HOLD": "ON_HOLD",
    "NEEDS_INFO": "NEEDS_INFO",
}
DECISION_ITEM_STATUS_TO = {
    "REJECTED": {"DECIDED", "REJECTED", "ON_HOLD"},
    "NEEDS_INFO": {"PENDING", "IN_REVIEW", "NEEDS_INFO", "DECIDED", "REJECTED", "ON_HOLD"},
    "COMPLETED": {"DECIDED", "REJECTED", "ON_HOLD"},
}


class AddItemBody(BaseModel):
    product_id: str
    mkt_note: Optional[str] = None
    expected_version: Optional[int] = None


class UpdateShortlistBody(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    note: Optional[str] = None
    expected_version: Optional[int] = None


class StatusBody(BaseModel):
    assignee_id: int | None = None
    new_status: str
    expected_version: int
    note: Optional[str] = None


class AssignmentBody(BaseModel):
    assignee_id: int
    expected_version: int


class CommentBody(BaseModel):
    kind: str | None = None
    expected_version: int | None = None
    body: str = Field(..., min_length=1)
    product_id: Optional[str] = None


class DecisionCreateBody(BaseModel):
    expected_run_id: Optional[str] = None
    expected_model_version: Optional[str] = None
    expected_version: int | None = None
    expected_item_version: int | None = None
    evaluation_id: int | None = None
    scenario_id: int | None = None
    product_id: str = ""
    shortlist_id: Optional[int] = None
    objective: str = "PROMOTION_SELECTION"
    option_group: str
    decision_status: str = "SELECTED"
    score_source: Optional[str] = None
    selected_rule_id: Optional[str] = None
    evidence_json: dict = Field(default_factory=dict)
    rationale: Optional[str] = None
    note: Optional[str] = None
    result_id: Optional[int] = None
    selected_alternative_id: Optional[int] = None


# ── Object-level helpers ─────────────────────────────────────────────────────
def _require_shortlist_visible(sl: Shortlist | None, user: User) -> Shortlist:
    if not sl:
        raise HTTPException(status_code=404, detail="Không tìm thấy Shortlist.")
    if user.role == "ADMINISTRATOR":
        raise HTTPException(status_code=403, detail="Vai trò ADMINISTRATOR không có quyền trên Shortlist (RBAC-01).")
    if user.role == "CATEGORY_MANAGER" and sl.created_by_id != user.id:
        raise HTTPException(status_code=403, detail="Bạn không phải chủ sở hữu Shortlist này (object-level).")
    if user.role == "MARKETING_MANAGER" and sl.status == "DRAFT":
        raise HTTPException(status_code=403, detail="Shortlist đang ở trạng thái Nháp, chưa được chia sẻ cho Marketing.")
    if user.role == "MARKETING_MANAGER" and sl.assignee_id != user.id:
        raise HTTPException(403, "Danh sách đã giao cho người phụ trách khác.")
    return sl


def _require_owner_cat(sl: Shortlist | None, user: User) -> Shortlist:
    if not sl:
        raise HTTPException(status_code=404, detail="Không tìm thấy Shortlist.")
    if user.role != "CATEGORY_MANAGER":
        raise HTTPException(status_code=403, detail="Chỉ Category Manager (chủ sở hữu) được thực hiện thao tác này.")
    if sl.created_by_id != user.id:
        raise HTTPException(status_code=403, detail="Chỉ chủ sở hữu (owner) được sửa Shortlist DRAFT.")
    return sl


def _require_version(sl: Shortlist, expected_version: int | None) -> None:
    if expected_version is not None and sl.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Xung đột phiên bản (CP-35): Shortlist đã được người khác cập nhật, vui lòng tải lại.",
        )


def _resolve_shortlist_product(sl_id: int, product_id: str, db: Session) -> tuple[ProductSKU, ShortlistItem]:
    sku = resolve_sku(db, product_id)
    if not sku:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy SKU {product_id}.")
    item = db.scalar(
        select(ShortlistItem).where(
            ShortlistItem.shortlist_id == sl_id, ShortlistItem.product_id == sku.product_id
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail=f"SKU {product_id} không có trong Shortlist #{sl_id}.")
    return sku, item


def _review_state(sl):
    questions, answers = {}, {}
    for comment in sl.comments:
        if comment.review_round != sl.review_round or not comment.product_id:
            continue
        pid = comment.product_id
        if comment.kind == "QUESTION":
            questions[pid] = max(questions.get(pid, 0), comment.id)
        if comment.kind == "REPLY" and comment.author_id == sl.created_by_id:
            answers[pid] = max(answers.get(pid, 0), comment.id)
    return questions, {pid for pid, qid in questions.items() if answers.get(pid, 0) < qid}


def _options(db, sl, user):
    steps = dict(ALLOWED_TRANSITIONS.get(sl.status, {}))
    if not sl.items and sl.status in ("SHARED", "IN_REVIEW", "NEEDS_INFO"):
        steps = {"DRAFT": {"CATEGORY_MANAGER"}}
    return steps


def _reason(db, sl, target):
    questions, pending = _review_state(sl)
    if target == "SHARED":
        ids = {item.product_id for item in sl.items}
        if not ids:
            return "Thêm ít nhất một SKU còn hàng trước khi chia sẻ."
        available = set(db.scalars(select(ProductSnapshot.product_id).where(
            ProductSnapshot.run_id == sl.run_id, ProductSnapshot.product_id.in_(ids),
            ProductSnapshot.stock_status == "IN_STOCK")))
        if ids != available:
            return "Có sản phẩm thiếu dữ liệu hoặc hết hàng trong đợt này."
    if target == "NEEDS_INFO" and not questions:
        return "Chọn SKU và gửi câu hỏi trước khi yêu cầu bổ sung."
    if target == "IN_REVIEW" and sl.status == "NEEDS_INFO" and (not questions or pending):
        return "Chủ danh sách cần trả lời từng SKU của vòng hiện tại."
    if target in ("ARCHIVED", "COMPLETED") and (questions or not sl.items or
            any(i.item_status not in FINAL_ITEM_STATUSES for i in sl.items)):
        return "Chỉ được hoàn tất khi mọi SKU đã chốt, từ chối hoặc tạm giữ và không còn câu hỏi."
    return None


def _next(db, sl, user):
    return [{"status": st, "label": STATUS_VI[st]}
            for st, roles in _options(db, sl, user).items()
            if user.role in roles and not _reason(db, sl, st)]


@router.get("/marketing-assignees")
def marketing_assignees(db: Session = Depends(get_db), user: User = Depends(require_roles(["CATEGORY_MANAGER"]))):
    rows = db.scalars(select(User).where(User.role == "MARKETING_MANAGER", User.is_active.is_(True)).order_by(User.username))
    return [{"id": m.id, "name": m.full_name or m.username, "username": m.username} for m in rows]


@router.patch("/shortlists/{shortlist_id}/assignee")
def assign_legacy(shortlist_id: int, body: AssignmentBody, db: Session = Depends(get_db),
                  user: User = Depends(require_roles(["CATEGORY_MANAGER"]))):
    sl = _require_owner_cat(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    _require_version(sl, body.expected_version)
    if sl.status not in ("SHARED","IN_REVIEW","NEEDS_INFO") or sl.assignee_id is not None:
        raise HTTPException(409, "Chỉ bổ sung người nhận cho danh sách cũ chưa được giao.")
    if not any(p["id"] == body.assignee_id for p in marketing_assignees(db, user)):
        raise HTTPException(400, "Người nhận không hợp lệ.")
    sl.assignee_id = body.assignee_id
    sl.version += 1
    audit(db,user.id,"SHORTLIST_ASSIGNED","Shortlist",sl.id,{"assignee":sl.assignee_id})
    db.commit()
    return _serialize_shortlist(sl,db,user)


def _serialize_shortlist(sl: Shortlist, db: Session, user: User) -> dict:
    run_id = sl.run_id
    questions, pending = _review_state(sl)
    items_out = []
    for it in sorted(sl.items, key=lambda x: (x.added_at, x.id)):
        sku = db.get(ProductSKU, it.product_id)
        snap = db.scalar(
            select(ProductSnapshot).where(
                ProductSnapshot.run_id == run_id, ProductSnapshot.product_id == it.product_id
            )
        )
        pred = latest_prediction(db, run_id, it.product_id)
        score = None if not pred else round(float(pred.similarity_score_oof), 4)
        items_out.append(
            {
                "product_id": it.product_id,
                "sku": sku.sku if sku else None,
                "product_name": ((snap.identity_json or {}).get("product_name") if snap else None) or (sku.product_name if sku else it.product_id),
                "decision_version": it.decision_version,
                "has_question": it.product_id in questions,
                "awaiting_reply": it.product_id in pending,
                "category_code": (snap.category_code if snap else None) or (sku.category_code if sku else None),
                "stock_status": snap.stock_status if snap else None,
                "sale_price_num": snap.sale_price_num if snap else None,
                "market_price_num": snap.market_price_num if snap else None,
                "similarity_score_oof": score,
                "similarity_score_100": None if score is None else round(score * 100, 1),
                "similarity_level": None if pred is None else pred.similarity_level,
                "mkt_note": it.mkt_note,
                "item_status": it.item_status,
                "added_at": it.added_at.isoformat() if it.added_at else None,
            }
        )

    allowed_next = _next(db, sl, user)
    receiver = db.get(User, sl.assignee_id) if sl.assignee_id else None
    owner = db.get(User, sl.created_by_id)
    comments = sorted(sl.comments, key=lambda c: (c.created_at, c.id))
    comments_out = []
    for c in comments:
        author = db.get(User, c.author_id)
        comments_out.append(
            {
                "id": c.id,
                "product_id": c.product_id,
                "kind": c.kind, "round": c.review_round,
                "body": c.body,
                "author_id": c.author_id,
                "author": author.full_name if author else "N/A",
                "author_username": author.username if author else None,
                "author_role": author.role if author else None,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
        )

    can_edit_items = user.role == "CATEGORY_MANAGER" and sl.created_by_id == user.id and sl.status == "DRAFT"
    return {
        "id": sl.id,
        "title": sl.title,
        "status": sl.status,
        "status_label": STATUS_VI[sl.status],
        "note": sl.note,
        "version": sl.version,
        "run_id": sl.run_id,
        "created_by_id": sl.created_by_id,
        "created_by": owner.username if owner else None,
        "created_at": sl.created_at.isoformat() if sl.created_at else None,
        "updated_at": sl.updated_at.isoformat() if sl.updated_at else None,
        "items": items_out,
        "comments": comments_out,
        "allowed_next": allowed_next,
        "assignee": receiver.username if receiver else None,
        "assignee_id": sl.assignee_id, "review_round": sl.review_round,
        "pending_count": len(pending),
        "can_decide": sl.status == "IN_REVIEW" and not questions,
        "can_comment": sl.status in ("IN_REVIEW", "NEEDS_INFO"),
        "can_edit_items": can_edit_items,
        "items_locked": sl.status != "DRAFT",  # SH-01
        "disclaimer": EX_01_DISCLAIMER,
    }


# ── Shortlist endpoints ──────────────────────────────────────────────────────
@router.get("/shortlists/{shortlist_id}")
def get_shortlist_detail(
    shortlist_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    sl = _require_shortlist_visible(db.get(Shortlist, shortlist_id), user)
    return _serialize_shortlist(sl, db, user)


@router.patch("/shortlists/{shortlist_id}")
def update_shortlist(
    shortlist_id: int,
    body: UpdateShortlistBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    sl = _require_owner_cat(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    if sl.status != "DRAFT":
        raise HTTPException(status_code=400, detail="Chỉ được sửa Shortlist khi ở trạng thái Nháp (DRAFT).")
    _require_version(sl, body.expected_version)
    if body.title is not None:
        if not body.title.strip():
            raise HTTPException(status_code=400, detail="Tiêu đề Shortlist không được để trống.")
        sl.title = body.title.strip()
    if body.note is not None:
        sl.note = body.note
    sl.version += 1
    audit(db, user.id, "SHORTLIST_UPDATED", "Shortlist", sl.id, {"version": sl.version})
    db.commit()
    db.refresh(sl)
    return _serialize_shortlist(sl, db, user)


@router.delete("/shortlists/{shortlist_id}")
def delete_shortlist(
    shortlist_id: int,
    expected_version: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    sl = _require_owner_cat(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    if sl.status != "DRAFT":
        raise HTTPException(status_code=400, detail="Chỉ được xóa Shortlist khi ở trạng thái Nháp (DRAFT).")
    _require_version(sl, expected_version)
    audit(db, user.id, "SHORTLIST_DELETED", "Shortlist", sl.id, {"title": sl.title})
    db.delete(sl)
    db.commit()
    return {"ok": True, "deleted_id": shortlist_id}


@router.post("/shortlists/{shortlist_id}/items", status_code=status.HTTP_201_CREATED)
def add_item_to_shortlist(
    shortlist_id: int,
    body: AddItemBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    sl = _require_owner_cat(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    # SH-01: after SHARED, list contents are immutable
    if sl.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="SH-01: Shortlist đã chia sẻ (status >= SHARED) — không được thêm/xóa SKU gốc.",
        )
    _require_version(sl, body.expected_version)

    sku = resolve_sku(db, body.product_id)
    if not sku:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy SKU {body.product_id}.")
    snap = db.scalar(
        select(ProductSnapshot).where(
            ProductSnapshot.run_id == sl.run_id, ProductSnapshot.product_id == sku.product_id
        )
    )
    if not snap:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy SKU {body.product_id} trong run {sl.run_id}.")
    if snap.stock_status != "IN_STOCK":
        raise HTTPException(
            status_code=400,
            detail=f"Vi phạm CP-26: Không thể thêm SKU hết hàng ({body.product_id}) vào Shortlist IN_STOCK.",
        )
    exists = db.scalar(
        select(ShortlistItem).where(
            ShortlistItem.shortlist_id == shortlist_id, ShortlistItem.product_id == sku.product_id
        )
    )
    if exists:
        raise HTTPException(status_code=409, detail="SKU này đã có trong Shortlist.")
    db.add(
        ShortlistItem(
            shortlist_id=shortlist_id,
            product_id=sku.product_id,
            mkt_note=body.mkt_note,
            item_status="PENDING",
        )
    )
    sl.version += 1
    audit(db, user.id, "SHORTLIST_ITEM_ADDED", "Shortlist", sl.id, {"product_id": sku.product_id, "version": sl.version})
    db.commit()
    return {"ok": True, "product_id": sku.product_id, "sku": sku.sku, "version": sl.version}


@router.delete("/shortlists/{shortlist_id}/items/{product_id}")
def remove_item_from_shortlist(
    shortlist_id: int,
    product_id: str,
    expected_version: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER"])),
):
    sl = _require_owner_cat(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    if sl.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="SH-01: Shortlist đã chia sẻ (status >= SHARED) — không được thêm/xóa SKU gốc.",
        )
    _require_version(sl, expected_version)
    sku = resolve_sku(db, product_id)
    if not sku:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy SKU {product_id}.")
    item = db.scalar(
        select(ShortlistItem).where(
            ShortlistItem.shortlist_id == shortlist_id, ShortlistItem.product_id == sku.product_id
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail=f"SKU {product_id} không có trong Shortlist.")
    db.delete(item)
    sl.version += 1
    audit(db, user.id, "SHORTLIST_ITEM_REMOVED", "Shortlist", sl.id, {"product_id": sku.product_id, "version": sl.version})
    db.commit()
    return {"ok": True, "removed_product_id": sku.product_id, "version": sl.version}


@router.post("/shortlists/{shortlist_id}/comments", status_code=status.HTTP_201_CREATED)
def add_shortlist_comment(
    shortlist_id: int,
    body: CommentBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    sl = _require_shortlist_visible(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    if sl.status not in ("IN_REVIEW", "NEEDS_INFO"):
        raise HTTPException(400, "Chỉ trao đổi trong lúc rà soát hoặc bổ sung.")
    _require_version(sl, body.expected_version)
    text = body.body.strip()
    if not text:
        raise HTTPException(400, "Nội dung không được để trống.")
    product_pid = None
    if body.product_id:
        sku, item = _resolve_shortlist_product(sl.id, body.product_id, db)
        product_pid = sku.product_id
    questions, pending = _review_state(sl)
    kind = body.kind
    if not kind:
        kind = ("QUESTION" if product_pid and user.role == "MARKETING_MANAGER" else
                "REPLY" if product_pid in pending and sl.status == "NEEDS_INFO" else "COMMENT")
    if kind not in ("QUESTION", "REPLY", "COMMENT") or (kind != "COMMENT" and not product_pid):
        raise HTTPException(400, "Vui lòng chọn một SKU cho câu hỏi hoặc phản hồi.")
    if kind == "QUESTION":
        if (sl.status != "IN_REVIEW" and not (sl.status == "NEEDS_INFO" and not questions)) or product_pid in questions:
            raise HTTPException(400, "Mỗi SKU nhận một yêu cầu trong mỗi vòng rà soát.")
        if user.role != "MARKETING_MANAGER":
            raise HTTPException(403, "Chỉ Marketing gửi yêu cầu.")
        if item.item_status in FINAL_ITEM_STATUSES:
            raise HTTPException(400, "SKU đã có kết quả cuối.")
        if sl.assignee_id is None:
            sl.assignee_id = user.id
        item.item_status = "NEEDS_INFO"
    if kind == "REPLY" and (user.id != sl.created_by_id or sl.status != "NEEDS_INFO" or product_pid not in pending):
        raise HTTPException(400, "Chưa có câu hỏi đang chờ phản hồi cho SKU này.")
    comment = ShortlistComment(
        kind=kind, review_round=sl.review_round,
        shortlist_id=sl.id,
        product_id=product_pid,
        author_id=user.id,
        body=text,
    )
    db.add(comment)
    db.flush()
    audit(
        db,
        user.id,
        "SHORTLIST_COMMENT_ADDED",
        "Shortlist",
        sl.id,
        {"comment_id": comment.id, "product_id": product_pid},
    )
    db.commit()
    db.refresh(comment)
    author = db.get(User, comment.author_id)
    return {
        "id": comment.id,
        "shortlist_id": comment.shortlist_id,
        "product_id": comment.product_id,
        "body": comment.body,
        "author_id": comment.author_id,
        "author": author.full_name if author else None,
        "author_role": author.role if author else None,
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
    }


@router.get("/shortlists/{shortlist_id}/comments")
def list_shortlist_comments(
    shortlist_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    sl = _require_shortlist_visible(db.get(Shortlist, shortlist_id), user)
    comments = sorted(sl.comments, key=lambda c: (c.created_at, c.id))
    out = []
    for c in comments:
        author = db.get(User, c.author_id)
        out.append(
            {
                "id": c.id,
                "product_id": c.product_id,
                "kind": c.kind, "round": c.review_round,
                "body": c.body,
                "author_id": c.author_id,
                "author": author.full_name if author else "N/A",
                "author_role": author.role if author else None,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
        )
    return out


@router.patch("/shortlists/{shortlist_id}/status")
def transition_shortlist_status(
    shortlist_id: int,
    body: StatusBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    sl = _require_shortlist_visible(db.get(Shortlist, shortlist_id, with_for_update=True), user)
    allowed = _options(db, sl, user)
    if body.new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Không thể chuyển trạng thái từ {sl.status} sang {body.new_status}.",
        )
    if user.role not in allowed[body.new_status]:
        raise HTTPException(
            status_code=403,
            detail=f"Vai trò {user.role} không có quyền chuyển {sl.status} → {body.new_status}.",
        )
    if user.role == "CATEGORY_MANAGER" and sl.created_by_id != user.id:
        raise HTTPException(status_code=403, detail="Chỉ chủ sở hữu Shortlist được thực hiện chuyển trạng thái này.")
    if sl.version != body.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Xung đột phiên bản (CP-35): Shortlist đã được người khác cập nhật, vui lòng tải lại.",
        )
    reason = _reason(db, sl, body.new_status)
    if reason:
        raise HTTPException(400, reason)
    if body.new_status == "SHARED":
        choices = marketing_assignees(db, user)
        target = body.assignee_id or (choices[0]["id"] if len(choices) == 1 else None)
        if not any(x["id"] == target for x in choices):
            raise HTTPException(400, "Chọn người phụ trách Marketing đang hoạt động.")
        sl.assignee_id = target
    if body.new_status == "DRAFT":
        sl.assignee_id = None
        sl.review_round += 1
    if body.new_status == "IN_REVIEW":
        if sl.status == "SHARED":
            sl.assignee_id = user.id
        else:
            sl.review_round += 1
            for item in sl.items:
                if item.item_status == "NEEDS_INFO":
                    item.item_status = "IN_REVIEW"

    old_status = sl.status
    sl.status = body.new_status
    if body.note is not None:
        sl.note = body.note
    sl.version += 1
    audit(
        db,
        user.id,
        "SHORTLIST_STATUS_CHANGE",
        "Shortlist",
        sl.id,
        {"from": old_status, "to": body.new_status, "note": body.note, "version": sl.version, "assignee": sl.assignee_id},
    )
    db.commit()
    db.refresh(sl)
    return {
        "id": sl.id,
        "status": sl.status,
        "status_label": STATUS_VI[sl.status],
        "version": sl.version,
        "allowed_next": _next(db, sl, user),
    }


# ── Decision records (immutable) ─────────────────────────────────────────────
def _parse_filter_dt(value: str | None, end_of_day: bool = False) -> datetime | None:
    if not value:
        return None
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        date_only = len(s) == 10
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Định dạng ngày không hợp lệ: {value}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if date_only and end_of_day:
        dt = dt + timedelta(days=1) - timedelta(microseconds=1)
    return dt


def _decision_query(db: Session, **filters):
    stmt = select(DecisionRecord)
    date_from = filters.get("date_from")
    date_to = filters.get("date_to")
    if date_from and date_to and _parse_filter_dt(str(date_from)) > _parse_filter_dt(str(date_to), end_of_day=True):
        raise HTTPException(400, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    if date_from:
        d = _parse_filter_dt(str(date_from))
        stmt = stmt.where(DecisionRecord.decided_at >= d)
    if date_to:
        raw = str(date_to).strip()
        if len(raw) == 10:
            d = _parse_filter_dt(raw, end_of_day=True)
            stmt = stmt.where(DecisionRecord.decided_at <= d)
        else:
            d = _parse_filter_dt(raw)
            stmt = stmt.where(DecisionRecord.decided_at <= d)
    if filters.get("decision_status"):
        stmt = stmt.where(DecisionRecord.decision_status == str(filters["decision_status"]).upper())
    if filters.get("option_group"):
        stmt = stmt.where(DecisionRecord.option_group == str(filters["option_group"]).upper())
    if filters.get("objective"):
        stmt = stmt.where(DecisionRecord.objective == str(filters["objective"]).upper())
    if filters.get("run_id"):
        stmt = stmt.where(DecisionRecord.run_id == str(filters["run_id"]))
    if filters.get("model_version"):
        stmt = stmt.where(DecisionRecord.model_version == str(filters["model_version"]))
    if filters.get("score_source"):
        stmt = stmt.where(DecisionRecord.score_source == str(filters["score_source"]).upper())
    if filters.get("shortlist_id") is not None:
        stmt = stmt.where(DecisionRecord.shortlist_id == filters["shortlist_id"])
    if filters.get("product_id"):
        sku = resolve_sku(db, str(filters["product_id"]))
        stmt = stmt.where(DecisionRecord.product_id == (sku.product_id if sku else str(filters["product_id"])))
    actor = filters.get("actor") or filters.get("decided_by")
    if actor:
        actor_users = db.scalars(
            select(User).where(
                (User.username.ilike(f"%{actor}%")) | (User.full_name.ilike(f"%{actor}%"))
            )
        ).all()
        ids = [u.id for u in actor_users]
        if not ids:
            return ([], 0) if "_page" in filters else []
        stmt = stmt.where(DecisionRecord.decided_by_id.in_(ids))
    if filters.get("category_code"):
        cat = str(filters["category_code"])
        stored = DecisionRecord.evidence_json["product_snapshot"]["category_code"].as_string()
        original = select(ProductSnapshot.category_code).where(
            ProductSnapshot.product_id == DecisionRecord.product_id,
            ProductSnapshot.run_id == DecisionRecord.run_id).scalar_subquery()
        stmt = stmt.where(func.coalesce(stored, original) == cat)
    stmt = stmt.order_by(DecisionRecord.decided_at.desc(), DecisionRecord.id.desc())
    if "_page" in filters:
        offset, limit = filters["_page"]
        total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(DecisionRecord.id).order_by(None).subquery()))
        return db.scalars(stmt.offset(offset).limit(limit)).all(), total
    return db.scalars(stmt).all()


def _serialize_decision(d: DecisionRecord, db: Session) -> dict:
    ev = d.evidence_json or {}
    frozen = ev.get("product_snapshot") or {}
    if not frozen and d.product_id:
        old = db.scalar(select(ProductSnapshot).where(ProductSnapshot.run_id == d.run_id,
                                                      ProductSnapshot.product_id == d.product_id))
        frozen = (old.identity_json or {}) if old else {}
    category = frozen.get("category_code")
    author = ev.get("actor_snapshot") or {}
    actor = db.get(User, d.decided_by_id)
    evidence = []
    if d.result_id is not None and d.selected_alternative_id is not None:
        rows = db.scalars(
            select(RuleEvidence).where(RuleEvidence.alternative_id == d.selected_alternative_id)
        ).all()
        evidence = [
            {"rule_id": e.rule_id, "evidence_json": e.evidence_json}
            for e in rows
        ]
    return {
        "id": d.id,
        "product_id": d.product_id,
        "sku": frozen.get("sku"),
        "product_name": frozen.get("product_name", d.product_id),
        "category_code": category,
        "category_name": CATEGORY_NAMES.get(category, category),
        "category_display_name": DISPLAY_NAMES.get(category, category),
        "evaluation_id": d.evaluation_id, "scenario_id": d.scenario_id,
        "test_sample": ev.get("test_sample"),
        "shortlist_id": d.shortlist_id,
        "result_id": d.result_id,
        "selected_alternative_id": d.selected_alternative_id,
        "run_id": d.run_id,
        "model_version": d.model_version,
        "score_source": d.score_source,
        "objective": d.objective,
        "option_group": d.option_group,
        "decision_status": d.decision_status,
        "selected_rule_id": d.selected_rule_id,
        "evidence_json": d.evidence_json,
        "evidence": evidence,
        "rationale": d.rationale,
        "note": d.note,
        "decided_by_id": d.decided_by_id,
        "decided_by": author.get("name") or (actor.full_name if actor else "N/A"),
        "decided_by_username": author.get("username") or (actor.username if actor else None),
        "decided_at": d.decided_at.isoformat() if d.decided_at else None,
        "disclaimer": EX_01_DISCLAIMER,
    }


@router.post("/decisions", status_code=status.HTTP_201_CREATED)
def create_decision(
    body: DecisionCreateBody,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    objective = body.objective.strip().upper()
    option_group = body.option_group.strip().upper()
    decision_status = body.decision_status.strip().upper()
    if objective not in DECISION_OBJECTIVES:
        raise HTTPException(status_code=400, detail=f"Objective không hợp lệ: {body.objective}")
    if option_group not in OPTION_GROUPS:
        raise HTTPException(status_code=400, detail=f"Nhóm phương án không hợp lệ: {body.option_group}")
    if decision_status not in DECISION_STATUSES:
        raise HTTPException(status_code=400, detail=f"Trạng thái quyết định không hợp lệ: {body.decision_status}")
    if option_group == "BLOCKED" and decision_status == "SELECTED":
        raise HTTPException(status_code=400, detail="Không thể chọn (SELECTED) phương án BLOCKED — khóa đẩy bán.")
    if body.score_source is not None and body.score_source.upper() not in SCORE_SOURCES:
        raise HTTPException(status_code=400, detail=f"Score_Source không hợp lệ: {body.score_source}")

    is_new = objective == "NEW_PRODUCT_EVALUATION"
    is_scenario = objective == "WHAT_IF_ANALYSIS"
    if (is_new != (body.evaluation_id is not None) or is_scenario != (body.scenario_id is not None)
            or ((is_new or is_scenario) and body.shortlist_id is not None)):
        raise HTTPException(400, "Mục tiêu phải khớp với lần đánh giá hoặc kịch bản đã lưu.")
    if body.result_id is not None or body.selected_alternative_id is not None:
        raise HTTPException(400, "Kết quả và phương án được máy chủ xác định.")
    sl = item = source = None
    if is_new or is_scenario:
        source = (db.get(NewProductEvaluation, body.evaluation_id) if is_new
                  else db.get(WhatIfScenario, body.scenario_id))
        if not source:
            raise HTTPException(404, "Không có lần phân tích này.")
        if source.created_by_id != user.id or user.role != ("CATEGORY_MANAGER" if is_new else "MARKETING_MANAGER"):
            raise HTTPException(403, "Chỉ người thực hiện phân tích được lưu quyết định từ kết quả này.")
    if is_new:
        if body.product_id:
            raise HTTPException(400, "Đánh giá mới chưa có SKU trong danh mục.")
        sku = SimpleNamespace(product_id=None, sku=None)
    else:
        sku = resolve_sku_or_404(db, body.product_id or (source.product_id if source else ""))
        if is_scenario and sku.product_id != source.product_id:
            raise HTTPException(409, "SKU khác với kịch bản.")
    if body.shortlist_id is not None:
        sl = _require_shortlist_visible(db.get(Shortlist, body.shortlist_id, with_for_update=True), user)
        if sl.status != "IN_REVIEW" or _review_state(sl)[0]:
            raise HTTPException(400, "Chỉ chốt trong lúc rà soát và khi đã giải quyết mọi câu hỏi.")
        item = next((i for i in sl.items if i.product_id == sku.product_id), None)
        if not item or decision_status not in ("SELECTED", "ON_HOLD", "REJECTED"):
            raise HTTPException(400, "Chọn dòng hợp lệ. Hãy dùng phần trao đổi để yêu cầu bổ sung.")
        if (item.item_status in FINAL_ITEM_STATUSES or body.expected_version != sl.version
                or body.expected_item_version != item.decision_version):
            raise HTTPException(409, "Dòng đã được xử lý hoặc danh sách đã đổi. Hãy tải lại.")
    run_id = source.run_id if source else (sl.run_id if sl else active_run_id(db))
    evidence_snapshot = {k: v for k, v in body.evidence_json.items() if k in ("context", "compared", "note")}
    if is_new:
        identity = {"sku": None, "product_name": source.product_name, "category_code": source.category_code}
    else:
        snap = db.scalar(select(ProductSnapshot).where(ProductSnapshot.run_id == run_id,
                                                       ProductSnapshot.product_id == sku.product_id))
        if not snap:
            raise HTTPException(409, "Không có SKU này trong đợt dữ liệu đã chọn.")
        identity = {**(snap.identity_json or {}), "sku": sku.sku, "category_code": snap.category_code}
        identity.setdefault("product_name", sku.product_name)
    category = identity["category_code"]
    if source:
        model_version = source.model_version
        score_source = "LIVE_INFERENCE" if is_new else "SCENARIO"
        result_side = (source.result_json or {}) if is_new else source.scenario_json
        options = result_side.get("options" if is_new else "decision_options")
        if options is None:
            raise HTTPException(409, "Kết quả cũ thiếu căn cứ. Hãy tính lại.")
        attrs = source.input_json if is_new else result_side["attributes"]
        score = result_side["similarity_score"]
        evidence_snapshot.update(evaluation_id=body.evaluation_id, scenario_id=body.scenario_id,
            input=source.input_json, result={k:v for k,v in result_side.items() if k not in ("decision_options","options")})
        if is_new:
            evidence_snapshot["derived"] = source.derived_json
        else:
            evidence_snapshot.update(baseline=source.baseline_json, delta=source.delta_json)
    else:
        pred = latest_prediction(db, run_id, sku.product_id)
        if not pred or pred.eval_source not in ("OOF_TRAIN", "TEST"):
            raise HTTPException(409, "Thiếu điểm hợp lệ của đúng đợt.")
        model_version, score_source, score = pred.model_version, pred.eval_source, pred.similarity_score_oof
        rules = list(db.scalars(select(AprioriRule).where(AprioriRule.run_id == run_id,
                                AprioriRule.category_code.in_([category, "ALL"]))))
        options = evaluate_sku_rules(snap, pred, rules, category_code=category)
        attrs = {k:getattr(snap,k) for k in ("sale_price_num","market_price_num","discount_percent",
            "stock_status","has_gift","has_promo_text_clean","has_deal","deal_progress_raw",
            "is_combo_pack","is_clearance_sale","deep_discount_30pct")}
    if ((body.expected_run_id is not None and body.expected_run_id != run_id)
            or (body.expected_model_version is not None and body.expected_model_version != model_version)
            or (body.score_source and body.score_source.upper() != score_source)):
        raise HTTPException(409, "Đợt, mô hình hoặc nguồn điểm đã đổi. Hãy tải lại.")
    option_snapshot = next((o for o in options if o["rule_id"] == body.selected_rule_id), {})
    if body.selected_rule_id:
        rule_obj = db.scalar(select(AprioriRule).where(AprioriRule.run_id == run_id,
                                                       AprioriRule.rule_id == body.selected_rule_id))
        if not rule_obj:
            raise HTTPException(400, f"Luật {body.selected_rule_id} không tồn tại trong đợt này.")
        if rule_obj.category_code not in (category, "ALL") or not option_snapshot:
            raise HTTPException(400, f"Luật {body.selected_rule_id} không thuộc ngành {category}.")
        if option_snapshot["option_group"] != option_group or rule_obj.model_version != model_version:
            raise HTTPException(409, "Nhóm ưu đãi hoặc phiên bản không khớp. Hãy tải lại.")
        evidence_snapshot.update(sample_counts(run_id, [rule_obj]).get(rule_obj.rule_id, {}))
        evidence_snapshot["rule"] = {**option_snapshot, "model_version": model_version}
    elif options or decision_status == "SELECTED" or option_group != "NEEDS_DATA":
        raise HTTPException(400, "Thiếu bằng chứng (DM-01). Chọn phương án cụ thể của sản phẩm.")
    if decision_status == "SELECTED" and option_group != "PRIORITY":
        raise HTTPException(400, "Chỉ được chọn phương án đủ điều kiện. Hãy tạm giữ hoặc từ chối.")
    if not (body.rationale or "").strip():
        raise HTTPException(400, "Hãy ghi lý do quyết định.")
    if ((sl or source or decision_status == "SELECTED") and
            (not body.expected_run_id or not body.expected_model_version)):
        raise HTTPException(409, "Thiếu phiên bản đối chiếu. Mở lại kết quả rồi lưu.")
    match_status = option_snapshot.get("match_status")
    test_count = db.scalar(select(func.count()).select_from(ProductSnapshot).where(
        ProductSnapshot.run_id == run_id, ProductSnapshot.category_code == category, ProductSnapshot.split_set == "TEST"))
    evidence_snapshot.update(product_snapshot=identity, actor_snapshot={"name":user.full_name,"username":user.username},
        attributes=attrs, sale_price=attrs.get("sale_price_num"), market_price=attrs.get("market_price_num"),
        similarity_score_oof=score, score_source=score_source, match_status=match_status,
        category_code=category, test_sample=test_count,
        review_round=sl.review_round if sl else None, shortlist_version=sl.version if sl else None)

    result = DecisionResult(
        objective=objective,
        run_id=run_id,
        model_version=model_version,
        product_id=sku.product_id,
        shortlist_id=sl.id if sl else None,
        score_source=score_source,
        created_by_id=user.id,
        result_json={
            "objective": objective,
            "option_group": option_group,
            "decision_status": decision_status,
            "selected_rule_id": body.selected_rule_id,
            "evidence": evidence_snapshot,
            "product_id": sku.product_id,
            "sku": sku.sku,
        },
    )
    db.add(result)
    db.flush()

    alt = RecommendationAlternative(
        result_id=result.id,
        alternative_group=ALTERNATIVE_GROUP_BY_OPTION[option_group],
        option_group=option_group,
        rule_id=body.selected_rule_id,
        rank_order=option_snapshot.get("rank_in_group", 1),
        match_status=match_status,
        reason=body.rationale,
        alternative_json={
            "option_group": option_group,
            "rule_id": body.selected_rule_id,
            "decision_status": decision_status,
            "selected_option": option_snapshot,
        },
    )
    db.add(alt)
    db.flush()

    db.add(
        RuleEvidence(
            alternative_id=alt.id,
            rule_id=body.selected_rule_id or "N/A",
            evidence_json=evidence_snapshot,
        )
    )

    rec = DecisionRecord(
        evaluation_id=body.evaluation_id, scenario_id=body.scenario_id,
        run_id=run_id,
        model_version=model_version,
        product_id=sku.product_id,
        shortlist_id=sl.id if sl else None,
        result_id=result.id,
        selected_alternative_id=alt.id,
        objective=objective,
        option_group=option_group,
        decision_status=decision_status,
        score_source=score_source,
        selected_rule_id=body.selected_rule_id,
        evidence_json=evidence_snapshot,
        rationale=body.rationale,
        note=body.note,
        decided_by_id=user.id,
    )
    db.add(rec)
    db.flush()

    if sl is not None:
        item.item_status = ITEM_STATUS_BY_DECISION[decision_status]
        item.decision_version += 1
        sl.version += 1

    audit(
        db,
        user.id,
        "DECISION_RECORDED",
        "DecisionRecord",
        rec.id,
        {
            "product_id": sku.product_id,
            "shortlist_id": sl.id if sl else None,
            "rule_id": body.selected_rule_id,
            "option_group": option_group,
            "decision_status": decision_status,
            "run_id": run_id,
            "model_version": model_version,
            "score_source": score_source,
        },
    )
    db.commit()
    db.refresh(rec)
    out = _serialize_decision(rec, db)
    out["ok"] = True
    return out


@router.get("/decisions")
def list_decisions(
    paged: bool = False,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    actor: Optional[str] = None,
    decided_by: Optional[str] = None,
    category_code: Optional[str] = None,
    decision_status: Optional[str] = None,
    option_group: Optional[str] = None,
    product_id: Optional[str] = None,
    shortlist_id: Optional[int] = None,
    objective: Optional[str] = None,
    run_id: Optional[str] = None,
    model_version: Optional[str] = None,
    score_source: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total = _decision_query(
        db, _page=(offset, limit),
        date_from=date_from,
        date_to=date_to,
        actor=actor,
        decided_by=decided_by,
        category_code=category_code,
        decision_status=decision_status,
        option_group=option_group,
        product_id=product_id,
        shortlist_id=shortlist_id,
        objective=objective,
        run_id=run_id,
        model_version=model_version,
        score_source=score_source,
    )
    page = [_serialize_decision(d, db) for d in rows]
    return {"rows": page, "total": total} if paged else page


@router.get("/decisions/{decision_id}")
def get_decision(
    decision_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rec = db.get(DecisionRecord, decision_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Không tìm thấy Decision_Record.")
    out = _serialize_decision(rec, db)
    alternatives = []
    if rec.result_id is not None:
        alts = db.scalars(
            select(RecommendationAlternative)
            .where(RecommendationAlternative.result_id == rec.result_id)
            .order_by(RecommendationAlternative.rank_order, RecommendationAlternative.id)
        ).all()
        for a in alts:
            evs = db.scalars(select(RuleEvidence).where(RuleEvidence.alternative_id == a.id)).all()
            alternatives.append(
                {
                    "id": a.id,
                    "alternative_group": a.alternative_group,
                    "option_group": a.option_group,
                    "rule_id": a.rule_id,
                    "rank_order": a.rank_order,
                    "match_status": a.match_status,
                    "reason": a.reason,
                    "alternative_json": a.alternative_json,
                    "evidence": [{"rule_id": e.rule_id, "evidence_json": e.evidence_json} for e in evs],
                }
            )
    out["alternatives"] = alternatives
    return out
