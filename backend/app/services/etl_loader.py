"""Idempotent ETL loader for canoncial V3.1 artifacts.

- Never mutates files under artifacts_v31/.
- Uses PostgreSQL upserts; does not delete snapshots, predictions, rules,
  shortlists or decisions belonging to historical runs.
- Normalizes Apriori `Scope` (`ALL_TRAIN` → category `ALL`, `CAT_C*` → `C*`)
  and stores both raw `scope` and normalized `category_code` (DEF-001).
"""
from __future__ import annotations

import hashlib
import math
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import bcrypt
import pandas as pd
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import settings
from app.db.models import (
    AprioriRule,
    CategoryRef,
    CategoryVersionThreshold,
    DataRun,
    ModelArtifactVersion,
    ProductSKU,
    ProductSnapshot,
    SKUPrediction,
    User,
)
from app.db.session import SessionLocal, engine
from app.services.constants import CATEGORY_NAMES, VALID_CATEGORIES

MODEL_FILES = ["dt_model.joblib", "kmeans_t1.joblib", "kmeans_t2.joblib", "scaler_t1.joblib"]


def norm_id(val: Any) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip()
    return re.sub(r"\.0$", "", s)


def to_bool_opt(val: Any) -> bool | None:
    if pd.isna(val):
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    s = str(val).strip().lower()
    if s in ("true", "1", "yes", "y"):
        return True
    if s in ("false", "0", "no", "n"):
        return False
    return None


def to_float_opt(val: Any) -> float | None:
    if pd.isna(val):
        return None
    try:
        return float(val)
    except Exception:  # noqa: BLE001
        return None


def to_str_opt(val: Any) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    return s or None


def hash_pw(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def pick_col(df: pd.DataFrame, candidates: list[str], required: bool = False) -> str | None:
    lower_map = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand in df.columns:
            return cand
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    if required:
        raise KeyError(f"Missing required column from {candidates}. Found: {list(df.columns)}")
    return None


def norm_scope(raw: Any) -> tuple[str, str]:
    """Return (raw_scope, normalized_category_code)."""
    scope = str(raw or "").strip().upper()
    if scope in ("ALL", "ALL_TRAIN"):
        return ("ALL_TRAIN", "ALL")
    if scope.startswith("CAT_C"):
        code = "C" + scope[len("CAT_C") :]
    elif scope.startswith("CAT_"):
        code = scope[len("CAT_") :]
    else:
        code = scope
    if code not in VALID_CATEGORIES:
        raise ValueError(f"Invalid Apriori Scope: {raw!r}")
    return scope, code


def _parse_dt(val: Any) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val))
    except ValueError:
        return None


def _sha256_models(model_dir: Path) -> str | None:
    if not all((model_dir / f).exists() for f in MODEL_FILES):
        return None
    h = hashlib.sha256()
    for f in sorted(MODEL_FILES):
        h.update(f.encode("utf-8"))
        h.update((model_dir / f).read_bytes())
    return h.hexdigest()


def _upsert(db, model, rows: list[dict[str, Any]], conflict_cols: list[str], update_cols: list[str]):
    if not rows:
        return
    # PostgreSQL protocol caps bind parameters at 65,535 → insert in safe chunks.
    chunk_size = 500
    for start in range(0, len(rows), chunk_size):
        chunk = rows[start : start + chunk_size]
        stmt = pg_insert(model).values(chunk)
        if model == ProductSKU:
            db.execute(stmt.on_conflict_do_nothing(index_elements=conflict_cols))
            continue
        stmt = stmt.on_conflict_do_update(
            index_elements=conflict_cols,
            set_={c: getattr(stmt.excluded, c) for c in update_cols},
        )
        db.execute(stmt)


