"""DSS Engine V1.0 — 11 components shared by Flow A (precomputed) and Flow B (live).

Components (docs/02 §5 & docs/04):
1. Input context (handled by API layer)
2. Data validation / derived features (API + ml_inference)
3. Model availability & scope guard (API + ml_inference)
4. Product eligibility checker (PE-01)
5. Segmentation annotator (SG-01, never hard-block C3)
6. Similarity tier classifier (SS-01)
7. Apriori rule matcher with 3 independent dimensions (PM-01 / CP-01)
8. Business constraint checker PC-01 (missing market price for Deep_Discount_30pct)
9. COLLECT aggregator & CP-20 conflict resolver
10. Non-weighted tie-breaker ranker RK-01
11. Explanation & evidence packager (EX-01 / DM-01)
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from app.services.constants import (
    ALTERNATIVE_GROUP_BY_OPTION,
    EX_01_DISCLAIMER,
    OPTION_GROUP_LABELS_VI,
    OPTION_GROUP_ORDER,
    SMALL_SAMPLE_CATEGORIES,
)

# Antecedent token -> (snapshot attribute, required data label)
STRATEGY_FIELD_MAP: dict[str, tuple[str, str]] = {
    "Has_Gift": ("has_gift", "Has_Gift"),
    "Has_Promo_Text_Clean": ("has_promo_text_clean", "Has_Promo_Text_Clean"),
    "Deep_Discount_30pct": ("deep_discount_30pct", "Market_Price_Num (Deep_Discount_30pct)"),
    "Is_Combo_Pack": ("is_combo_pack", "Is_Combo_Pack"),
    "Is_Clearance_Sale": ("is_clearance_sale", "Is_Clearance_Sale"),
}

STRATEGY_ACTION_VI = {
    "Has_Gift": "Bật quà tặng (Has_Gift)",
    "Has_Promo_Text_Clean": "Bật nhãn khuyến mãi (Has_Promo_Text_Clean)",
    "Deep_Discount_30pct": "Áp dụng giảm sâu >= 30% (Deep_Discount_30pct)",
    "Is_Combo_Pack": "Đóng gói combo (Is_Combo_Pack)",
    "Is_Clearance_Sale": "Bật xả hàng (Is_Clearance_Sale)",
}

# Backwards compatible aliases
GROUP_ORDER = OPTION_GROUP_ORDER
GROUP_LABELS_VI = OPTION_GROUP_LABELS_VI

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def parse_antecedent_tokens(antecedents: str) -> list[str]:
    """Extract known strategy tokens in the order they appear in Antecedent."""
    seen: list[str] = []
    for tok in _TOKEN_RE.findall(antecedents or ""):
        if tok in STRATEGY_FIELD_MAP and tok not in seen:
            seen.append(tok)
    return seen


def _norm_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value != value:  # NaN
        return None
    return bool(value)


def _scope_is_applicable(rule: Any, category_code: str | None) -> bool:
    if not category_code:
        return True
    rule_cat = getattr(rule, "category_code", "ALL") or "ALL"
    scope = getattr(rule, "scope", None) or ("ALL_TRAIN" if rule_cat == "ALL" else f"CAT_{rule_cat}")
    if scope == "ALL_TRAIN" or rule_cat == "ALL":
        return True
    return rule_cat == category_code


def _rank_key(option: dict[str, Any], rule: Any) -> tuple:
    """RK-01 non-weighted tie-breaker: Category before ALL_TRAIN → STABLE before
    flip → fewest conditions to change → higher Lift → higher Confidence → rule_id."""
    rule_cat = getattr(rule, "category_code", "ALL") or "ALL"
    is_category_rule = 0 if rule_cat != "ALL" else 1
    is_stable = 0 if getattr(rule, "test_stability", "STABLE_ON_TEST") == "STABLE_ON_TEST" else 1
    changes = len(option.get("unmet_fields", [])) + len(option.get("missing_fields", []))
    return (
        OPTION_GROUP_ORDER.get(option["option_group"], 99),
        0 if option["above_baseline"] else 1,
        is_category_rule,
        is_stable,
        changes,
        -(float(getattr(rule, "lift", 0.0) or 0.0)),
        -(float(getattr(rule, "confidence", 0.0) or 0.0)),
        str(getattr(rule, "rule_id", "")),
    )


def evaluate_sku_rules(
    snap: Any,
    pred: Any | None,
    rules: Iterable[Any],
    category_code: str | None = None,
    *, eligibility_only: bool = False,
) -> list[dict[str, Any]]:
    """Evaluate every rule via COLLECT and return options sorted by CP-20 + RK-01."""
    cat = category_code or getattr(snap, "category_code", None) or getattr(snap, "category_code", None)
    stock_status = str(getattr(snap, "stock_status", "UNKNOWN") or "UNKNOWN").upper()
    market_price = getattr(snap, "market_price_num", None)

    similarity_score = None
    similarity_level = "UNSCORED"
    if pred is not None:
        sim_val = getattr(pred, "similarity_score_oof", None)
        if sim_val is None:
            sim_val = getattr(pred, "similarity_score", None)
        if sim_val is not None:
            similarity_score = round(float(sim_val), 4)
        similarity_level = getattr(pred, "similarity_level", None) or "UNSCORED"

    collected: list[tuple[tuple, dict[str, Any]]] = []
    for r in rules:
        in_scope = _scope_is_applicable(r, cat)
        # PM-01: only rules in the SKU's category scope (+ ALL_TRAIN) enter COLLECT.
        if not in_scope:
            continue
        tokens = parse_antecedent_tokens(r.antecedents)

        matched_fields: list[str] = []
        unmet_fields: list[str] = []
        missing_fields: list[str] = []
        required_actions: list[str] = []

        if in_scope:
            for token in tokens:
                attr, label = STRATEGY_FIELD_MAP[token]
                val = _norm_bool(getattr(snap, attr, None))
                if token == "Deep_Discount_30pct" and (market_price is None or val is None):
                    # PC-01: missing market price prevents verifying deep discount.
                    missing_fields.append(label)
                    required_actions.append("Cần bổ sung Market_Price_Num để xác minh Deep_Discount_30pct")
                    continue
                if val is None:
                    missing_fields.append(label)
                    required_actions.append(f"Cần bổ sung dữ liệu {label}")
                elif val is True:
                    matched_fields.append(token)
                else:
                    unmet_fields.append(token)
                    required_actions.append(STRATEGY_ACTION_VI.get(token, f"Bật {token}"))

        # ── Dimension 1: Rule_Match_Status (independent) ─────────────────────
        if not in_scope:
            match_status = "NOT_APPLICABLE"
        elif missing_fields:
            match_status = "CONDITIONAL"
        elif tokens and not unmet_fields:
            match_status = "MATCHED"
        else:
            match_status = "CANDIDATE"

        # ── Dimension 2 & 3: Rule_Tier / TEST_Validation_Status ─────────────
        rule_tier = getattr(r, "rule_tier", "MAIN_RULE")
        test_status = getattr(r, "test_stability", "STABLE_ON_TEST")
        is_exploratory = rule_tier == "EXPLORATORY"
        is_flip = test_status == "DIRECTION_FLIP_ON_TEST"

        # Stability is not a positive association. Keep the original CP-20
        # eligibility view available to older API consumers.
        positive = bool(r.lift is not None and float(r.lift) > 1 and
                        getattr(r, "test_lift", None) is not None and float(r.test_lift) > 1 and
                        float(r.confidence or 0) > 0)
        # ── CP-20 strict precedence: BLOCKED → REFERENCE_ONLY → NEEDS_DATA → PRIORITY
        if not in_scope:
            option_group = "BLOCKED"
            feasibility = "BLOCKED"
            reason = (
                f"Luật {r.rule_id} thuộc phạm vi {getattr(r, 'scope', r.category_code)} — "
                f"không áp dụng cho ngành {cat}."
            )
            warnings: list[str] = []
        elif stock_status == "OUT_OF_STOCK":
            option_group = "BLOCKED"
            feasibility = "BLOCKED"
            reason = "Sản phẩm đang hết hàng (OUT_OF_STOCK) — chặn đẩy bán hiện tại; vẫn hiển thị luật để tham khảo."
            warnings = []
        elif stock_status != "IN_STOCK":
            option_group, feasibility = "NEEDS_DATA", "NEEDS_DATA"
            reason = "Cần xác minh tình trạng kho trước khi đề xuất."
            warnings = ["DATA_MISSING"]
        elif is_exploratory or is_flip:
            option_group = "REFERENCE_ONLY"
            feasibility = "FEASIBLE"
            reason = "Luật thăm dò (EXPLORATORY) hoặc đảo chiều trên tập TEST — chỉ dùng để tham khảo."
            warnings = ["LOW_SAMPLE"] if is_exploratory else []
        elif missing_fields:
            option_group = "NEEDS_DATA"
            feasibility = "NEEDS_DATA"
            reason = f"Thiếu dữ liệu kiểm tra điều kiện: {', '.join(missing_fields)}."
            warnings = ["DATA_MISSING"]
        else:
            option_group = "PRIORITY"
            feasibility = "FEASIBLE"
            reason = "Còn hàng, luật chính ổn định trên tập TEST, đủ dữ liệu — cần Manager xác nhận ngân sách trước khi triển khai."
            warnings = ["NEEDS_MANAGER_CONFIRMATION"]

        eligibility = option_group
        if eligibility == "PRIORITY" and not positive:
            warnings = ["BELOW_BASELINE"]
            reason = "Chưa có bằng chứng tỷ lệ bán chạy vượt mức nền trên cả hai tập. Chỉ tham khảo."
            if not eligibility_only:
                option_group = "REFERENCE_ONLY"
        if cat in SMALL_SAMPLE_CATEGORIES and "LOW_SAMPLE" not in warnings:
            warnings.append("LOW_SAMPLE")

        required_change = None
        if option_group == "PRIORITY" and positive:
            if match_status == "MATCHED":
                required_change = "Duy trì cấu hình khuyến mãi hiện tại"
            elif required_actions:
                required_change = "; ".join(required_actions)
        elif option_group == "NEEDS_DATA" or match_status == "CONDITIONAL":
            required_change = "; ".join(required_actions) if required_actions else "Bổ sung dữ liệu còn thiếu"

        alt_group = ALTERNATIVE_GROUP_BY_OPTION[option_group]
        option: dict[str, Any] = {
            "above_baseline": positive,
            "eligible_group": eligibility,
            "promotion_group": "REFERENCE_ONLY" if eligibility == "PRIORITY" and not positive else eligibility,
            "rule_id": r.rule_id,
            "scope": getattr(r, "scope", None) or ("ALL_TRAIN" if getattr(r, "category_code", "ALL") == "ALL" else f"CAT_{r.category_code}"),
            "category_code": r.category_code,
            "strategy": getattr(r, "strategy", None) or r.antecedents,
            "antecedents": r.antecedents,
            "consequents": getattr(r, "consequents", "Is_Best_Seller_Q80=True"),
            "support": round(float(r.support), 4),
            "confidence": round(float(r.confidence), 4),
            "lift": round(float(r.lift), 4),
            "test_lift": None if getattr(r, "test_lift", None) is None else round(float(r.test_lift), 4),
            "rule_tier": rule_tier,
            "test_stability": test_status,
            "test_validation_status": test_status,
            "statistical_quality": f"{rule_tier} | {test_status}",
            # 3 independent dimensions (CP-01)
            "match_status": match_status,
            "rule_quality": rule_tier,
            "test_validation": test_status,
            "feasibility": feasibility,
            "business_feasibility": feasibility,
            "option_group": option_group,
            "alternative_group": alt_group,
            "option_group_label": OPTION_GROUP_LABELS_VI[option_group],
            "warnings": warnings,
            "flags": {
                "needs_manager_confirmation": option_group == "PRIORITY" and positive,
                "data_missing": bool(missing_fields),
                "low_sample": "LOW_SAMPLE" in warnings,
            },
            "missing_fields": missing_fields,
            "matched_fields": matched_fields,
            "unmet_fields": unmet_fields,
            "required_change": required_change,
            "reason": reason,
            "similarity_score_oof": similarity_score,
            "similarity_level": similarity_level,
            "disclaimer": EX_01_DISCLAIMER,
        }
        collected.append((_rank_key(option, r), option))

    collected.sort(key=lambda pair: pair[0])
    options = [opt for _, opt in collected]

    # Rank inside each group (1-based), preserving CP-20 group order.
    counters: dict[str, int] = {}
    for opt in options:
        grp = opt["option_group"]
        counters[grp] = counters.get(grp, 0) + 1
        opt["rank_in_group"] = counters[grp]
    return options


def group_options(options: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped = {g: [] for g in OPTION_GROUP_ORDER}
    for opt in options:
        grouped.setdefault(opt["option_group"], []).append(opt)
    return grouped


def build_options_payload(options: list[dict[str, Any]], objective: str = "PROMOTION_SELECTION") -> dict[str, Any]:
    grouped = group_options(options)
    counts = {g: len(grouped.get(g, [])) for g in OPTION_GROUP_ORDER}
    labels = {g: OPTION_GROUP_LABELS_VI[g] for g in OPTION_GROUP_ORDER}
    return {
        "objective": objective,
        "mechanism": "COLLECT",
        "group_order": list(OPTION_GROUP_ORDER),
        "group_labels": labels,
        "counts": counts,
        "groups": grouped,
        "option_groups": grouped,
        "options": options,
        "empty_message": None
        if options
        else "Chưa tìm được luật phù hợp cho SKU này — không ép đề xuất khuyến mãi.",
        "disclaimer": EX_01_DISCLAIMER,
    }
