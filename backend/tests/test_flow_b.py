"""TG-06: Flow B — live inference (S09), What-if simulator (S10), CP-02/CP-03/CP-15/ME-01/ME-02,
AC-08/AC-09/AC-11 and persistence of NewProductEvaluation / WhatIfScenario."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db.models import AuditLog, ModelArtifactVersion, NewProductEvaluation, WhatIfScenario
from app.db.session import SessionLocal
from app.services.constants import EX_01_DISCLAIMER

RUN_ID = "RUN_20261224_233851_HN_SITE_DEFAULT"
MODEL_VERSION = "V3.1.0"
GROUP_ORDER = ["BLOCKED", "REFERENCE_ONLY", "NEEDS_DATA", "PRIORITY"]


def _new_product(client, headers, **overrides):
    body = {
        "product_name": "Test Sunscreen",
        "category_code": "C4",
        "sale_price_num": 165000,
        "market_price_num": 240000,
        "is_in_stock": True,
        "has_gift": True,
        "has_promo_text_clean": False,
        "is_combo_pack": False,
        "is_clearance_sale": False,
    }
    body.update(overrides)
    return client.post("/api/v1/inference/new-product", headers=headers, json=body)


def _what_if(client, headers, **body):
    return client.post("/api/v1/inference/what-if", headers=headers, json=body)


# ── S09 new product (AC-11 / UAT-09) ─────────────────────────────────────────
def test_new_product_live_inference_persists_and_returns_options(test_client, cat_headers):
    r = _new_product(test_client, cat_headers)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d["mode"] == "NEW_PRODUCT_EVALUATION"
    assert d["run_id"] == RUN_ID
    assert d["model_version"] == MODEL_VERSION
    assert d["score_source"] == "LIVE_INFERENCE"
    assert d["is_best_seller_q80"] is None
    assert d["is_best_seller"] is None
    assert d["category_code"] == "C4"
    assert d["category_name"] == "Chăm sóc da mặt"
    assert d["stock_status"] == "IN_STOCK"
    assert d["p50"] == 0.1935
    assert d["p75"] == 0.3617
    assert 0.0 <= d["similarity_score"] <= 1.0
    assert d["similarity_score_100"] == round(d["similarity_score"] * 100, 1)
    assert d["similarity_score_oof"] == d["similarity_score"]
    assert d["similarity_level"] in ("LOW", "MEDIUM", "HIGH")
    expected_level = (
        "HIGH" if d["similarity_score"] >= 0.3617 else ("MEDIUM" if d["similarity_score"] >= 0.1935 else "LOW")
    )
    assert d["similarity_level"] == expected_level
    assert d["cluster_t1"] in (0, 1, 2, 3, 4)
    assert d["cluster_t2"].startswith(f"C{d['cluster_t1']}_S")

    # DV-02 derived values for 165000 / 240000
    assert d["computed_discount_percent"] == 31.25
    assert d["deep_discount_30pct"] is True
    assert d["derived"]["discount_percent"] == 31.25
    assert d["derived"]["deep_discount_30pct"] is True

    # CP-20 4 groups + CP-23 labels
    assert d["group_order"] == GROUP_ORDER
    assert list(d["counts"].keys()) == GROUP_ORDER
    assert d["group_labels"]["PRIORITY"] == "Ưu tiên xem xét"
    assert d["group_labels"]["NEEDS_DATA"] == "Có điều kiện / Thiếu dữ liệu"
    assert d["group_labels"]["REFERENCE_ONLY"] == "Tham khảo (mẫu nhỏ / đảo chiều TEST)"
    assert d["group_labels"]["BLOCKED"] == "Bị chặn đẩy bán (OUT_OF_STOCK)"
    assert d["disclaimer"] == EX_01_DISCLAIMER
    assert d["options"], "C4 live inference should return rule options"
    # Live inference evaluates only rules of the category + ALL_TRAIN scope
    assert {o["scope"] for o in d["options"]} <= {"CAT_C4", "ALL_TRAIN"}
    for g in GROUP_ORDER:
        assert d["counts"][g] == len(d["option_groups"][g])
    # has_gift=True & deep discount => R_044 MATCHED in live inference
    opts = {o["rule_id"]: o for o in d["options"]}
    assert opts["R_044"]["match_status"] == "MATCHED"
    assert opts["R_044"]["option_group"] == "PRIORITY"

    # Persistence
    with SessionLocal() as db:
        row = db.get(NewProductEvaluation, d["evaluation_id"])
        assert row is not None
        assert row.run_id == RUN_ID
        assert row.model_version == MODEL_VERSION
        assert row.score_source == "LIVE_INFERENCE"
        assert row.is_best_seller_q80 is None
        assert row.product_name == "Test Sunscreen"
        assert row.category_code == "C4"
        assert float(row.similarity_score) == d["similarity_score"]
        assert row.similarity_level == d["similarity_level"]
        assert row.cluster_t1 == d["cluster_t1"]
        assert row.cluster_t2 == d["cluster_t2"]
        assert row.input_json["has_gift"] is True
        assert row.result_json["score_source"] == "LIVE_INFERENCE"
        logs = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "NEW_PRODUCT_EVALUATED",
                AuditLog.entity_id == str(d["evaluation_id"]),
            )
        ).all()
        assert len(logs) == 1
        assert logs[0].user_id == 1  # cat_manager


def test_new_product_missing_market_price_keeps_null_and_flags_needs_data(test_client, cat_headers):
    r = _new_product(
        test_client,
        cat_headers,
        product_name="No Market Price Serum",
        sale_price_num=150000,
        market_price_num=None,
        has_gift=True,
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["computed_discount_percent"] is None
    assert d["deep_discount_30pct"] is None
    assert d["derived"]["market_price_num"] is None
    assert d["derived"]["discount_percent"] is None
    opts = {o["rule_id"]: o for o in d["options"]}
    # PC-01: Deep_Discount_30pct cannot be verified without Market_Price_Num → NEEDS_DATA
    r044 = opts["R_044"]
    assert r044["option_group"] == "NEEDS_DATA"
    assert r044["match_status"] == "CONDITIONAL"
    assert r044["missing_fields"] == ["Market_Price_Num (Deep_Discount_30pct)"]
    assert "DATA_MISSING" in r044["warnings"]
    assert "Market_Price_Num" in r044["required_change"]
    # R_041 (only Deep_Discount_30pct) also NEEDS_DATA
    assert opts["R_041"]["option_group"] == "NEEDS_DATA"
    assert opts["R_041"]["match_status"] == "CONDITIONAL"
    # R_043 (no Deep_Discount token) still PRIORITY
    assert opts["R_043"]["option_group"] == "PRIORITY"
    assert d["counts"]["NEEDS_DATA"] >= 2
    assert d["counts"]["PRIORITY"] >= 1


def test_new_product_out_of_stock_blocks_all_options(test_client, cat_headers):
    r = _new_product(test_client, cat_headers, product_name="OOS New Product", is_in_stock=False)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["stock_status"] == "OUT_OF_STOCK"
    assert all(o["option_group"] == "BLOCKED" for o in d["options"])
    assert d["counts"]["BLOCKED"] == len(d["options"])
    assert d["counts"]["PRIORITY"] == 0
    assert d["counts"]["NEEDS_DATA"] == 0


@pytest.mark.parametrize(
    "overrides,keyword",
    [
        ({"category_code": "C999"}, "ME-01"),
        ({"category_code": "C4", "product_name": "   "}, "S09"),
        ({"product_name": "x" * 257}, "S09"),
        ({"sale_price_num": 0}, "DV-01"),
        ({"sale_price_num": -5000}, "DV-01"),
        ({"market_price_num": 100000}, "DV-01"),
        ({"market_price_num": -1}, "DV-01"),
        ({"discount_percent": 150}, "DV-01"),
        ({"discount_percent": -1}, "DV-01"),
        ({"deal_progress_raw": 200}, "DV-01"),
    ],
)
def test_new_product_validation_errors(test_client, cat_headers, overrides, keyword):
    r = _new_product(test_client, cat_headers, **overrides)
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert keyword in detail or keyword.lower() in detail.lower()


def test_new_product_rbac(test_client, cat_headers, mkt_headers, admin_headers):
    # No token → 401
    r = test_client.post("/api/v1/inference/new-product", json={"product_name": "x", "category_code": "C4", "sale_price_num": 1})
    assert r.status_code == 401
    # ADMIN → 403
    assert _new_product(test_client, admin_headers).status_code == 403
    # 2026-12-26 RBAC remediation (người dùng phê duyệt cập nhật Expected Result):
    # docs/05 Permission Matrix F09–F10 quy định MKT chỉ có quyền View trên S09.
    # Trước đây test giữ tương thích cũ (MKT POST -> 200, OI-11/DEF-015); nay backend
    # thực thi đúng ma trận quyền: MKT POST /inference/new-product trả 403.
    # UI MKT vẫn xem được S09 (view-only) và đọc kết quả đã lưu qua GET.
    r_mkt = _new_product(test_client, mkt_headers, product_name="MKT New Product")
    assert r_mkt.status_code == 403, r_mkt.text
    # CAT vẫn được thực thi S09 (200) — luồng nghiệp vụ chính không đổi.
    r_cat = _new_product(test_client, cat_headers, product_name="CAT New Product")
    assert r_cat.status_code == 200, r_cat.text


def test_saved_flow_b_results_access_rbac(
    test_client, cat_headers, mkt_headers, admin_headers
):
    """Quyền truy cập kết quả Flow B đã lưu: CAT/MKT được xem, ADMIN/không token bị chặn."""
    # CAT tạo kết quả S09; MKT không được tạo nhưng được xem (F09–F10 View).
    created = _new_product(test_client, cat_headers, product_name="Saved Eval RBAC")
    assert created.status_code == 200, created.text
    eval_id = created.json()["evaluation_id"]

    for headers in (cat_headers, mkt_headers):
        r_list = test_client.get("/api/v1/inference/new-product/evaluations", headers=headers)
        assert r_list.status_code == 200, r_list.text
        assert any(row["evaluation_id"] == eval_id for row in r_list.json())
        r_detail = test_client.get(
            f"/api/v1/inference/new-product/evaluations/{eval_id}", headers=headers
        )
        assert r_detail.status_code == 200, r_detail.text
        detail = r_detail.json()
        assert detail["score_source"] == "LIVE_INFERENCE"
        assert detail["is_best_seller_q80"] is None
        assert detail["disclaimer"] == EX_01_DISCLAIMER
        assert detail["input"]["product_name"] == "Saved Eval RBAC"
    assert test_client.get(
        "/api/v1/inference/new-product/evaluations", headers=admin_headers
    ).status_code == 403
    assert test_client.get(
        f"/api/v1/inference/new-product/evaluations/{eval_id}"
    ).status_code == 401

    # MKT tạo What-if; CAT được xem (View), ADMIN bị chặn.
    r = _what_if(test_client, mkt_headers, product_id="223600010", has_gift=True)
    assert r.status_code == 200, r.text
    scen_id = r.json()["scenario_id"]
    for headers in (cat_headers, mkt_headers):
        r_list = test_client.get("/api/v1/inference/what-if/scenarios", headers=headers)
        assert r_list.status_code == 200, r_list.text
        assert any(row["scenario_id"] == scen_id for row in r_list.json())
        r_detail = test_client.get(
            f"/api/v1/inference/what-if/scenarios/{scen_id}", headers=headers
        )
        assert r_detail.status_code == 200, r_detail.text
        data = r_detail.json()
        assert data["score_source"] == {"baseline": "LIVE_INFERENCE", "scenario": "SCENARIO"}
        assert data["delta"]["rule_changed_count"] >= 1
        assert data["disclaimer"] == EX_01_DISCLAIMER
    assert test_client.get(
        "/api/v1/inference/what-if/scenarios", headers=admin_headers
    ).status_code == 403
    assert test_client.get(
        f"/api/v1/inference/what-if/scenarios/{scen_id}"
    ).status_code == 401
    assert test_client.get(
        "/api/v1/inference/what-if/scenarios/999999999", headers=mkt_headers
    ).status_code == 404


# ── AC-09 / CP-02: model load failure → 503, Flow A stays 200 ────────────────
def test_ac09_model_load_failure_503_flow_a_still_200(
    test_client, cat_headers, mkt_headers, monkeypatch
):
    import app.services.ml_inference as ml

    def boom(*args, **kwargs):
        raise RuntimeError("simulated corrupt joblib artifact")

    monkeypatch.setattr(ml.joblib, "load", boom)
    ml.clear_model_cache()

    # Flow B new product → 503
    r = _new_product(test_client, cat_headers)
    assert r.status_code == 503, r.text
    assert "Luồng B" in r.json()["detail"]
    assert "refit" in r.json()["detail"]

    # Model marked UNAVAILABLE + audit trail recorded; no artifact refit
    with SessionLocal() as db:
        mv = db.get(ModelArtifactVersion, MODEL_VERSION)
        assert mv is not None and mv.status == "UNAVAILABLE"
        assert mv.checksum_sha256  # metadata untouched
        logs = db.scalars(select(AuditLog).where(AuditLog.action == "MODEL_UNAVAILABLE")).all()
        assert len(logs) == 1
        assert logs[0].entity_id == MODEL_VERSION
        assert "simulated corrupt joblib" in logs[0].detail_json.get("error", "")

    # Subsequent Flow B calls are guarded by model readiness check → 503
    r2 = _new_product(test_client, cat_headers)
    assert r2.status_code == 503
    assert "UNAVAILABLE" in r2.json()["detail"]
    r3 = _what_if(test_client, mkt_headers, product_id="223600010", has_gift=True)
    assert r3.status_code == 503

    # Luồng A (precomputed) vẫn chạy bình thường
    assert test_client.get("/api/v1/dashboard/summary", headers=cat_headers).status_code == 200
    assert test_client.get("/api/v1/products", headers=cat_headers).status_code == 200
    ev = test_client.get("/api/v1/engine/evaluate/223600010", headers=cat_headers)
    assert ev.status_code == 200
    assert any(o["rule_id"] == "R_044" for o in ev.json()["options"])
    assert test_client.get("/api/v1/products/223600010", headers=cat_headers).status_code == 200
    assert test_client.get("/api/v1/rules", headers=cat_headers).status_code == 200
    assert test_client.get("/api/v1/clusters/summary", headers=cat_headers).status_code == 200
    # Flow A shortlist/decision still work while model unavailable
    sl = test_client.post(
        "/api/v1/shortlists", headers=cat_headers, json={"title": "Flow A while model down", "product_ids": ["223600010"]}
    )
    assert sl.status_code == 201


# ── S10 What-if (AC-08 / CP-03 / CP-15 / WI-01) ──────────────────────────────
def test_ac08_what_if_baseline_scenario_rule_changes_and_persistence(
    test_client, mkt_headers, monkeypatch
):
    r = _what_if(test_client, mkt_headers, product_id="223600010", has_gift=True)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d["run_id"] == RUN_ID
    assert d["model_version"] == MODEL_VERSION
    assert d["product_id"] == "11472"
    assert d["sku"] == "223600010"
    assert d["score_source"] == {"baseline": "LIVE_INFERENCE", "scenario": "SCENARIO"}
    assert d["disclaimer"] == EX_01_DISCLAIMER

    base = d["baseline"]
    scen = d["scenario"]
    assert base["score_source"] == "LIVE_INFERENCE"
    assert scen["score_source"] == "SCENARIO"
    assert base["model_version"] == scen["model_version"] == MODEL_VERSION
    assert base["cluster_t1"] == 1
    assert base["cluster_t2"] == "C1_S1"
    assert base["attributes"]["has_gift"] is False  # snapshot truth
    assert scen["attributes"]["has_gift"] is True
    # Fields not sent are inherited from baseline
    assert scen["attributes"]["sale_price_num"] == base["attributes"]["sale_price_num"]
    assert scen["attributes"]["market_price_num"] == base["attributes"]["market_price_num"]
    assert base["stock_status"] == scen["stock_status"] == "IN_STOCK"
    for side in (base, scen):
        assert side["group_order"] == GROUP_ORDER
        assert list(side["counts"].keys()) == GROUP_ORDER
        assert side["options"]
        assert {o["scope"] for o in side["options"]} <= {"CAT_C4", "ALL_TRAIN"}

    # Rule change detection: R_044 CANDIDATE → MATCHED in scenario
    changes = {c["rule_id"]: c for c in d["delta"]["rule_changes"]}
    assert "R_044" in changes
    ch = changes["R_044"]
    assert ch["baseline_group"] == "PRIORITY"
    assert ch["scenario_group"] == "PRIORITY"
    assert ch["baseline_match_status"] == "CANDIDATE"
    assert ch["scenario_match_status"] == "MATCHED"
    assert ch["changed_match_status"] is True
    assert ch["changed_group"] is False
    assert ch["scope"] == "CAT_C4"

    # rule_change mirrors delta.rule_changes
    rc = d["rule_change"]
    assert rc["changed_count"] == len(d["delta"]["rule_changes"]) == d["delta"]["rule_changed_count"]
    assert [c["rule_id"] for c in rc["changes"]] == [c["rule_id"] for c in d["delta"]["rule_changes"]]
    assert str(rc["changed_count"]) in rc["summary"]

    # Scenario option reflects MATCHED and maintain-configuration guidance
    scen_opts = {o["rule_id"]: o for o in scen["options"]}
    base_opts = {o["rule_id"]: o for o in base["options"]}
    assert scen_opts["R_044"]["match_status"] == "MATCHED"
    assert scen_opts["R_044"]["required_change"] == "Duy trì cấu hình khuyến mãi hiện tại"
    assert base_opts["R_044"]["match_status"] == "CANDIDATE"
    assert "Has_Gift" in base_opts["R_044"]["required_change"]

    # Delta fields
    delta = d["delta"]
    assert delta["similarity_score_delta"] == round(
        scen["similarity_score"] - base["similarity_score"], 4
    )
    assert delta["similarity_score_delta_100"] == round(delta["similarity_score_delta"] * 100, 1)
    assert isinstance(delta["level_changed"], bool)
    assert isinstance(delta["cluster_changed"], bool)
    assert isinstance(delta["cluster_t2_changed"], bool)
    assert list(delta["counts_delta"].keys()) == GROUP_ORDER
    for g in GROUP_ORDER:
        assert delta["counts_delta"][g] == scen["counts"][g] - base["counts"][g]

    # Persistence: WhatIfScenario + audit + both sides share the same pipeline/model
    with SessionLocal() as db:
        row = db.get(WhatIfScenario, d["scenario_id"])
        assert row is not None
        assert row.product_id == "11472"
        assert row.run_id == RUN_ID
        assert row.model_version == MODEL_VERSION
        assert row.created_by_id == 2  # mkt_manager
        assert row.input_json["has_gift"] is True
        assert row.baseline_json["score_source"] == "LIVE_INFERENCE"
        assert row.scenario_json["score_source"] == "SCENARIO"
        assert "options" not in row.baseline_json and "options" not in row.scenario_json
        assert row.delta_json["rule_changed_count"] == len(changes)
        assert "R_044" in {c["rule_id"] for c in row.delta_json["rule_changes"]}
        logs = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "WHAT_IF_SIMULATED", AuditLog.entity_id == str(d["scenario_id"])
            )
        ).all()
        assert len(logs) == 1


def test_what_if_price_change_recomputes_discount_and_deep_discount(test_client, mkt_headers):
    # Baseline SKU missing Market_Price_Num: derived discount/deep must be None
    r = _what_if(test_client, mkt_headers, product_id="422217969", has_gift=True)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["baseline"]["computed_discount_percent"] is None
    assert d["baseline"]["deep_discount_30pct"] is None
    assert d["scenario"]["computed_discount_percent"] is None
    assert d["scenario"]["deep_discount_30pct"] is None
    scen_opts = {o["rule_id"]: o for o in d["scenario"]["options"]}
    # Never fill missing market price with 0 → R_044 remains NEEDS_DATA/CONDITIONAL
    assert scen_opts["R_044"]["option_group"] == "NEEDS_DATA"
    assert scen_opts["R_044"]["match_status"] == "CONDITIONAL"
    assert scen_opts["R_044"]["missing_fields"] == ["Market_Price_Num (Deep_Discount_30pct)"]

    # Override prices → DV-02 recomputes discount & Deep_Discount_30pct from new prices
    r = _what_if(
        test_client,
        mkt_headers,
        product_id="422217969",
        sale_price_num=100000,
        market_price_num=240000,
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["baseline"]["attributes"]["market_price_num"] is None
    assert d["scenario"]["attributes"]["sale_price_num"] == 100000
    assert d["scenario"]["attributes"]["market_price_num"] == 240000
    assert d["scenario"]["computed_discount_percent"] == 58.3333
    assert d["scenario"]["deep_discount_30pct"] is True
    scen_opts = {o["rule_id"]: o for o in d["scenario"]["options"]}
    assert scen_opts["R_041"]["match_status"] == "MATCHED"
    assert scen_opts["R_041"]["option_group"] == "PRIORITY"
    assert scen_opts["R_044"]["option_group"] == "PRIORITY"
    # Baseline still reports its original score source and model version
    assert d["baseline"]["score_source"] == "LIVE_INFERENCE"
    assert d["scenario"]["score_source"] == "SCENARIO"
    assert d["baseline"]["model_version"] == d["scenario"]["model_version"] == MODEL_VERSION

    # Changing only sale price also recomputes discount from the baseline market price
    r = _what_if(test_client, mkt_headers, product_id="223600010", sale_price_num=100000)
    assert r.status_code == 200, r.text
    d = r.json()
    base_market = d["baseline"]["attributes"]["market_price_num"]
    assert d["scenario"]["attributes"]["sale_price_num"] == 100000
    assert d["scenario"]["attributes"]["market_price_num"] == base_market
    assert d["scenario"]["computed_discount_percent"] == round(
        (base_market - 100000) / base_market * 100, 4
    )
    assert d["scenario"]["deep_discount_30pct"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"product_id": "102959", "sale_price_num": 300000, "market_price_num": 200000},
        {"product_id": "000000000", "has_gift": True},
        {"product_id": "", "has_gift": True},
        {"product_id": "223600010", "sale_price_num": 0},
        {"product_id": "223600010", "sale_price_num": -1},
        {"product_id": "223600010", "discount_percent": 150},
        {"product_id": "223600010", "deal_progress_raw": 250},
        {"product_id": "223600010", "market_price_num": -5},
    ],
)
def test_cp15_what_if_errors_stay_in_s10_and_do_not_persist(test_client, mkt_headers, payload):
    before = None
    with SessionLocal() as db:
        before = db.query(WhatIfScenario).count()
    r = _what_if(test_client, mkt_headers, **payload)
    assert r.status_code == 400, r.text
    assert "S10" in r.json()["detail"]
    with SessionLocal() as db:
        assert db.query(WhatIfScenario).count() == before


def test_what_if_rbac(test_client, cat_headers, admin_headers):
    assert _what_if(test_client, cat_headers, product_id="223600010", has_gift=True).status_code == 403
    assert _what_if(test_client, admin_headers, product_id="223600010", has_gift=True).status_code == 403
    r = test_client.post("/api/v1/inference/what-if", json={"product_id": "223600010"})
    assert r.status_code == 401
