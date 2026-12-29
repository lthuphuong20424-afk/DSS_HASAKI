"""TG-03: DSS Engine golden SKUs, CP-01/CP-20/RK-01/PC-01, AC-01..04/07/12."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.constants import (
    ALTERNATIVE_GROUP_BY_OPTION,
    EX_01_DISCLAIMER,
    OPTION_GROUP_LABELS_VI,
    OPTION_GROUPS,
)
from app.services.dss_engine import (
    _scope_is_applicable,
    build_options_payload,
    evaluate_sku_rules,
    parse_antecedent_tokens,
)

GROUP_ORDER = ["BLOCKED", "REFERENCE_ONLY", "NEEDS_DATA", "PRIORITY"]


def _options_by_id(payload: dict) -> dict[str, dict]:
    return {o["rule_id"]: o for o in payload["options"]}


# ── AC-01 / UAT-03 ───────────────────────────────────────────────────────────
def test_golden_senka_223600010_r044_group1(test_client, cat_headers):
    r = test_client.get("/api/v1/engine/evaluate/223600010", headers=cat_headers)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d["product_id"] == "11472"
    assert d["sku"] == "223600010"
    assert d["category_code"] == "C4"
    assert d["stock_status"] == "IN_STOCK"
    assert d["similarity_score_oof"] == 0.6111
    assert d["similarity_score_100"] == 61.1
    assert d["similarity_level"] == "HIGH"
    assert d["cluster_t1"] == 1
    assert d["cluster_t2"] == "C1_S1"
    assert d["disclaimer"] == EX_01_DISCLAIMER

    # CP-20 group order & CP-23 Vietnamese label for Group 1
    assert d["group_order"] == GROUP_ORDER
    assert d["group_labels"]["PRIORITY"] == "Ưu tiên xem xét"
    assert OPTION_GROUP_LABELS_VI["PRIORITY"] == "Ưu tiên xem xét"

    opts = _options_by_id(d)
    r044 = opts["R_044"]
    assert r044["option_group"] == "PRIORITY"
    assert r044["option_group_label"] == "Ưu tiên xem xét"
    assert r044["alternative_group"] == ALTERNATIVE_GROUP_BY_OPTION["PRIORITY"] == "PRIORITY"
    assert r044["match_status"] == "CANDIDATE"
    assert r044["feasibility"] == "FEASIBLE"
    assert r044["rule_quality"] == "MAIN_RULE"
    assert r044["test_validation"] == "STABLE_ON_TEST"
    assert r044["scope"] == "CAT_C4"
    assert r044["antecedents"] == "Has_Gift + Deep_Discount_30pct"
    assert r044["unmet_fields"] == ["Has_Gift"]
    assert r044["matched_fields"] == ["Deep_Discount_30pct"]
    assert "NEEDS_MANAGER_CONFIRMATION" in r044["warnings"]
    assert r044["flags"]["needs_manager_confirmation"] is True
    assert "Has_Gift" in r044["required_change"]

    # PM-01 scope filter: only rules of the SKU category and ALL_TRAIN enter COLLECT
    assert {o["scope"] for o in d["options"]} <= {"CAT_C4", "ALL_TRAIN"}
    assert "R_021" not in opts  # CAT_C12 rule must not appear for C4 SKU
    assert "R_001" in opts and opts["R_001"]["scope"] == "ALL_TRAIN"

    # Every option carries the 3 independent CP-01 dimensions
    for o in d["options"]:
        assert o["match_status"] in ("MATCHED", "CANDIDATE", "CONDITIONAL")
        assert o["rule_quality"] in ("MAIN_RULE", "EXPLORATORY")
        assert o["test_validation"] in ("STABLE_ON_TEST", "DIRECTION_FLIP_ON_TEST")
        assert o["option_group"] in OPTION_GROUPS
        assert o["disclaimer"] == EX_01_DISCLAIMER

    # counts are consistent with options and ordered groups
    for g in GROUP_ORDER:
        assert d["counts"][g] == len(d["option_groups"][g])
        assert all(o["option_group"] == g for o in d["option_groups"][g])
    assert d["counts"]["BLOCKED"] == 0
    assert d["counts"]["PRIORITY"] >= 1


# ── AC-02 / UAT-02 / CP-09 ───────────────────────────────────────────────────
def test_golden_torriden_422217969_collect_r043_and_r044(test_client, cat_headers):
    r = test_client.get("/api/v1/engine/evaluate/422217969", headers=cat_headers)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d["product_id"] == "116985"
    assert d["sku"] == "422217969"
    assert d["category_code"] == "C4"
    assert d["stock_status"] == "IN_STOCK"
    assert d["similarity_score_oof"] == 0.6111
    assert d["similarity_level"] == "HIGH"
    assert d["cluster_t1"] == 0
    assert d["cluster_t2"] == "C0_S0"

    opts = _options_by_id(d)

    # R_043 → Nhóm 1 "Ưu tiên xem xét" (không phụ thuộc Market_Price_Num)
    r043 = opts["R_043"]
    assert r043["option_group"] == "PRIORITY"
    assert r043["option_group_label"] == "Ưu tiên xem xét"
    assert r043["match_status"] == "CANDIDATE"
    assert r043["feasibility"] == "FEASIBLE"
    assert r043["missing_fields"] == []
    assert r043["unmet_fields"] == ["Has_Gift", "Has_Promo_Text_Clean"]
    assert "NEEDS_MANAGER_CONFIRMATION" in r043["warnings"]

    # R_044 → Nhóm 2 NEEDS_DATA / CONDITIONAL do thiếu Market_Price_Num (PC-01)
    r044 = opts["R_044"]
    assert r044["option_group"] == "NEEDS_DATA"
    assert r044["option_group_label"] == "Có điều kiện / Thiếu dữ liệu"
    assert r044["alternative_group"] == "CONDITIONAL"
    assert r044["match_status"] == "CONDITIONAL"
    assert r044["feasibility"] == "NEEDS_DATA"
    assert r044["missing_fields"] == ["Market_Price_Num (Deep_Discount_30pct)"]
    assert r044["unmet_fields"] == ["Has_Gift"]
    assert "DATA_MISSING" in r044["warnings"]
    assert r044["flags"]["data_missing"] is True
    assert "Has_Gift" in r044["required_change"]
    assert "Market_Price_Num" in r044["required_change"]

    # COLLECT: cả hai luật xuất hiện đồng thời, ở 2 nhóm khác nhau, đúng thứ tự CP-20
    assert r043["option_group"] != r044["option_group"]
    priority_ids = {o["rule_id"] for o in d["option_groups"]["PRIORITY"]}
    needs_ids = {o["rule_id"] for o in d["option_groups"]["NEEDS_DATA"]}
    assert "R_043" in priority_ids
    assert "R_044" in needs_ids
    assert d["counts"]["PRIORITY"] >= 1
    assert d["counts"]["NEEDS_DATA"] >= 1
    assert d["counts"]["BLOCKED"] == 0
    group_positions = [GROUP_ORDER.index(o["option_group"]) for o in d["options"]]
    assert group_positions == sorted(group_positions)


# ── UAT-04 / PE-01 / CP-04 ──────────────────────────────────────────────────
def test_golden_oos_422447916_blocked_but_cluster_and_score_visible(test_client, cat_headers):
    r = test_client.get("/api/v1/engine/evaluate/422447916", headers=cat_headers)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d["product_id"] == "260116"
    assert d["sku"] == "422447916"
    assert d["stock_status"] == "OUT_OF_STOCK"
    assert d["cluster_t1"] == 3
    assert d["cluster_t2"] == "C3_S0"
    assert d["similarity_score_oof"] == 0.0
    assert d["similarity_level"] == "LOW"

    assert all(o["option_group"] == "BLOCKED" for o in d["options"])
    assert all(o["feasibility"] == "BLOCKED" for o in d["options"])
    assert d["counts"] == {
        "BLOCKED": len(d["options"]),
        "REFERENCE_ONLY": 0,
        "NEEDS_DATA": 0,
        "PRIORITY": 0,
    }
    opts = _options_by_id(d)
    # Even when the antecedent matches, OUT_OF_STOCK overrides to BLOCKED (CP-20 precedence)
    assert opts["R_042"]["match_status"] == "MATCHED"
    assert opts["R_042"]["option_group"] == "BLOCKED"
    assert opts["R_044"]["option_group"] == "BLOCKED"

    # S03 still exposes cluster & similarity for the out-of-stock SKU
    p = test_client.get("/api/v1/products/422447916", headers=cat_headers)
    assert p.status_code == 200
    pd = p.json()
    assert pd["product_id"] == "260116"
    assert pd["snapshot"]["stock_status"] == "OUT_OF_STOCK"
    assert pd["snapshot"]["market_price_num"] is None  # missing data stays NULL, never filled with 0
    assert pd["prediction"]["similarity_score_oof"] == 0.0
    assert pd["prediction"]["similarity_level"] == "LOW"
    assert pd["counts"]["PRIORITY"] == 0
    assert pd["counts"]["BLOCKED"] == len(pd["options"])


# ── AC-03 / AC-04 ────────────────────────────────────────────────────────────
def test_ac03_matched_and_ac04_reference_only(test_client, cat_headers):
    d = test_client.get("/api/v1/engine/evaluate/223600010", headers=cat_headers).json()
    opts = _options_by_id(d)

    # AC-03: SKU with 100% antecedents present → MATCHED
    r041 = opts["R_041"]
    assert r041["match_status"] == "MATCHED"
    assert r041["option_group"] == "PRIORITY"
    assert r041["matched_fields"] == ["Deep_Discount_30pct"]
    assert r041["unmet_fields"] == []
    assert r041["missing_fields"] == []
    assert r041["required_change"] == "Duy trì cấu hình khuyến mãi hiện tại"
    assert "NEEDS_MANAGER_CONFIRMATION" in r041["warnings"]

    rules = test_client.get("/api/v1/rules", headers=cat_headers).json()
    in_scope = [r for r in rules if r["scope"] in ("ALL_TRAIN", "CAT_C4")]
    reference_rules = [
        r
        for r in in_scope
        if r["rule_tier"] == "EXPLORATORY" or r["test_stability"] == "DIRECTION_FLIP_ON_TEST"
    ]
    assert len(reference_rules) >= 6
    for r in reference_rules:
        o = opts[r["rule_id"]]
        assert o["option_group"] == "REFERENCE_ONLY", r["rule_id"]
        assert o["option_group_label"] == "Tham khảo (mẫu nhỏ / đảo chiều TEST)"
        assert o["feasibility"] == "FEASIBLE"
        assert o["rule_quality"] == r["rule_tier"]
        assert o["test_validation"] == r["test_stability"]
        if r["rule_tier"] == "EXPLORATORY":
            assert "LOW_SAMPLE" in o["warnings"]

    # Independent dimensions: MAIN_RULE + DIRECTION_FLIP_ON_TEST still REFERENCE_ONLY
    assert opts["R_002"]["rule_quality"] == "MAIN_RULE"
    assert opts["R_002"]["test_validation"] == "DIRECTION_FLIP_ON_TEST"
    assert opts["R_002"]["option_group"] == "REFERENCE_ONLY"
    # EXPLORATORY + STABLE_ON_TEST → REFERENCE_ONLY with LOW_SAMPLE
    assert opts["R_040"]["rule_quality"] == "EXPLORATORY"
    assert opts["R_040"]["test_validation"] == "STABLE_ON_TEST"
    assert opts["R_040"]["option_group"] == "REFERENCE_ONLY"
    assert "LOW_SAMPLE" in opts["R_040"]["warnings"]


# ── RK-01 non-weighted ranking ──────────────────────────────────────────────
def test_rk01_rank_within_group_is_deterministic(test_client, cat_headers):
    d = test_client.get("/api/v1/engine/evaluate/223600010", headers=cat_headers).json()
    for g in GROUP_ORDER:
        group_opts = d["option_groups"][g]
        assert [o["rank_in_group"] for o in group_opts] == list(range(1, len(group_opts) + 1))

    prio = d["option_groups"]["PRIORITY"]
    ids = [o["rule_id"] for o in prio]
    assert prio[0]["rule_id"] == "R_041"  # already MATCHED → 0 conditions to change
    # R_044 needs 1 change vs R_043 needs 2 changes
    assert ids.index("R_044") < ids.index("R_043")
    # Same number of changes: category rule R_038 before ALL_TRAIN rule R_001
    assert ids.index("R_038") < ids.index("R_001")


# ── AC-07: C3 IN_STOCK is never hard-blocked ────────────────────────────────
def test_ac07_c3_in_stock_not_blocked(test_client, cat_headers):
    r = test_client.get(
        "/api/v1/products",
        headers=cat_headers,
        params={"cluster_t1": 3, "stock_status": "IN_STOCK", "limit": 200},
    )
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 20
    assert all(p["cluster_t1"] == 3 and p["stock_status"] == "IN_STOCK" for p in rows)

    for p in rows:
        e = test_client.get(f"/api/v1/engine/evaluate/{p['product_id']}", headers=cat_headers)
        assert e.status_code == 200, p["product_id"]
        ed = e.json()
        assert ed["cluster_t1"] == 3
        assert ed["stock_status"] == "IN_STOCK"
        assert ed["counts"]["BLOCKED"] == 0
        assert all(o["option_group"] != "BLOCKED" for o in ed["options"])
        assert ed["options"], "C3 IN_STOCK SKU should still receive rule options"

    cs = test_client.get("/api/v1/clusters/summary", headers=cat_headers).json()
    c3_rows = [t for t in cs["tier1"] if t["cluster_t1"] == 3]
    assert len(c3_rows) == 1
    assert c3_rows[0]["note"] and "CP-04" in c3_rows[0]["note"]


# ── AC-12: graceful empty message, never force a recommendation ─────────────
def test_ac12_empty_options_message_and_unit_helpers():
    payload = build_options_payload([])
    assert payload["options"] == []
    assert payload["counts"] == {"BLOCKED": 0, "REFERENCE_ONLY": 0, "NEEDS_DATA": 0, "PRIORITY": 0}
    assert payload["group_order"] == GROUP_ORDER
    assert "Chưa tìm được luật phù hợp" in payload["empty_message"]
    assert "không ép đề xuất" in payload["empty_message"]
    assert payload["disclaimer"] == EX_01_DISCLAIMER

    empty_snap = SimpleNamespace(
        category_code="C4",
        stock_status="IN_STOCK",
        market_price_num=100000.0,
        has_gift=False,
        has_promo_text_clean=False,
        deep_discount_30pct=False,
        is_combo_pack=False,
        is_clearance_sale=False,
    )
    assert evaluate_sku_rules(empty_snap, None, [], category_code="C4") == []


def test_antecedent_parsing_and_scope_helpers():
    assert parse_antecedent_tokens("Has_Gift + Deep_Discount_30pct") == [
        "Has_Gift",
        "Deep_Discount_30pct",
    ]
    assert parse_antecedent_tokens("Unknown_Token + Has_Gift") == ["Has_Gift"]

    class R:
        def __init__(self, cat, scope):
            self.category_code = cat
            self.scope = scope

    assert _scope_is_applicable(R("ALL", "ALL_TRAIN"), "C4") is True
    assert _scope_is_applicable(R("C4", "CAT_C4"), "C4") is True
    assert _scope_is_applicable(R("C12", "CAT_C12"), "C4") is False


@pytest.mark.parametrize("sku", ["223600010", "422217969", "422447916"])
def test_golden_skus_resolve_both_sku_and_internal_product_id(test_client, cat_headers, sku):
    by_sku = test_client.get(f"/api/v1/products/{sku}", headers=cat_headers)
    assert by_sku.status_code == 200
    pid = by_sku.json()["product_id"]
    by_pid = test_client.get(f"/api/v1/products/{pid}", headers=cat_headers)
    assert by_pid.status_code == 200
    assert by_pid.json()["sku"] == sku
    assert by_pid.json()["product_id"] == pid