def verify_kpis(db) -> dict[str, int]:
    run = db.scalar(select(DataRun).where(DataRun.status == "ACTIVE"))
    if not run:
        return {}
    run_id = run.run_id
    total = db.scalar(select(func.count()).select_from(ProductSnapshot).where(ProductSnapshot.run_id == run_id)) or 0
    in_stock = db.scalar(
        select(func.count())
        .select_from(ProductSnapshot)
        .where(ProductSnapshot.run_id == run_id, ProductSnapshot.stock_status == "IN_STOCK")
    ) or 0
    out_stock = db.scalar(
        select(func.count())
        .select_from(ProductSnapshot)
        .where(ProductSnapshot.run_id == run_id, ProductSnapshot.stock_status == "OUT_OF_STOCK")
    ) or 0
    bs_cnt = db.scalar(
        select(func.count())
        .select_from(ProductSnapshot)
        .where(ProductSnapshot.run_id == run_id, ProductSnapshot.is_best_seller_q80.is_(True))
    ) or 0
    total_high = db.scalar(
        select(func.count())
        .select_from(ProductSnapshot)
        .join(
            SKUPrediction,
            (ProductSnapshot.run_id == SKUPrediction.run_id)
            & (ProductSnapshot.product_id == SKUPrediction.product_id),
        )
        .where(ProductSnapshot.run_id == run_id, SKUPrediction.similarity_level == "HIGH")
    ) or 0
    priority_pot = db.scalar(
        select(func.count())
        .select_from(ProductSnapshot)
        .join(
            SKUPrediction,
            (ProductSnapshot.run_id == SKUPrediction.run_id)
            & (ProductSnapshot.product_id == SKUPrediction.product_id),
        )
        .where(
            ProductSnapshot.run_id == run_id,
            ProductSnapshot.stock_status == "IN_STOCK",
            ProductSnapshot.is_best_seller_q80.is_(False),
            SKUPrediction.similarity_level == "HIGH",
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
    return {
        "run_id": run_id,
        "total_skus": int(total),
        "in_stock": int(in_stock),
        "out_of_stock": int(out_stock),
        "best_sellers_q80": int(bs_cnt),
        "total_high_similarity": int(total_high),
        "priority_potential_skus": int(priority_pot),
        "apriori_rules": int(rules_cnt),
        "main_stable_rules": int(main_stable),
    }


def load_tables(db, data_dir, run_id, meta):
    model_ver = meta["model_version"]
    p50 = float(meta["similarity_p50_oof_train"])
    p75 = float(meta["similarity_p75_oof_train"])
    for code, q80 in (meta.get("q80_table") or {}).items():
        if code not in CATEGORY_NAMES:
            continue
        stmt = pg_insert(CategoryVersionThreshold).values(
            run_id=run_id,
            model_version=model_ver,
            category_code=code,
            q80_threshold=to_float_opt(q80),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["run_id", "model_version", "category_code"],
            set_={"q80_threshold": stmt.excluded.q80_threshold},
        )
        db.execute(stmt)
    db.flush()

    # 5) Load CSV artifacts
    cleaned = pd.read_csv(data_dir / "2_preprocessing_Hasaki_Cleaned.csv")
    feat = pd.read_csv(data_dir / "2c_model_ready_features.csv")
    oof = pd.read_csv(data_dir / "oof_predictions.csv")
    cl = pd.read_csv(data_dir / "3a_kmeans_clusters.csv")
    rules = pd.read_csv(data_dir / "3c_apriori_rules.csv", encoding="utf-8-sig")

    for df in (cleaned, feat, oof, cl):
        df["Product_ID"] = df["Product_ID"].apply(norm_id)

    from app.services.dss_engine import STRATEGY_FIELD_MAP, parse_antecedent_tokens
    if rules.empty or rules.Rule_ID.isna().any() or rules.Rule_ID.duplicated().any():
        raise ValueError("Thiếu hoặc trùng mã luật.")
    if cleaned.Product_Name.fillna("").str.strip().eq("").any():
        raise ValueError("Thiếu tên sản phẩm.")
    for df in (cleaned, feat, oof, cl):
        df["SKU"] = df["SKU"].map(norm_id)
        if (df.empty or df["Product_ID"].duplicated().any() or df["SKU"].duplicated().any()
                or df["Product_ID"].eq("").any() or df["SKU"].eq("").any()
                or set(df["Run_ID"]) != {run_id} or
                set(zip(df.Product_ID,df.SKU)) != set(zip(cleaned.Product_ID,cleaned.SKU))):
            raise ValueError("Các bảng sản phẩm bị trùng, thiếu hoặc lệch khóa SKU, Product_ID, Run_ID.")
    for field in ("Sale_Price_Num","Market_Price_Num","Discount_Percent"):
        original = cleaned.set_index("Product_ID")[field].sort_index()
        derived = feat.set_index("Product_ID")[field].sort_index()
        if not (original.eq(derived) | (original.isna() & derived.isna())).all():
            raise ValueError("Giá hoặc tỷ lệ giảm giữa bảng sạch và bảng đặc trưng không đồng nhất.")
    for field in ("Is_In_Stock","Is_Best_Seller_Q80","Has_Gift","Has_Promo_Text_Clean","Has_Deal",
                  "Is_Clearance_Sale","Is_Combo_Pack","Deep_Discount_30pct"):
        values = feat[field].map(to_bool_opt)
        nullable = field in ("Is_Combo_Pack","Deep_Discount_30pct")
        if (values.isna() & (feat[field].notna() if nullable else True)).any():
            raise ValueError(f"Cờ nghiệp vụ thiếu hoặc sai định dạng. Kiểm tra {field}.")
    if not (feat.Availability_Status.eq("IN_STOCK") == feat.Is_In_Stock.map(to_bool_opt)).all():
        raise ValueError("Tình trạng còn hàng mâu thuẫn.")
    market = feat.Market_Price_Num
    off = feat.Discount_Percent
    deep = feat.Deep_Discount_30pct.map(to_bool_opt)
    price_ok = (market.notna() & market.ge(feat.Sale_Price_Num) &
        market.map(math.isfinite) & (off - (1 - feat.Sale_Price_Num/market)*100).abs().le(.00501)
        & deep.eq(off.ge(30)))
    if not (price_ok | (market.isna() & off.isna() & deep.isna())).all():
        raise ValueError("Giá, phần trăm giảm và cờ giảm sâu không khớp.")
    progress = feat.Deal_Progress_Raw
    if not (progress.isna() | (progress.between(0,100) & feat.Has_Deal.map(to_bool_opt))).all():
        raise ValueError("Tiến độ ưu đãi không hợp lệ.")
    for df in (cl, oof, rules):
        if set(df["Model_Version"]) != {model_ver}:
            raise ValueError("Sai phiên bản mô hình.")
    for df in (cl, cleaned):
        if dict(zip(df.Product_ID,df.Category_L1)) != dict(zip(feat.Product_ID,feat.Category_L1)):
            raise ValueError("Ngành hàng không khớp theo Product_ID.")
    for df in (oof, cl):
        if dict(zip(df.Product_ID,df.Split_Set)) != dict(zip(feat.Product_ID,feat.Split_Set)):
            raise ValueError("Sai tập TRAIN/TEST.")
    if (not (oof.Split_Set.map({"TRAIN":"OOF_TRAIN","TEST":"TEST"}) == oof.Score_Source).all()
            or not oof.Similarity_Score_OOF.between(0,1).all()
            or cl[["Cluster_Tier1","Cluster_Tier2"]].isna().any().any()
            or not feat.Availability_Status.isin(["IN_STOCK","OUT_OF_STOCK"]).all()
            or not feat.Sale_Price_Num.map(math.isfinite).all()):
        raise ValueError("Kiểm tra nguồn điểm, giá, kho và cụm.")
    for _, rec in rules.iterrows():
        parts = [p.strip() for p in str(rec.Antecedent).split("+")]
        if (not set(parts).issubset(STRATEGY_FIELD_MAP) or len(parts) != len(parse_antecedent_tokens(str(rec.Antecedent)))
                or rec.Consequent != "Is_Best_Seller_Q80=True"):
            raise ValueError("Luật không có điều kiện hoặc kết quả hợp lệ.")
        total,n,both = [float(rec[k]) for k in ("N_Complete_Case","N_Antecedent","N_Both")]
        if (not all(x.is_integer() for x in (total,n,both)) or not 0 <= both <= n <= total or not n
                or not abs(both/n - rec.Confidence) <= .000051 or not abs(both/total - rec.Support) <= .000051
                or not all(math.isfinite(rec[k]) and rec[k]>=0 for k in ("Lift","TEST_Lift"))
                or pd.isna(rec.Antecedent) or rec.Rule_Tier not in ("MAIN_RULE","EXPLORATORY")
                or rec.TEST_Validation_Status not in ("STABLE_ON_TEST","DIRECTION_FLIP_ON_TEST")):
            raise ValueError("Luật hoặc cỡ mẫu không nhất quán.")
    # 6) ProductSKU upsert (6,953)
    sku_rows = []
    for _, r in cleaned.drop_duplicates(subset=["Product_ID"]).iterrows():
        pid = r["Product_ID"]
        if not pid:
            continue
        cat = str(r.get("Category_L1", "")).strip()
        if cat not in VALID_CATEGORIES:
            raise ValueError(f"Invalid Category_L1 {cat!r} for Product_ID={pid}")
        sku_rows.append(
            {
                "product_id": pid,
                "sku": norm_id(r.get("SKU")) or pid,
                "product_name": str(r.get("Product_Name", ""))[:512],
                "brand_name": (to_str_opt(r.get("Brand_Name")) or None) and str(to_str_opt(r.get("Brand_Name")))[:128],
                "category_code": cat,
                "product_url": to_str_opt(r.get("Product_URL")),
            }
        )
    identities = {r["product_id"]:r for r in sku_rows}
    old_skus = dict(db.execute(select(ProductSKU.product_id,ProductSKU.sku)).all())
    if any(old_skus.get(pid, product["sku"]) != product["sku"] for pid, product in identities.items()):
        raise ValueError("Không thể gán lại SKU lịch sử cho Product_ID khác.")
    _upsert(
        db,
        ProductSKU,
        sku_rows,
        ["product_id"],
        ["sku", "product_name", "brand_name", "category_code", "product_url"],
    )
    db.flush()

    # 7) ProductSnapshot upsert (merge features + clusters)
    c_t1_col = pick_col(cl, ["Cluster_Tier1", "Cluster_T1", "cluster_t1", "Cluster"])
    c_t2_col = pick_col(cl, ["Cluster_Tier2", "Cluster_T2", "cluster_t2", "Sub_Cluster"])
    cl_keep = ["Product_ID"] + [c for c in (c_t1_col, c_t2_col) if c]
    merged = feat.merge(cl[cl_keep].drop_duplicates(subset=["Product_ID"]), on="Product_ID", how="left")
    merged = merged.drop_duplicates(subset=["Product_ID"])

    snap_rows = []
    for _, r in merged.iterrows():
        avail = str(r.get("Availability_Status", "")).strip().upper()
        is_in_stock = to_bool_opt(r.get("Is_In_Stock"))
        if avail in ("IN_STOCK", "OUT_OF_STOCK"):
            stock_status = avail
        else:
            stock_status = "IN_STOCK" if is_in_stock else "OUT_OF_STOCK"
        split_val = str(r.get("Split_Set", "TRAIN")).strip().upper()
        t1_val = r.get(c_t1_col) if c_t1_col else None
        t2_val = r.get(c_t2_col) if c_t2_col else None
        cat_code = str(r.get("Category_L1", "")).strip()
        if cat_code not in VALID_CATEGORIES:
            raise ValueError(f"Invalid Category_L1 {cat_code!r} for Product_ID={r['Product_ID']}")
        sale_price = to_float_opt(r.get("Sale_Price_Num"))
        if sale_price is None or sale_price <= 0:
            raise ValueError(f"Invalid Sale_Price_Num for Product_ID={r['Product_ID']}")
        snap_rows.append(
            {
                "run_id": run_id,
                "product_id": r["Product_ID"],
                "category_code": cat_code,
                "identity_json": identities[r["Product_ID"]],
                "split_set": split_val if split_val in ("TRAIN", "TEST") else "TRAIN",
                "stock_status": stock_status,
                "sale_price_num": sale_price,
                "market_price_num": to_float_opt(r.get("Market_Price_Num")),
                "discount_percent": to_float_opt(r.get("Discount_Percent")),
                "monthly_sold_num": to_float_opt(r.get("Monthly_Sold_Num")),
                "is_best_seller_q80": bool(to_bool_opt(r.get("Is_Best_Seller_Q80")) or False),
                "has_gift": to_bool_opt(r.get("Has_Gift")),
                "has_promo_text_clean": to_bool_opt(r.get("Has_Promo_Text_Clean")),
                "deep_discount_30pct": to_bool_opt(r.get("Deep_Discount_30pct")),
                "is_combo_pack": to_bool_opt(r.get("Is_Combo_Pack")),
                "is_clearance_sale": to_bool_opt(r.get("Is_Clearance_Sale")),
                "has_deal": to_bool_opt(r.get("Has_Deal")),
                "deal_progress_raw": to_float_opt(r.get("Deal_Progress_Raw")),
                "cluster_t1": None if pd.isna(t1_val) else int(float(t1_val)),
                "cluster_t2": None if pd.isna(t2_val) else str(t2_val),
            }
        )
    _upsert(
        db,
        ProductSnapshot,
        snap_rows,
        ["run_id", "product_id"],
        [
            "identity_json", "category_code", "split_set", "stock_status", "sale_price_num", "market_price_num",
            "discount_percent", "monthly_sold_num", "is_best_seller_q80", "has_gift",
            "has_promo_text_clean", "deep_discount_30pct", "is_combo_pack", "is_clearance_sale",
            "has_deal", "deal_progress_raw", "cluster_t1", "cluster_t2",
        ],
    )
    db.flush()

    # 8) SKUPrediction upsert from oof_predictions.csv
    sim_col = pick_col(oof, ["Similarity_Score_OOF", "similarity_score_oof", "Similarity_Score"], required=True)
    src_col = pick_col(oof, ["Score_Source", "Eval_Source", "eval_source", "Split_Set"])
    pred_rows = []
    for _, r in oof.drop_duplicates(subset=["Product_ID"]).iterrows():
        score = float(r[sim_col])
        if score >= p75:
            lvl = "HIGH"
        elif score >= p50:
            lvl = "MEDIUM"
        else:
            lvl = "LOW"
        src = str(r.get(src_col, "OOF_TRAIN")).strip().upper() if src_col else "OOF_TRAIN"
        if src in ("TRAIN", "OOF"):
            src = "OOF_TRAIN"
        if src not in ("OOF_TRAIN", "TEST"):
            src = "OOF_TRAIN"
        pred_rows.append(
            {
                "run_id": run_id,
                "model_version": model_ver,
                "product_id": r["Product_ID"],
                "eval_source": src,
                "similarity_score_oof": score,
                "similarity_level": lvl,
            }
        )
    _upsert(
        db,
        SKUPrediction,
        pred_rows,
        ["run_id", "product_id"],
        ["model_version", "eval_source", "similarity_score_oof", "similarity_level"],
    )
    db.flush()

    # 9) AprioriRule upsert (55 rules, Scope normalized DEF-001)
    r_id_col = pick_col(rules, ["Rule_ID", "rule_id"])
    r_scope_col = pick_col(rules, ["Scope", "Category_L1", "category_code", "Category"], required=True)
    r_ant_col = pick_col(rules, ["Antecedent", "Antecedents"], required=True)
    r_str_col = pick_col(rules, ["Strategy", "Antecedent", "Antecedents"])
    r_con_col = pick_col(rules, ["Consequent", "Consequents"])
    r_sup_col = pick_col(rules, ["Support", "support", "Train_Support"], required=True)
    r_cnf_col = pick_col(rules, ["Confidence", "confidence", "Train_Confidence"], required=True)
    r_lft_col = pick_col(rules, ["Lift", "lift", "Train_Lift"], required=True)
    r_tlf_col = pick_col(rules, ["TEST_Lift", "Test_Lift", "test_lift"])
    r_tier_col = pick_col(rules, ["Rule_Tier", "rule_tier"])
    r_stab_col = pick_col(rules, ["TEST_Validation_Status", "Test_Validation_Status", "test_stability"])
    r_mver_col = pick_col(rules, ["Model_Version", "model_version"])

    rule_rows = []
    for idx, r in rules.iterrows():
        rid = str(r[r_id_col]).strip() if r_id_col and not pd.isna(r[r_id_col]) else f"R_{idx + 1:03d}"
        raw_scope, cat_code = norm_scope(r[r_scope_col])
        if r_mver_col and not pd.isna(r[r_mver_col]):
            csv_mv = str(r[r_mver_col]).strip()
            if csv_mv != model_ver:
                raise ValueError(f"Rule {rid} Model_Version {csv_mv} != metadata {model_ver}")
        tier = str(r[r_tier_col]).strip().upper() if r_tier_col and not pd.isna(r[r_tier_col]) else "MAIN_RULE"
        if tier not in ("MAIN_RULE", "EXPLORATORY"):
            tier = "EXPLORATORY"
        stab = str(r[r_stab_col]).strip().upper() if r_stab_col and not pd.isna(r[r_stab_col]) else "STABLE_ON_TEST"
        if stab not in ("STABLE_ON_TEST", "DIRECTION_FLIP_ON_TEST"):
            stab = "STABLE_ON_TEST"
        rule_rows.append(
            {
                "run_id": run_id,
                "model_version": model_ver,
                "rule_id": rid, "sample_count": int(r.N_Antecedent), "seller_count": int(r.N_Both),
                "scope": raw_scope,
                "category_code": cat_code,
                "strategy": str(r[r_str_col]).strip()[:64] if r_str_col else str(r[r_ant_col]).strip()[:64],
                "antecedents": str(r[r_ant_col]).strip(),
                "consequents": "Is_Best_Seller_Q80=True" if not r_con_col else str(r[r_con_col]).strip(),
                "support": float(r[r_sup_col]),
                "confidence": float(r[r_cnf_col]),
                "lift": float(r[r_lft_col]),
                "test_lift": to_float_opt(r[r_tlf_col]) if r_tlf_col else None,
                "rule_tier": tier,
                "test_stability": stab,
            }
        )
    _upsert(
        db,
        AprioriRule,
        rule_rows,
        ["run_id", "rule_id"],
        [
            "sample_count", "seller_count", "model_version", "scope", "category_code", "strategy", "antecedents", "consequents",
            "support", "confidence", "lift", "test_lift", "rule_tier", "test_stability",
        ],
    )
    db.flush()
    return {"rows":len(snap_rows), "rules":len(rule_rows), "model":model_ver}


def check_ready(db, run, publish=False):
    """Verify persisted rows and deployed model before switching a single pointer."""
    from app.services.ml_inference import predict_from_attrs
    rid = run.run_id
    info = (run.manifest_json or {}).get("_verified") or {}
    model_dir = Path(settings.artifacts_path) / "models"
    meta = json.loads((model_dir / "model_metadata.json").read_text(encoding="utf-8"))
    version = meta["model_version"]
    mv = db.get(ModelArtifactVersion, version)
    if (not mv or mv.status != "READY" or not mv.checksum_sha256 or
            mv.checksum_sha256 != _sha256_models(model_dir) or mv.metadata_json != meta):
        raise ValueError("Mô hình triển khai chưa khớp phiên bản đã xác thực.")
    def count(model, *extra):
        return db.scalar(select(func.count()).select_from(model).where(model.run_id == rid, *extra))
    n = count(ProductSnapshot)
    nr = count(AprioriRule)
    valid = db.scalar(select(func.count()).select_from(ProductSnapshot).join(SKUPrediction,
        (SKUPrediction.run_id == ProductSnapshot.run_id) & (SKUPrediction.product_id == ProductSnapshot.product_id))
        .where(ProductSnapshot.run_id == rid, SKUPrediction.model_version == version,
            SKUPrediction.similarity_score_oof.between(0,1),
            ProductSnapshot.identity_json["sku"].as_string().is_not(None),
            ProductSnapshot.cluster_t1.is_not(None), ProductSnapshot.cluster_t2.is_not(None)))
    thresholds = {r.category_code:r.q80_threshold for r in db.scalars(select(CategoryVersionThreshold).where(
        CategoryVersionThreshold.run_id==rid, CategoryVersionThreshold.model_version==version))}
    if (not n or not nr or valid != n or count(SKUPrediction) != n or
            nr != count(AprioriRule, AprioriRule.model_version == version) or thresholds != meta["q80_table"] or
            (info and (n != info["rows"] or nr != info["rules"] or info["model"] != version))):
        raise ValueError("Thiếu hoặc lệch SKU, điểm, mô hình, cụm, ngưỡng hoặc luật của đợt.")
    row = db.scalar(select(ProductSnapshot).where(ProductSnapshot.run_id == rid).limit(1))
    sample = {key:getattr(row,key) for key in ("sale_price_num","market_price_num","category_code",
        "has_gift","has_promo_text_clean","is_combo_pack","is_clearance_sale","has_deal","deal_progress_raw")}
    sample["is_in_stock"] = row.stock_status == "IN_STOCK"
    out = predict_from_attrs(sample, force_reload=True)
    if out["model_version"] != version or not 0 <= out["similarity_score"] <= 1:
        raise ValueError("Không chạy được suy luận kiểm tra.")
    if publish:
        db.execute(text("""UPDATE product_skus p SET product_name=s.identity_json->>'product_name',
            category_code=s.category_code, brand_name=s.identity_json->>'brand_name',
            product_url=s.identity_json->>'product_url' FROM product_snapshots s
            WHERE p.product_id=s.product_id AND s.run_id=:rid"""), {"rid":rid})


def run_etl() -> dict[str, int]:
    art = Path(settings.artifacts_path)
    data_dir = art / "data"
    model_dir = art / "models"
    if not data_dir.exists() or not model_dir.exists():
        raise RuntimeError(f"Không tìm thấy artifacts tại {art}")

    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    meta = json.loads((model_dir / "model_metadata.json").read_text(encoding="utf-8"))

    run_id = str(manifest.get("Run_ID") or settings.active_run_id)
    model_ver = str(meta["model_version"])
    p50 = float(meta["similarity_p50_oof_train"])
    p75 = float(meta["similarity_p75_oof_train"])

    with SessionLocal() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(1216953)"))
        # 1) Seed 3 RBAC accounts (idempotent; never resets existing password/active flag).
        # Passwords come from Settings (env SEED_*_PASSWORD); production validation rejects defaults.
        seed_users = [
            ("cat_manager", "Category Manager (Demo)", "CATEGORY_MANAGER", settings.seed_cat_password),
            ("mkt_manager", "Marketing Manager (Demo)", "MARKETING_MANAGER", settings.seed_mkt_password),
            ("admin", "System Administrator", "ADMINISTRATOR", settings.seed_admin_password),
        ]
        for uname, fname, role, pw in seed_users:
            if not db.scalar(select(User).where(User.username == uname)):
                db.add(User(username=uname, full_name=fname, role=role, password_hash=hash_pw(pw)))
        db.flush()

        # 2) Categories + versioned Q80 thresholds (CP-30)
        for code, cname in CATEGORY_NAMES.items():
            existing = db.get(CategoryRef, code)
            if not existing:
                db.add(CategoryRef(category_code=code, category_name=cname))
            elif existing.category_name != cname:
                existing.category_name = cname
        db.flush()

        # 3) DataRun (single ACTIVE invariant CP-31)
        other_active = db.scalar(select(DataRun).where(DataRun.status == "ACTIVE", DataRun.run_id != run_id))
        if other_active:
            check_ready(db, other_active)
            db.commit()
            return verify_kpis(db)
        run_obj = db.get(DataRun, run_id)
        if run_obj and run_obj.status == "ACTIVE":
            check_ready(db, run_obj)
            db.commit()
            return verify_kpis(db)
        if not run_obj:
            run_obj = DataRun(
                run_id=run_id,
                schema_version=str(manifest.get("Schema_Version", "3.1")),
                region=str(manifest.get("Region", "HN_SITE_DEFAULT")),
                status="ACTIVE",
                manifest_json=manifest,
                started_at=_parse_dt(manifest.get("Started_At")),
                ended_at=_parse_dt(manifest.get("Ended_At")),
                activated_at=datetime.now().astimezone(),
            )
            db.add(run_obj)
        else:
            run_obj.status = "ACTIVE"
            run_obj.schema_version = str(manifest.get("Schema_Version", run_obj.schema_version))
            run_obj.region = str(manifest.get("Region", run_obj.region))
            run_obj.manifest_json = manifest
            run_obj.started_at = _parse_dt(manifest.get("Started_At")) or run_obj.started_at
            run_obj.ended_at = _parse_dt(manifest.get("Ended_At")) or run_obj.ended_at
            if run_obj.activated_at is None:
                run_obj.activated_at = datetime.now().astimezone()
        db.flush()

        # 4) ModelArtifactVersion READY + checksum
        checksum = _sha256_models(model_dir)
        mv = db.get(ModelArtifactVersion, model_ver)
        if not mv:
            mv = ModelArtifactVersion(
                model_version=model_ver,
                sklearn_version="1.6.1",
                best_threshold_f1=float(meta["best_threshold_f1_oof_train"]),
                similarity_p50=p50,
                similarity_p75=p75,
                metadata_json=meta,
                status="READY",
                checksum_sha256=checksum,
            )
            db.add(mv)
        else:
            mv.sklearn_version = "1.6.1"
            mv.best_threshold_f1 = float(meta["best_threshold_f1_oof_train"])
            mv.similarity_p50 = p50
            mv.similarity_p75 = p75
            mv.metadata_json = meta
            mv.status = "READY"
            mv.checksum_sha256 = checksum
        db.flush()

        run_obj.manifest_json = {**manifest, "_verified": load_tables(db, data_dir, run_id, meta)}
        db.flush()
        check_ready(db, run_obj, publish=True)
        db.commit()

        kpis = verify_kpis(db)
        print("=== ETL LOAD & CP-21 VERIFICATION COMPLETE ===")
        for key, value in kpis.items():
            print(f"  {key:24s}: {value}")
        scope_counts = db.execute(
            select(AprioriRule.scope, AprioriRule.category_code, func.count())
            .where(AprioriRule.run_id == run_id)
            .group_by(AprioriRule.scope, AprioriRule.category_code)
            .order_by(AprioriRule.scope)
        ).all()
        print("  rules_by_scope         :", [(s, c, int(n)) for s, c, n in scope_counts])
        return kpis


if __name__ == "__main__":
    run_etl()
