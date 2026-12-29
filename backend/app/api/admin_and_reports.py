from __future__ import annotations

from app.services.decision_report import write_business_rows, _cell

import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from app.services.etl_loader import check_ready, load_tables, _sha256_models
from sqlalchemy.orm import Session

from app.api.collaboration import _decision_query, _serialize_decision
from app.core.config import settings
from app.core.security import get_current_user, require_roles
from app.db.models import (
    AprioriRule,
    AuditLog,
    CategoryRef,
    CategoryVersionThreshold,
    DataRun,
    DecisionRecord,
    ModelArtifactVersion,
    ProductSKU,
    ProductSnapshot,
    SKUPrediction,
    User,
)
from app.db.session import get_db
from app.services.app_utils import (
    active_run_id,
    audit,
    latest_model,
    latest_prediction,
    model_readiness,
    resolve_sku_or_404,
)
from app.services.constants import (
    CATEGORY_NAMES,
    EX_01_DISCLAIMER,
    SMALL_SAMPLE_CATEGORIES,
    VALID_CATEGORIES,
)
from app.services.dss_engine import build_options_payload, evaluate_sku_rules

router = APIRouter(prefix="/api/v1", tags=["Catalog (S02-S04), Reports (S12) & Admin (S13)"])


def _threshold_map(db: Session, run_id: str, model_version: str | None) -> dict[str, float | None]:
    if not model_version:
        return {}
    rows = db.scalars(
        select(CategoryVersionThreshold).where(
            CategoryVersionThreshold.run_id == run_id,
            CategoryVersionThreshold.model_version == model_version,
        )
    ).all()
    return {r.category_code: r.q80_threshold for r in rows}


