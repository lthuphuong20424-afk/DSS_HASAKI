"""Flow B live inference using the frozen V3.1 artifacts.

Rules:
- Never refit or modify any model artifact (CP-02 / ME-02).
- Baseline & scenario go through the exact same preprocessing / model pipeline (CP-03).
- Raise ModelUnavailableError on any load/predict failure so API returns 503 while Flow A stays up.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from typing import Any, Optional

import joblib
import pandas as pd

from app.core.config import settings

ALL_CATS = ["C103", "C12", "C156", "C2049", "C23", "C4", "C96"]
REQUIRED_ARTIFACTS = (
    "model_metadata.json",
    "dt_model.joblib",
    "kmeans_t1.joblib",
    "kmeans_t2.joblib",
    "scaler_t1.joblib",
)

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}


class ModelUnavailableError(RuntimeError):
    """Raised when frozen model artifacts cannot be loaded or executed."""

    def __init__(self, message: str, version: str | None = None):
        super().__init__(message)
        self.version = version


def clear_model_cache() -> None:
    """Invalidate cache (used by tests and after admin artifact state changes)."""
    with _LOCK:
        _CACHE.clear()


def get_model_dir() -> Path:
    return settings.artifacts_path / "models"


def artifacts_available() -> tuple[bool, str | None]:
    model_dir = get_model_dir()
    missing = [f for f in REQUIRED_ARTIFACTS if not (model_dir / f).exists()]
    if missing:
        return False, f"Thiếu artifact: {', '.join(missing)}"
    return True, None


def _load_bundle(force_reload: bool = False) -> dict[str, Any]:
    cache_key = str(get_model_dir())
    with _LOCK:
        if not force_reload and _CACHE.get("_key") == cache_key and _CACHE.get("meta"):
            return _CACHE
        model_dir = get_model_dir()
        missing = [f for f in REQUIRED_ARTIFACTS if not (model_dir / f).exists()]
        if missing:
            raise ModelUnavailableError(f"Không thể nạp model artifact (thiếu {', '.join(missing)}).")
        try:
            with open(model_dir / "model_metadata.json", encoding="utf-8") as f:
                meta = json.load(f)
            bundle = {
                "_key": cache_key,
                "meta": meta,
                "scaler_t1": joblib.load(model_dir / "scaler_t1.joblib"),
                "kmeans_t1": joblib.load(model_dir / "kmeans_t1.joblib"),
                "kmeans_t2": joblib.load(model_dir / "kmeans_t2.joblib"),
                "dt_model": joblib.load(model_dir / "dt_model.joblib"),
            }
        except Exception as exc:  # noqa: BLE001 - fail-safe, never refit
            raise ModelUnavailableError(f"Không thể nạp model artifact: {exc}") from exc
        _CACHE.clear()
        _CACHE.update(bundle)
        return _CACHE


def _derive_features(attrs: dict[str, Any], meta: dict[str, Any]) -> tuple[dict[str, float], dict[str, Any]]:
    sale_price = attrs.get("sale_price_num")
    market_price = attrs.get("market_price_num")
    if sale_price is None or float(sale_price) <= 0:
        raise ValueError("Giá bán phải lớn hơn 0 (DV-01).")
    sale_price = float(sale_price)
    if market_price is not None and float(market_price) > 0 and float(market_price) < sale_price:
        raise ValueError("Giá thị trường không được thấp hơn giá bán (DV-01).")
    market_price = float(market_price) if market_price is not None and float(market_price) > 0 else None
    cat_code = str(attrs.get("category_code", "C4")).strip()
    if cat_code not in ALL_CATS:
        raise ValueError(f"Ngành hàng {cat_code} ngoài phạm vi 7 ngành (ME-01).")

    has_market_price = 1.0 if market_price is not None else 0.0
    log_sale_price = math.log1p(sale_price)

    discount_pct: Optional[float] = attrs.get("discount_percent")
    if discount_pct is None and market_price is not None and market_price > 0:
        discount_pct = ((market_price - sale_price) / market_price) * 100.0
    if discount_pct is not None:
        discount_pct = float(discount_pct)

    deep_disc_val = attrs.get("deep_discount_30pct")
    if deep_disc_val is None and discount_pct is not None:
        deep_disc_val = discount_pct >= 30.0

    discount_for_model = float(discount_pct) if discount_pct is not None else float(meta["discount_median_train"])

    combo = attrs.get("is_combo_pack")
    combo_code = 1.0 if combo is True else (0.0 if combo is False else -1.0)

    deal_raw = attrs.get("deal_progress_raw") if attrs.get("has_deal") else None
    deal_value = float(deal_raw) if deal_raw is not None else 0.0

    row: dict[str, float] = {
        "Log_Sale_Price": log_sale_price,
        "Discount_Percent": discount_for_model,
        "Deal_Progress_Raw": deal_value,
        "Is_Combo_Pack_Code": combo_code,
        "Has_Market_Price": has_market_price,
        "Is_In_Stock": 1.0 if attrs.get("is_in_stock", True) else 0.0,
        "Has_Gift": 1.0 if attrs.get("has_gift", False) else 0.0,
        "Has_Promo_Text_Clean": 1.0 if attrs.get("has_promo_text_clean", False) else 0.0,
        "Deep_Discount_30pct": 1.0 if bool(deep_disc_val) else 0.0,
        "Is_Clearance_Sale": 1.0 if attrs.get("is_clearance_sale", False) else 0.0,
        "Has_Deal": 1.0 if attrs.get("has_deal", False) else 0.0,
    }
    for c in ALL_CATS:
        row[f"Cat_{c}"] = 1.0 if cat_code == c else 0.0

    derived = {
        "category_code": cat_code,
        "sale_price_num": sale_price,
        "market_price_num": market_price,
        "has_market_price": bool(has_market_price),
        "log_sale_price": round(log_sale_price, 6),
        "discount_percent": None if discount_pct is None else round(discount_pct, 4),
        "computed_discount_percent": None if discount_pct is None else round(discount_pct, 4),
        "deep_discount_30pct": None if deep_disc_val is None else bool(deep_disc_val),
        "is_combo_pack_code": combo_code,
        "deal_progress_value": deal_value,
    }
    return row, derived


def predict_from_attrs(attrs: dict[str, Any], force_reload: bool = False) -> dict[str, Any]:
    """Run DT T1 + KMeans T1/T2 using the shared frozen pipeline."""
    try:
        bundle = _load_bundle(force_reload=force_reload)
        meta = bundle["meta"]
        row, derived = _derive_features(attrs, meta)

        X_dt = pd.DataFrame([[row[col] for col in meta["dt_feature_cols"]]], columns=meta["dt_feature_cols"])
        X_km = pd.DataFrame([[row[col] for col in meta["km_features"]]], columns=meta["km_features"])

        score = float(bundle["dt_model"].predict_proba(X_dt)[0, 1])
        x_km_scaled_t1 = bundle["scaler_t1"].transform(X_km)
        cluster_t1 = int(bundle["kmeans_t1"].predict(x_km_scaled_t1)[0])

        t2_bundle = bundle["kmeans_t2"]
        entry = t2_bundle.get(cluster_t1) or t2_bundle.get(str(cluster_t1))
        if entry is None:
            raise ModelUnavailableError(f"Thiếu bộ phân cụm T2 cho Cluster_Tier1={cluster_t1}.")
        t2_pred = int(entry["model"].predict(entry["scaler"].transform(X_km))[0])
        cluster_t2 = f"C{cluster_t1}_S{t2_pred}"
    except ModelUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail-safe
        raise ModelUnavailableError(f"Lỗi suy luận model: {exc}") from exc

    p50 = float(meta["similarity_p50_oof_train"])
    p75 = float(meta["similarity_p75_oof_train"])
    level = "HIGH" if score >= p75 else ("MEDIUM" if score >= p50 else "LOW")

    return {
        "model_version": meta["model_version"],
        "cluster_t1": cluster_t1,
        "cluster_t2": cluster_t2,
        "similarity_score": round(score, 4),
        "similarity_level": level,
        "p50": p50,
        "p75": p75,
        "computed_discount_percent": derived["computed_discount_percent"],
        "deep_discount_30pct": derived["deep_discount_30pct"],
        "derived": derived,
        "raw_row": row,
    }