# ── S03: Chi tiết đầy đủ 1 SKU ───────────────────────────────────────────
@router.get("/products/{product_id}", tags=["Catalog (S02-S03)"])
def get_product_detail(
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    run_id = active_run_id(db)
    sku = resolve_sku_or_404(db, product_id)
    snap = db.scalar(
        select(ProductSnapshot).where(
            ProductSnapshot.run_id == run_id, ProductSnapshot.product_id == sku.product_id
        )
    )
    pred = latest_prediction(db, run_id, sku.product_id)
    mv = latest_model(db)
    thresholds = _threshold_map(db, run_id, pred.model_version if pred else (mv.model_version if mv else None))
    rules = db.scalars(
        select(AprioriRule).where(
            AprioriRule.run_id == run_id,
            AprioriRule.category_code.in_([sku.category_code, "ALL"]),
        )
    ).all()
    options = evaluate_sku_rules(snap, pred, list(rules), category_code=sku.category_code) if snap else []
    payload = build_options_payload(options, "PROMOTION_SELECTION")
    return {
        "product_id": sku.product_id,
        "sku": sku.sku,
        "product_name": sku.product_name,
        "brand_name": sku.brand_name,
        "category_code": sku.category_code,
        "category_name": CATEGORY_NAMES.get(sku.category_code, sku.category_code),
        "q80_threshold": thresholds.get(sku.category_code, thresholds.get("ALL")),
        "product_url": sku.product_url,
        "run_id": run_id,
        "model_version": mv.model_version if mv else None,
        "snapshot": None
        if not snap
        else {
            "category_code": snap.category_code,
            "split_set": snap.split_set,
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
        },
        "prediction": None
        if not pred
        else {
            "eval_source": pred.eval_source,
            "score_source": pred.eval_source,
            "similarity_score_oof": round(float(pred.similarity_score_oof), 4),
            "similarity_score_100": round(float(pred.similarity_score_oof) * 100, 1),
            "similarity_level": pred.similarity_level,
            "model_version": pred.model_version,
        },
        "options": options,
        "option_groups": payload["groups"],
        "counts": payload["counts"],
        "group_order": payload["group_order"],
        "group_labels": payload["group_labels"],
        "empty_message": payload["empty_message"],
        "small_sample_warning": sku.category_code in SMALL_SAMPLE_CATEGORIES,
        "disclaimer": EX_01_DISCLAIMER,
    }


# ── S04: Phân tích cụm chi tiết (T1 + T2 + cảnh báo mẫu nhỏ C156/C103) ──
def _cluster_payload(db: Session) -> dict[str, Any]:
    run_id = active_run_id(db)
    mv = latest_model(db)
    model_version = mv.model_version if mv else None
    thresholds = _threshold_map(db, run_id, model_version)

    t1_rows = db.execute(
        select(
            ProductSnapshot.cluster_t1,
            func.count().label("total"),
            func.avg(ProductSnapshot.sale_price_num).label("avg_price"),
            func.count().filter(ProductSnapshot.stock_status == "IN_STOCK").label("in_stock"),
            func.count().filter(ProductSnapshot.is_best_seller_q80.is_(True)).label("bs_cnt"),
        )
        .where(ProductSnapshot.run_id == run_id)
        .group_by(ProductSnapshot.cluster_t1)
        .order_by(ProductSnapshot.cluster_t1)
    ).all()
    t2_rows = db.execute(
        select(
            ProductSnapshot.cluster_t1,
            ProductSnapshot.cluster_t2,
            func.count().label("total"),
            func.count().filter(ProductSnapshot.stock_status == "IN_STOCK").label("in_stock"),
            func.count().filter(ProductSnapshot.is_best_seller_q80.is_(True)).label("bs_cnt"),
        )
        .where(ProductSnapshot.run_id == run_id)
        .group_by(ProductSnapshot.cluster_t1, ProductSnapshot.cluster_t2)
        .order_by(ProductSnapshot.cluster_t1, ProductSnapshot.cluster_t2)
    ).all()

    cats = db.scalars(select(CategoryRef).order_by(CategoryRef.category_code)).all()
    cat_stats = []
    for c in cats:
        if c.category_code == "ALL":
            continue
        test_n = db.scalar(
            select(func.count())
            .select_from(ProductSnapshot)
            .where(
                ProductSnapshot.run_id == run_id,
                ProductSnapshot.category_code == c.category_code,
                ProductSnapshot.split_set == "TEST",
            )
        ) or 0
        cat_stats.append(
            {
                "category_code": c.category_code,
                "category_name": c.category_name,
                "q80_threshold": thresholds.get(c.category_code),
                "test_count": int(test_n),
                "small_sample_warning": int(test_n) < 30,
                "small_sample_badge": (
                    f"Cảnh báo mẫu nhỏ trên tập TEST ({c.category_code}: n={int(test_n)})"
                    if int(test_n) < 30
                    else None
                ),
            }
        )

    return {
        "run_id": run_id,
        "model_version": model_version,
        "tier1": [
            {
                "cluster_t1": r.cluster_t1,
                "cluster_name": f"Cụm T1 #{r.cluster_t1}",
                "total": int(r.total),
                "in_stock": int(r.in_stock or 0),
                "best_sellers": int(r.bs_cnt or 0),
                "bs_rate_pct": round((int(r.bs_cnt or 0) / int(r.total)) * 100, 1) if r.total else 0,
                "avg_price": round(float(r.avg_price or 0), 0),
                "note": "Không chặn cứng SKU IN_STOCK thuộc C3 (CP-04/SG-01)." if r.cluster_t1 == 3 else None,
            }
            for r in t1_rows
        ],
        "tier2": [
            {
                "cluster_t1": r.cluster_t1,
                "cluster_t2": r.cluster_t2 or "N/A",
                "total": int(r.total),
                "in_stock": int(r.in_stock or 0),
                "best_sellers": int(r.bs_cnt or 0),
            }
            for r in t2_rows
        ],
        "categories": cat_stats,
        "small_sample_badges": [
            f"Cảnh báo mẫu nhỏ trên tập TEST ({cat}: n={n})" for cat, n in SMALL_SAMPLE_CATEGORIES.items()
        ],
        "tier1_count": len(t1_rows),
        "tier2_count": len(t2_rows),
        "note": "Cluster_Tier1/2 chỉ dùng mô tả phân khúc, không loại bỏ cứng SKU IN_STOCK (CP-04).",
        "disclaimer": EX_01_DISCLAIMER,
    }


@router.get("/clusters/summary", tags=["Segments (S04)"])
def cluster_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _cluster_payload(db)


@router.get("/clusters/detail", tags=["Segments (S04)"])
def cluster_detail(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _cluster_payload(db)


# ── S12: Xuất báo cáo quyết định dạng CSV (UTF-8 BOM + EX-01) ────────────
def _export_decisions_csv(
    db: Session,
    *,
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
    business: bool = False,
):
    rows = _decision_query(
        db,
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
    serialized = [_serialize_decision(d, db) for d in rows]

    buf = io.StringIO()
    writer = csv.writer(buf)
    if business:
        write_business_rows(writer, serialized)
    else:
        writer.writerow(
            [
                "ID", "Run_ID", "Model_Version", "Score_Source", "Product_ID", "SKU", "Product_Name",
                "Category_Code", "Shortlist_ID", "Objective", "Option_Group", "Decision_Status",
                "Rule_ID", "Evidence_JSON", "Rationale", "Note", "Decided_By", "Decided_At",
            ]
        )
        for d in serialized:
            writer.writerow(_cell(value) for value in
                [
                    d["id"], d["run_id"], d["model_version"], d["score_source"], d["product_id"],
                    d.get("sku") or "", d.get("product_name") or "", d.get("category_code") or "",
                    d.get("shortlist_id") or "", d["objective"], d["option_group"], d["decision_status"],
                    d.get("selected_rule_id") or "", json.dumps(d.get("evidence_json") or {}, ensure_ascii=False),
                    d.get("rationale") or "", d.get("note") or "", d.get("decided_by") or "",
                    d.get("decided_at") or "",
                ]
            )
    writer.writerow([])
    writer.writerow(["EX-01", EX_01_DISCLAIMER])
    data = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(data),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="hasaki_dss_decisions_export.csv"',
            "X-EX-01-Disclaimer": "included",
        },
    )


@router.get("/reports/decisions/export", tags=["Reports (S12)"])
def export_decisions(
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
    business: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    return _export_decisions_csv(
        db,
        business=business,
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


@router.get("/reports/decisions.csv", tags=["Reports (S12)"])
def export_decisions_legacy(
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
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(["CATEGORY_MANAGER", "MARKETING_MANAGER"])),
):
    return _export_decisions_csv(
        db,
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


# ── S13: Quản trị hệ thống (CHỈ ADMINISTRATOR) ───────────────────────────
class UserCreateBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    full_name: str = Field(..., min_length=1, max_length=128)
    role: str = "CATEGORY_MANAGER"
    password: str = Field(..., min_length=6, max_length=128)


class UserUpdateBody(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=128)
    role: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    is_active: Optional[bool] = None


def _serialize_run(r: DataRun) -> dict[str, Any]:
    return {
        "run_id": r.run_id,
        "schema_version": r.schema_version,
        "region": r.region,
        "status": r.status,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "ended_at": r.ended_at.isoformat() if r.ended_at else None,
        "activated_at": r.activated_at.isoformat() if r.activated_at else None,
        "manifest": r.manifest_json,
    }


def _serialize_model(m: ModelArtifactVersion) -> dict[str, Any]:
    return {
        "model_version": m.model_version,
        "sklearn_version": m.sklearn_version,
        "best_threshold_f1": m.best_threshold_f1,
        "similarity_p50": m.similarity_p50,
        "similarity_p75": m.similarity_p75,
        "status": m.status,
        "is_ready": m.status == "READY",
        "checksum_sha256": m.checksum_sha256,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "q80_table": (m.metadata_json or {}).get("q80_table", {}),
    }


def _load_model_metrics() -> dict[str, Any] | None:
    metric_file = Path(settings.artifacts_path).parent / "reference" / "model_outputs" / "model_metrics_summary.json"
    for candidate in (metric_file, Path(settings.artifacts_path) / "models" / "model_metrics_summary.json"):
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                return None
    return None


@router.get("/admin/system-status", tags=["Admin (S13)"])
def admin_system_status(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    runs = db.scalars(select(DataRun).order_by(DataRun.run_id.desc())).all()
    models = db.scalars(select(ModelArtifactVersion).order_by(ModelArtifactVersion.created_at.desc())).all()
    mv, ready, reason = model_readiness(db)
    return {
        "active_run_id": active_run_id(db),
        "runs": [_serialize_run(r) for r in runs],
        "models": [_serialize_model(m) for m in models],
        "model_status": mv.status if mv else "UNAVAILABLE",
        "flow_b_ready": ready,
        "flow_b_reason": reason,
        "model_metrics": _load_model_metrics(),
        "thresholds": {
            "p50": mv.similarity_p50 if mv else None,
            "p75": mv.similarity_p75 if mv else None,
        },
        "security_note": "Không hỗ trợ tải lên file .joblib qua web API; artifact chỉ được kiểm định offline.",
        "disclaimer": EX_01_DISCLAIMER,
    }


@router.get("/admin/data-runs", tags=["Admin (S13)"])
def admin_data_runs(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    runs = db.scalars(select(DataRun).order_by(DataRun.run_id.desc())).all()
    models = db.scalars(select(ModelArtifactVersion).order_by(ModelArtifactVersion.created_at.desc())).all()
    return {
        "active_run_id": active_run_id(db),
        "runs": [_serialize_run(r) for r in runs],
        "data_runs": [_serialize_run(r) for r in runs],
        "models": [_serialize_model(m) for m in models],
        "disclaimer": EX_01_DISCLAIMER,
    }


def _active_or_404(db: Session, run_id: str) -> DataRun:
    run = db.get(DataRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy DataRun {run_id}.")
    return run


# ── Data version staging / validation / atomic activation ─────────────────
def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _unique_csv_values(path: Path, column: str) -> set[str]:
    values: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or column not in reader.fieldnames:
            return set()
        for row in reader:
            values.add(str(row.get(column, "")).strip())
    return values


class DataVersionImportBody(BaseModel):
    run_id: Optional[str] = None
    model_version: Optional[str] = None
    action: str = "import"  # import (stage+validate+activate) | stage | validate | rollback
    artifacts_dir: Optional[str] = None
    manifest: Optional[dict[str, Any]] = None
    files: Optional[dict[str, str]] = None  # filename -> expected sha256
    activate: bool = True


def _fail_import(db: Session, admin: User, candidate_run_id: str | None, manifest: dict | None, errors: list[str]):
    db.rollback()
    if candidate_run_id and not db.get(DataRun, candidate_run_id):
        failed = DataRun(
            run_id=candidate_run_id,
            schema_version=str((manifest or {}).get("Schema_Version") or "N/A")[:16],
            region=str((manifest or {}).get("Region") or "UNKNOWN")[:64],
            status="FAILED",
            manifest_json={"validation_errors": errors, "manifest": manifest or {}},
        )
        db.add(failed)
        db.flush()
        audit(db, admin.id, "DATA_VERSION_IMPORT_FAILED", "DataRun", candidate_run_id, {"errors": errors})
        db.commit()
    raise HTTPException(
        status_code=400,
        detail="Import dữ liệu thất bại (giữ nguyên bản ACTIVE hiện tại): " + "; ".join(errors),
    )


@router.post("/admin/data-versions/import", tags=["Admin (S13)"])
def admin_import_data_version(
    body: DataVersionImportBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    action = (body.action or "import").strip().lower()
    if action not in ("rollback", "stage", "validate", "import"):
        raise HTTPException(400, "Thao tác phiên bản không hợp lệ.")
    db.execute(text("SELECT pg_advisory_xact_lock(1216953)"))
    current_active = db.scalar(select(DataRun).where(DataRun.status == "ACTIVE"))

    # ── Rollback: re-activate an existing ARCHIVED/VALIDATED run (no cascade on history) ──
    if action == "rollback":
        target_id = (body.run_id or "").strip()
        if not target_id:
            raise HTTPException(status_code=400, detail="Rollback cần run_id của phiên bản muốn kích hoạt lại.")
        target = db.get(DataRun, target_id)
        if not target:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy DataRun {target_id} để rollback.")
        if target.status not in ("ARCHIVED", "VALIDATED", "ACTIVE"):
            raise HTTPException(status_code=400, detail=f"Không thể rollback về DataRun đang ở trạng thái {target.status}.")
        try:
            check_ready(db, target, publish=target.status != "ACTIVE")
        except Exception as exc:
            db.rollback()
            raise HTTPException(400, "Không thể khôi phục. Kiểm tra đủ bảng dữ liệu và mô hình.") from exc
        if target.status != "ACTIVE":
            if current_active and current_active.run_id != target.run_id:
                current_active.status = "ARCHIVED"
                db.flush()
            target.status = "ACTIVE"
            target.activated_at = datetime.now().astimezone()
            audit(
                db,
                admin.id,
                "DATA_VERSION_ROLLBACK",
                "DataRun",
                target.run_id,
                {"previous_active_run_id": current_active.run_id if current_active else None},
            )
            db.commit()
        return {
            "ok": True,
            "action": "rollback",
            "run_id": target.run_id,
            "status": target.status,
            "previous_active_run_id": current_active.run_id if current_active else None,
            "active_run_id": target.run_id,
            "message": "Đã rollback/kích hoạt lại phiên bản dữ liệu (không cập nhật lịch sử Shortlist/Decision).",
        }

    # ── Resolve artifact bundle ─────────────────────────────────────────────
    art_dir = Path(body.artifacts_dir).expanduser() if body.artifacts_dir else Path(settings.artifacts_path)
    if not art_dir.is_absolute():
        art_dir = (Path(settings.artifacts_path).parent / art_dir).resolve()
    data_dir = art_dir / "data"
    model_dir = art_dir / "models"
    errors: list[str] = []

    loaded_manifest: dict | None = None
    loaded_meta: dict | None = None
    try:
        if (data_dir / "manifest.json").exists():
            loaded_manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
        else:
            errors.append(f"Thiếu manifest.json tại {data_dir}")
        if (model_dir / "model_metadata.json").exists():
            loaded_meta = json.loads((model_dir / "model_metadata.json").read_text(encoding="utf-8"))
        else:
            errors.append(f"Thiếu model_metadata.json tại {model_dir}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Không đọc được manifest/metadata: {exc}")

    if not isinstance(loaded_manifest, dict) or not isinstance(loaded_meta, dict):
        _fail_import(db, admin, None, {}, errors or ["Thiếu thông tin phiên bản."])
    manifest = loaded_manifest
    meta = loaded_meta or {}
    # If caller supplies manifest, it must be consistent with the bundle manifest when present
    if body.manifest and loaded_manifest and str(body.manifest.get("Run_ID")) != str(loaded_manifest.get("Run_ID")):
        errors.append(
            f"Run_ID lệch: manifest gửi lên ({body.manifest.get('Run_ID')}) != manifest.json ({loaded_manifest.get('Run_ID')})"
        )
    manifest_run_id = str(manifest.get("Run_ID") or "").strip()
    manifest_model_version = str(meta.get("model_version") or "").strip()

    if body.run_id and manifest_run_id and body.run_id.strip() != manifest_run_id:
        errors.append(f"Run_ID lệch: yêu cầu {body.run_id} != manifest {manifest_run_id}")
    if body.model_version and manifest_model_version and body.model_version.strip() != manifest_model_version:
        errors.append(f"Model_Version lệch: yêu cầu {body.model_version} != metadata {manifest_model_version}")
    if not manifest_run_id:
        errors.append("Thiếu Run_ID trong manifest.")
    if not manifest_model_version:
        errors.append("Thiếu model_version trong model_metadata.json.")

    required_data = [
        "2_preprocessing_Hasaki_Cleaned.csv",
        "2c_model_ready_features.csv",
        "oof_predictions.csv",
        "3a_kmeans_clusters.csv",
        "3c_apriori_rules.csv",
    ]
    for fname in required_data:
        if not (data_dir / fname).exists():
            errors.append(f"Thiếu file dữ liệu {fname}")
    required_models = ["dt_model.joblib", "kmeans_t1.joblib", "kmeans_t2.joblib", "scaler_t1.joblib"]
    for fname in required_models:
        if not (model_dir / fname).exists():
            errors.append(f"Thiếu model artifact {fname}")

    # VC-01: Run_ID / Model_Version must be consistent across all loaded tables
    if not errors and manifest_run_id:
        for fname in required_data[:-1]:
            try:
                vals = _unique_csv_values(data_dir / fname, "Run_ID")
                if vals and vals != {manifest_run_id}:
                    errors.append(f"Run_ID lệch trong {fname}: {sorted(vals)[:3]} != {manifest_run_id}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Không đọc được {fname}: {exc}")
        try:
            mv_vals = _unique_csv_values(data_dir / "3c_apriori_rules.csv", "Model_Version")
            if mv_vals and mv_vals != {manifest_model_version}:
                errors.append(f"Model_Version lệch trong 3c_apriori_rules.csv: {sorted(mv_vals)[:3]} != {manifest_model_version}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Không đọc được 3c_apriori_rules.csv: {exc}")

    # Optional checksum validation (files: filename -> sha256)
    if body.files:
        for fname, expected in body.files.items():
            if Path(fname).is_absolute() or ".." in Path(fname).parts:
                errors.append("Tên tệp không hợp lệ.")
                continue
            candidates = [art_dir / fname, data_dir / fname, model_dir / fname]
            path = next((p for p in candidates if p.is_file() and p.resolve().is_relative_to(art_dir.resolve())), None)
            if path is None:
                errors.append(f"Không tìm thấy file để kiểm tra checksum: {fname}")
                continue
            actual = _sha256_file(path)
            if str(expected).strip().lower() != actual.lower():
                errors.append(f"Checksum SHA-256 lệch cho {fname}")

    candidate_run_id = manifest_run_id or (body.run_id or "").strip() or None
    if len(candidate_run_id or "") > 64:
        raise HTTPException(400, "Run_ID dài quá 64 ký tự.")
    if errors:
        _fail_import(db, admin, candidate_run_id, manifest, errors)

    # ── Validated: STAGING → VALIDATED (or reuse existing non-active run) ───
    run_id = manifest_run_id
    existing = db.get(DataRun, run_id)
    previous_active_id = current_active.run_id if current_active else None
    stage_only = action in ("stage", "validate") or not body.activate
    if existing and existing.status in ("ACTIVE","ARCHIVED"):
        raise HTTPException(409, "Đợt đã sử dụng được giữ nguyên. Dùng khôi phục hoặc nhập Run_ID mới.")
    try:
        deployed = Path(settings.artifacts_path) / "models"
        trusted = json.loads((deployed / "model_metadata.json").read_text(encoding="utf-8"))
        if _sha256_models(model_dir) != _sha256_models(deployed) or meta != trusted:
            raise ValueError("Gói mô hình khác bản đã triển khai. Không nạp mô hình lạ từ thư mục nhập.")
        signature = {name:_sha256_file(data_dir / name) for name in required_data + ["manifest.json"]}
        if existing and existing.status == "VALIDATED":
            run_obj = existing
            if (run_obj.manifest_json or {}).get("_files") != signature:
                raise ValueError("Dữ liệu đã thay đổi sau kiểm tra. Hãy dùng Run_ID mới.")
        else:
            run_obj = existing or DataRun(run_id=run_id)
            run_obj.status = "STAGING"
            run_obj.region = str(manifest.get("Region","HN_SITE_DEFAULT"))[:64]
            run_obj.schema_version = str(manifest.get("Schema_Version","3.1"))[:16]
            for key, name in (("Started_At","started_at"), ("Ended_At","ended_at")):
                if manifest.get(key):
                    setattr(run_obj, name, datetime.fromisoformat(str(manifest[key])))
            db.add(run_obj)
            db.flush()
            audit(db,admin.id,"DATA_VERSION_STAGED","DataRun",run_id,{"status":"STAGING"})
            verified = load_tables(db, data_dir, run_id, meta)
            summary = manifest.get("Status_Summary") or {}
            if all(k in summary for k in ("OK","PARTIAL")) and verified["rows"] != int(summary["OK"]) + int(summary["PARTIAL"]):
                raise ValueError("Số dòng sản phẩm khác thống kê đợt đã khai báo.")
            if any(_sha256_file(data_dir / name) != value for name,value in signature.items()):
                raise ValueError("Tệp nguồn đã thay đổi khi đang nhập.")
            run_obj.manifest_json = {**manifest, "_files":signature, "_verified":verified}
            run_obj.status = "VALIDATED"
            db.flush()
            audit(db,admin.id,"DATA_VERSION_VALIDATED","DataRun",run_id,verified)
        check_ready(db, run_obj, publish=not stage_only)
    except Exception as exc:
        reason = str(exc)[:240] if isinstance(exc,(ValueError,KeyError)) else "Không thể đối chiếu bảng dữ liệu và mô hình."
        _fail_import(db, admin, run_id, manifest, [reason])
    if stage_only:
        db.commit()
        return {"ok":True, "action":action, "run_id":run_id, "status":"VALIDATED",
                "model_version":manifest_model_version, "active_run_id":previous_active_id,
                "previous_active_run_id":previous_active_id,
                "message":"Đã kiểm tra dữ liệu và chạy thử mô hình. Đợt đang dùng được giữ nguyên."}

    # ── Atomic swap: archive old ACTIVE → activate new (single transaction) ─
    try:
        if current_active and current_active.run_id != run_id:
            current_active.status = "ARCHIVED"
            db.flush()
        run_obj.status = "ACTIVE"
        run_obj.activated_at = datetime.now().astimezone()
        audit(
            db,
            admin.id,
            "DATA_VERSION_ACTIVATED",
            "DataRun",
            run_id,
            {"previous_active_run_id": previous_active_id, "model_version": manifest_model_version},
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Kích hoạt thất bại, đã rollback: {exc}")

    return {
        "ok": True,
        "action": action,
        "run_id": run_id,
        "status": run_obj.status,
        "model_version": manifest_model_version,
        "active_run_id": run_id,
        "previous_active_run_id": previous_active_id,
        "message": "Đã staging → validate → kích hoạt ACTIVE trong một transaction; dữ liệu lịch sử giữ nguyên Run_ID/Model_Version (CP-34).",
    }


def _protect_assignments(db, user_id):
    from app.db.models import Shortlist
    row = db.scalar(select(Shortlist.id).where(
        (Shortlist.assignee_id == user_id) | (Shortlist.created_by_id == user_id),
        Shortlist.status.in_(["SHARED","IN_REVIEW","NEEDS_INFO"])).limit(1))
    if row:
        raise HTTPException(409, f"Tài khoản đang phụ trách danh sách #{row}. Hãy xử lý danh sách trước.")


def _admin_toggle(db: Session, admin: User, user_id: int) -> dict:
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    if u.id == admin.id:
        raise HTTPException(status_code=400, detail="Không thể tự khóa tài khoản đang đăng nhập.")
    if u.is_active:
        _protect_assignments(db, u.id)
    u.is_active = not u.is_active
    audit(db, admin.id, "USER_TOGGLED", "User", u.id, {"is_active": u.is_active, "username": u.username})
    db.commit()
    return {"id": u.id, "username": u.username, "is_active": u.is_active}


@router.get("/admin/users", tags=["Admin (S13)"])
def admin_list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    users = db.scalars(select(User).order_by(User.id)).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.post("/admin/users", status_code=status.HTTP_201_CREATED, tags=["Admin (S13)"])
def admin_create_user(
    body: UserCreateBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    if body.role not in ("CATEGORY_MANAGER", "MARKETING_MANAGER", "ADMINISTRATOR"):
        raise HTTPException(status_code=400, detail="Vai trò không hợp lệ.")
    uname = body.username.strip()
    if not uname:
        raise HTTPException(status_code=400, detail="Tên đăng nhập không được để trống.")
    if db.scalar(select(User).where(User.username == uname)):
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.")
    pw_hash = bcrypt.hashpw(body.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    u = User(
        username=uname,
        full_name=body.full_name.strip(),
        role=body.role,
        password_hash=pw_hash,
        is_active=True,
    )
    db.add(u)
    db.flush()
    audit(db, admin.id, "USER_CREATED", "User", u.id, {"username": u.username, "role": u.role})
    db.commit()
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role, "is_active": u.is_active}


@router.patch("/admin/users/{user_id}/toggle-active", tags=["Admin (S13)"])
def admin_toggle_user_active(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    return _admin_toggle(db, admin, user_id)


@router.patch("/admin/users/{user_id}/toggle", tags=["Admin (S13)"])
def admin_toggle_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    return _admin_toggle(db, admin, user_id)


@router.patch("/admin/users/{user_id}", tags=["Admin (S13)"])
def admin_update_user(
    user_id: int,
    body: UserUpdateBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    if (body.role and body.role != u.role) or body.is_active is False:
        _protect_assignments(db, u.id)
    if body.role is not None:
        if body.role not in ("CATEGORY_MANAGER", "MARKETING_MANAGER", "ADMINISTRATOR"):
            raise HTTPException(status_code=400, detail="Vai trò không hợp lệ.")
        if u.id == admin.id and body.role != "ADMINISTRATOR":
            raise HTTPException(status_code=400, detail="Không thể tự hạ quyền Administrator đang đăng nhập.")
        u.role = body.role
    if body.full_name is not None:
        if not body.full_name.strip():
            raise HTTPException(status_code=400, detail="Họ tên không được để trống.")
        u.full_name = body.full_name.strip()
    if body.password is not None:
        u.password_hash = bcrypt.hashpw(body.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    if body.is_active is not None:
        if u.id == admin.id and body.is_active is False:
            raise HTTPException(status_code=400, detail="Không thể tự khóa tài khoản đang đăng nhập.")
        u.is_active = body.is_active
    audit(db, admin.id, "USER_UPDATED", "User", u.id, {"role": u.role, "is_active": u.is_active})
    db.commit()
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role, "is_active": u.is_active}


@router.delete("/admin/users/{user_id}", tags=["Admin (S13)"])
def admin_delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    if u.id == admin.id:
        raise HTTPException(status_code=400, detail="Không thể xóa tài khoản đang đăng nhập.")
    _protect_assignments(db, u.id)
    from app.db.models import DecisionRecord, Shortlist, ShortlistComment

    referenced = (
        db.scalar(select(func.count()).select_from(DecisionRecord).where(DecisionRecord.decided_by_id == u.id)) or 0
    ) + (
        db.scalar(select(func.count()).select_from(Shortlist).where((Shortlist.created_by_id == u.id) | (Shortlist.assignee_id == u.id))) or 0
    ) + (
        db.scalar(
            select(func.count()).select_from(ShortlistComment).where(ShortlistComment.author_id == u.id)
        ) or 0
    )
    if referenced:
        # Never delete business history: soft-deactivate instead.
        u.is_active = False
        audit(db, admin.id, "USER_DEACTIVATED_FOR_HISTORY", "User", u.id, {"references": int(referenced)})
        db.commit()
        return {"ok": True, "id": u.id, "soft_deleted": True, "is_active": False}
    audit(db, admin.id, "USER_DELETED", "User", u.id, {"username": u.username})
    db.delete(u)
    db.commit()
    return {"ok": True, "id": user_id, "deleted": True}


@router.get("/admin/audit-logs", tags=["Admin (S13)"])
def admin_audit_logs(
    action: Optional[str] = None,
    actor: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    logs = db.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit * 3 if actor else limit)).all()
    out = []
    for l in logs:
        actor_obj = db.get(User, l.user_id) if l.user_id else None
        if actor and actor.lower() not in (
            (actor_obj.username if actor_obj else "system").lower()
            + " " + (actor_obj.full_name if actor_obj else "").lower()
        ):
            continue
        out.append(
            {
                "id": l.id,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "actor": actor_obj.username if actor_obj else "system",
                "actor_name": actor_obj.full_name if actor_obj else "System",
                "detail_json": l.detail_json,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
        )
        if len(out) >= limit:
            break
    return out
