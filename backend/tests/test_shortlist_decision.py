"""TG-04 & TG-05: Shortlist collaboration, CP-26/CP-34/CP-35, SH-01, comments,
Decision Records immutable + evidence + filters, export CSV BOM + EX-01."""
from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import select

from app.db.models import (
    AuditLog,
    DecisionRecord,
    DecisionResult,
    RecommendationAlternative,
    RuleEvidence,
    Shortlist,
    ShortlistComment,
)
from app.db.session import SessionLocal
from app.services.constants import EX_01_DISCLAIMER

RUN_ID = "RUN_20261224_233851_HN_SITE_DEFAULT"
MODEL_VERSION = "V3.1.0"


def _create_shortlist(client, headers, product_ids, title="Đợt rà soát test"):
    r = client.post(
        "/api/v1/shortlists",
        headers=headers,
        json={"title": title, "product_ids": product_ids},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _status(client, headers, sl_id, new_status, expected_version):
    return client.patch(
        f"/api/v1/shortlists/{sl_id}/status",
        headers=headers,
        json={"new_status": new_status, "expected_version": expected_version},
    )


def _decision(client, headers, **body):
    return client.post("/api/v1/decisions", headers=headers, json=body)


# ── TG-04: Shortlist lifecycle, RBAC, SH-01, comments, CP-35 ────────────────
def test_shortlist_full_lifecycle_and_lock_after_shared(
    test_client, cat_headers, mkt_headers, admin_headers
):
    # CAT tạo DRAFT với 1 SKU IN_STOCK
    created = _create_shortlist(test_client, cat_headers, ["223600010"], "UAT-05 Full lifecycle")
    sl_id = created["id"]
    assert created["status"] == "DRAFT"
    assert created["status_label"] == "Nháp"
    assert created["version"] == 1
    assert created["item_count"] == 1
    assert created["run_id"] == RUN_ID

    # Thêm SKU thứ 2 (IN_STOCK, thiếu giá gốc) kèm expected_version
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items",
        headers=cat_headers,
        json={"product_id": "422217969", "expected_version": 1},
    )
    assert r.status_code == 201, r.text
    assert r.json()["product_id"] == "116985"
    assert r.json()["sku"] == "422217969"
    assert r.json()["version"] == 2

    # MKT không thấy DRAFT (403); ADMIN không có quyền Shortlist (403)
    assert test_client.get(f"/api/v1/shortlists/{sl_id}", headers=mkt_headers).status_code == 403
    assert test_client.get(f"/api/v1/shortlists/{sl_id}", headers=admin_headers).status_code == 403
    mkt_list = test_client.get("/api/v1/shortlists", headers=mkt_headers).json()
    assert all(x["id"] != sl_id for x in mkt_list)
    cat_list = test_client.get("/api/v1/shortlists", headers=cat_headers).json()
    assert any(x["id"] == sl_id and x["version"] == 2 for x in cat_list)

    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat_headers).json()
    assert detail["version"] == 2
    assert detail["items_locked"] is False
    assert detail["can_edit_items"] is True
    assert detail["allowed_next"] == [{"status": "SHARED", "label": "Đã chia sẻ"}]
    assert {it["product_id"] for it in detail["items"]} == {"11472", "116985"}
    assert all(it["stock_status"] == "IN_STOCK" for it in detail["items"])
    assert detail["disclaimer"] == EX_01_DISCLAIMER

    # CP-35 optimistic lock: version cũ → 409
    r = _status(test_client, cat_headers, sl_id, "SHARED", 1)
    assert r.status_code == 409
    assert "CP-35" in r.json()["detail"]

    # MKT cannot share DRAFT; ADMIN gets 403 from RBAC
    assert _status(test_client, mkt_headers, sl_id, "SHARED", 2).status_code == 403
    assert _status(test_client, admin_headers, sl_id, "SHARED", 2).status_code == 403

    # CAT owner shares DRAFT → SHARED
    r = _status(test_client, cat_headers, sl_id, "SHARED", 2)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SHARED"
    assert r.json()["version"] == 3

    # SH-01: after SHARED, items are locked
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items",
        headers=cat_headers,
        json={"product_id": "223600010"},
    )
    assert r.status_code == 400
    assert "SH-01" in r.json()["detail"]
    r = test_client.delete(
        f"/api/v1/shortlists/{sl_id}/items/223600010", headers=cat_headers
    )
    assert r.status_code == 400
    assert "SH-01" in r.json()["detail"]
    r = test_client.patch(
        f"/api/v1/shortlists/{sl_id}", headers=cat_headers, json={"title": "Đổi tên trái phép"}
    )
    assert r.status_code == 400
    r = test_client.delete(f"/api/v1/shortlists/{sl_id}", headers=cat_headers)
    assert r.status_code == 400

    # MKT now sees SHARED list, it is locked and only MKT can accept → IN_REVIEW
    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=mkt_headers).json()
    assert detail["status"] == "SHARED"
    assert detail["items_locked"] is True
    assert detail["can_edit_items"] is False
    assert detail["allowed_next"] == [{"status": "IN_REVIEW", "label": "Đang rà soát"}]
    cat_detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat_headers).json()
    assert cat_detail["allowed_next"] == []
    assert _status(test_client, cat_headers, sl_id, "IN_REVIEW", 3).status_code == 403

    r = _status(test_client, mkt_headers, sl_id, "IN_REVIEW", 3)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "IN_REVIEW"
    assert r.json()["version"] == 4

    # MKT comment + request NEEDS_INFO
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/comments",
        headers=mkt_headers,
        json={"body": "Thiếu giá gốc cho SKU Torriden, cần bổ sung.", "product_id": "422217969"},
    )
    assert r.status_code == 201, r.text
    c1 = r.json()
    assert c1["product_id"] == "116985"
    assert c1["author_role"] == "MARKETING_MANAGER"
    assert c1["shortlist_id"] == sl_id

    r = _status(test_client, mkt_headers, sl_id, "NEEDS_INFO", 4)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "NEEDS_INFO"
    assert r.json()["version"] == 5
    assert r.json()["status_label"] == "Cần bổ sung"

    # CAT replies on item while NEEDS_INFO → item marked NEEDS_INFO
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/comments",
        headers=cat_headers,
        json={"body": "Đã ghi nhận, sẽ bổ sung giá gốc.", "product_id": "422217969"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["author_role"] == "CATEGORY_MANAGER"
    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat_headers).json()
    item_map = {it["product_id"]: it for it in detail["items"]}
    assert item_map["116985"]["item_status"] == "NEEDS_INFO"
    assert len(detail["comments"]) == 2
    assert [c["body"] for c in detail["comments"]] == [
        "Thiếu giá gốc cho SKU Torriden, cần bổ sung.",
        "Đã ghi nhận, sẽ bổ sung giá gốc.",
    ]
    comments = test_client.get(f"/api/v1/shortlists/{sl_id}/comments", headers=mkt_headers).json()
    assert len(comments) == 2
    assert comments[0]["author_role"] == "MARKETING_MANAGER"

    # CAT replies → back to IN_REVIEW (only CAT can move NEEDS_INFO → IN_REVIEW)
    assert _status(test_client, mkt_headers, sl_id, "IN_REVIEW", 5).status_code == 403
    r = _status(test_client, cat_headers, sl_id, "IN_REVIEW", 5)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 6

    # COMPLETED is hidden/blocked while items are not final
    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=mkt_headers).json()
    assert all(n["status"] != "COMPLETED" for n in detail["allowed_next"])
    r = _status(test_client, mkt_headers, sl_id, "COMPLETED", 6)
    assert r.status_code == 400

    # Record decisions for both items. Missing reference price requires a hold.
    r1 = _decision(
        test_client,
        mkt_headers,
        product_id="223600010",
        shortlist_id=sl_id, expected_item_version=0, expected_run_id=RUN_ID, expected_model_version=MODEL_VERSION,
        expected_version=6,
        option_group="PRIORITY",
        decision_status="SELECTED",
        selected_rule_id="R_044",
        rationale="Chốt bật quà tặng cho Senka",
    )
    assert r1.status_code == 201, r1.text
    r2 = _decision(
        test_client,
        mkt_headers,
        product_id="422217969",
        shortlist_id=sl_id, expected_item_version=0, expected_run_id=RUN_ID, expected_model_version=MODEL_VERSION,
        expected_version=7, option_group="NEEDS_DATA",
        decision_status="ON_HOLD",
        selected_rule_id="R_044",
        rationale="Chờ bổ sung giá gốc",
    )
    assert r2.status_code == 201, r2.text

    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=mkt_headers).json()
    assert {it["item_status"] for it in detail["items"]} == {"DECIDED", "ON_HOLD"}
    assert any(n["status"] == "COMPLETED" for n in detail["allowed_next"])

    r = _status(test_client, mkt_headers, sl_id, "COMPLETED", 8)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED"
    assert r.json()["version"] == 9

    # Only CAT or MKT can archive; only from COMPLETED
    assert _status(test_client, cat_headers, sl_id, "IN_REVIEW", 9).status_code == 400
    r = _status(test_client, cat_headers, sl_id, "ARCHIVED", 9)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ARCHIVED"
    assert r.json()["version"] == 10

    # ARCHIVED: read-only, comments blocked, transitions blocked
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/comments",
        headers=mkt_headers,
        json={"body": "Bình luận muộn"},
    )
    assert r.status_code == 400
    r = _status(test_client, mkt_headers, sl_id, "IN_REVIEW", 10)
    assert r.status_code == 400
    detail = test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat_headers).json()
    assert detail["status"] == "ARCHIVED"
    assert detail["items_locked"] is True
    assert detail["allowed_next"] == []

    # New decision on ARCHIVED shortlist blocked
    r = _decision(
        test_client,
        cat_headers,
        product_id="223600010",
        shortlist_id=sl_id,
        option_group="PRIORITY",
        decision_status="ON_HOLD",
        selected_rule_id="R_044",
    )
    assert r.status_code == 400

    # Audit trail recorded
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action)).all())
        for expected in (
            "SHORTLIST_CREATED",
            "SHORTLIST_ITEM_ADDED",
            "SHORTLIST_COMMENT_ADDED",
            "SHORTLIST_STATUS_CHANGE",
            "DECISION_RECORDED",
        ):
            assert expected in actions


def test_shortlist_draft_crud_rbac_object_level_and_cp26(
    test_client, cat_headers, mkt_headers, admin_headers
):
    # Create DRAFT
    created = _create_shortlist(test_client, cat_headers, [], "  Draft CRUD  ")
    sl_id = created["id"]
    assert created["title"] == "Draft CRUD"
    assert created["version"] == 1

    # Owner updates title with expected_version → version 2
    r = test_client.patch(
        f"/api/v1/shortlists/{sl_id}",
        headers=cat_headers,
        json={"title": "Draft CRUD updated", "note": "ghi chú", "expected_version": 1},
    )
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Draft CRUD updated"
    assert r.json()["version"] == 2

    # Stale version → 409 CP-35
    r = test_client.patch(
        f"/api/v1/shortlists/{sl_id}",
        headers=cat_headers,
        json={"title": "Stale", "expected_version": 1},
    )
    assert r.status_code == 409
    assert "CP-35" in r.json()["detail"]

    # Add item (no expected_version = optional) & duplicate & CP-26 OOS
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items", headers=cat_headers, json={"product_id": "223600010"}
    )
    assert r.status_code == 201
    assert r.json()["version"] == 3
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items", headers=cat_headers, json={"product_id": "223600010"}
    )
    assert r.status_code == 409
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items", headers=cat_headers, json={"product_id": "422447916"}
    )
    assert r.status_code == 400
    assert "CP-26" in r.json()["detail"]
    r = test_client.post(
        f"/api/v1/shortlists/{sl_id}/items", headers=cat_headers, json={"product_id": "000000000"}
    )
    assert r.status_code == 404

    # Remove item: stale version 409, then success version 4
    r = test_client.delete(
        f"/api/v1/shortlists/{sl_id}/items/223600010", headers=cat_headers, params={"expected_version": 2}
    )
    assert r.status_code == 409
    r = test_client.delete(
        f"/api/v1/shortlists/{sl_id}/items/223600010", headers=cat_headers, params={"expected_version": 3}
    )
    assert r.status_code == 200, r.text
    assert r.json()["removed_product_id"] == "11472"
    assert r.json()["version"] == 4

    # MKT cannot edit/delete; ADMIN blocked entirely
    assert (
        test_client.patch(
            f"/api/v1/shortlists/{sl_id}", headers=mkt_headers, json={"title": "MKT edit"}
        ).status_code
        == 403
    )
    assert test_client.delete(f"/api/v1/shortlists/{sl_id}", headers=mkt_headers).status_code == 403
    assert test_client.post(
        f"/api/v1/shortlists/{sl_id}/items", headers=mkt_headers, json={"product_id": "422217969"}
    ).status_code == 403
    assert test_client.delete(f"/api/v1/shortlists/{sl_id}", headers=admin_headers).status_code == 403
    assert test_client.post(
        "/api/v1/shortlists", headers=admin_headers, json={"title": "ADM", "product_ids": []}
    ).status_code == 403

    # Second CAT user: object-level ownership must block access (403)
    r = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "username": "cat_other_test",
            "full_name": "CAT Other",
            "role": "CATEGORY_MANAGER",
            "password": "Other@123",
        },
    )
    assert r.status_code == 201, r.text
    tok = test_client.post(
        "/api/v1/auth/login", json={"username": "cat_other_test", "password": "Other@123"}
    ).json()["access_token"]
    cat2 = {"Authorization": f"Bearer {tok}"}
    assert test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat2).status_code == 403
    assert _status(test_client, cat2, sl_id, "SHARED", 4).status_code == 403
    assert (
        test_client.patch(
            f"/api/v1/shortlists/{sl_id}", headers=cat2, json={"title": "Hijack"}
        ).status_code
        == 403
    )

    # Delete DRAFT: stale version 409 → correct version 4 → 200
    r = test_client.delete(f"/api/v1/shortlists/{sl_id}", headers=cat_headers, params={"expected_version": 3})
    assert r.status_code == 409
    r = test_client.delete(f"/api/v1/shortlists/{sl_id}", headers=cat_headers, params={"expected_version": 4})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert test_client.get(f"/api/v1/shortlists/{sl_id}", headers=cat_headers).status_code == 404

    # Empty title rejected; CP-26 on create rejected
    assert test_client.post(
        "/api/v1/shortlists", headers=cat_headers, json={"title": "   ", "product_ids": []}
    ).status_code == 400
    r = test_client.post(
        "/api/v1/shortlists", headers=cat_headers, json={"title": "OOS create", "product_ids": ["422447916"]}
    )
    assert r.status_code == 400
    assert "CP-26" in r.json()["detail"]


# ── TG-05: Decision immutable + evidence + filters + RBAC ───────────────────
def test_ac10_decision_immutable_evidence_and_filters(
    test_client, cat_headers, mkt_headers, admin_headers
):
    # CAT records a decision with selected rule R_044 (no shortlist)
    r = _decision(
        test_client,
        cat_headers,
        product_id="223600010",
        objective="PROMOTION_SELECTION",
        option_group="PRIORITY",
        decision_status="ON_HOLD",
        selected_rule_id="R_044",
        rationale="Cần xác nhận ngân sách quà tặng",
        note="Chờ duyệt Q1",
        evidence_json={"context": "UAT-06"},
    )
    assert r.status_code == 201, r.text
    d1 = r.json()
    dec1_id = d1["id"]

    assert d1["product_id"] == "11472"
    assert d1["sku"] == "223600010"
    assert d1["category_code"] == "C4"
    assert d1["run_id"] == RUN_ID
    assert d1["model_version"] == MODEL_VERSION
    assert d1["score_source"] in ("OOF_TRAIN", "TEST", "LIVE_INFERENCE", "SCENARIO")
    assert d1["decision_status"] == "ON_HOLD"
    assert d1["option_group"] == "PRIORITY"
    assert d1["selected_rule_id"] == "R_044"
    assert d1["decided_by_username"] == "cat_manager"
    assert d1["decided_at"]
    assert d1["disclaimer"] == EX_01_DISCLAIMER

    # Immutable evidence snapshot
    ev = d1["evidence_json"]
    assert ev["context"] == "UAT-06"
    assert ev["match_status"] == "CANDIDATE"
    assert ev["rule"]["rule_id"] == "R_044"
    assert ev["rule"]["scope"] == "CAT_C4"
    assert ev["rule"]["antecedents"] == "Has_Gift + Deep_Discount_30pct"
    assert ev["rule"]["lift"] == 1.6814
    assert ev["rule"]["test_validation_status"] == "STABLE_ON_TEST"
    assert ev["rule"]["model_version"] == MODEL_VERSION
    assert len(d1["evidence"]) == 1
    assert d1["evidence"][0]["rule_id"] == "R_044"
    assert d1["evidence"][0]["evidence_json"]["rule"]["lift"] == 1.6814

    # Persisted graph: Result → Alternative → RuleEvidence, Record → all
    with SessionLocal() as db:
        rec = db.get(DecisionRecord, dec1_id)
        assert rec is not None
        assert rec.decided_by_id == d1["decided_by_id"]
        result = db.get(DecisionResult, rec.result_id)
        assert result is not None and result.run_id == RUN_ID
        alt = db.get(RecommendationAlternative, rec.selected_alternative_id)
        assert alt is not None and alt.result_id == result.id
        assert alt.option_group == "PRIORITY"
        assert alt.alternative_group == "PRIORITY"
        assert alt.match_status == "CANDIDATE"
        ev_rows = db.scalars(select(RuleEvidence).where(RuleEvidence.alternative_id == alt.id)).all()
        assert len(ev_rows) == 1 and ev_rows[0].rule_id == "R_044"

    # Immutability: no update/delete endpoints (405 Method Not Allowed)
    for method in ("patch", "put", "delete"):
        rr = getattr(test_client, method)(f"/api/v1/decisions/{dec1_id}", headers=cat_headers)
        assert rr.status_code == 405, f"{method} must not mutate immutable Decision_Record"

    # MKT records a second decision (different actor/status/category filter path)
    r = _decision(
        test_client,
        mkt_headers,
        product_id="422217969",
        objective="PROMOTION_SELECTION",
        option_group="NEEDS_DATA",
        decision_status="REJECTED",
        selected_rule_id="R_044",
        rationale="Chưa đủ dữ liệu giá gốc",
    )
    assert r.status_code == 201, r.text
    d2 = r.json()
    dec2_id = d2["id"]
    assert d2["product_id"] == "116985"
    assert d2["option_group"] == "NEEDS_DATA"
    assert d2["decision_status"] == "REJECTED"
    assert d2["evidence_json"]["match_status"] == "CONDITIONAL"
    assert d2["decided_by_username"] == "mkt_manager"

    # ── Invalid decisions are rejected with 400 ─────────────────────────────
    base = dict(product_id="223600010", option_group="PRIORITY", selected_rule_id="R_044")
    assert _decision(test_client, cat_headers, **{**base, "option_group": "BLOCKED", "decision_status": "SELECTED"}).status_code == 400
    assert _decision(test_client, cat_headers, **{**base, "objective": "BAD_OBJECTIVE"}).status_code == 400
    assert _decision(test_client, cat_headers, **{**base, "option_group": "CONDITIONAL"}).status_code == 400
    assert _decision(test_client, cat_headers, **{**base, "decision_status": "APPROVED"}).status_code == 400
    assert _decision(test_client, cat_headers, **{**base, "score_source": "GUESS"}).status_code == 400

    r = _decision(
        test_client, cat_headers, product_id="223600010", option_group="PRIORITY", decision_status="SELECTED"
    )
    assert r.status_code == 400 and "DM-01" in r.json()["detail"]

    r = _decision(
        test_client, cat_headers, product_id="223600010", option_group="PRIORITY",
        decision_status="SELECTED", selected_rule_id="R_021",  # CAT_C12 rule on a C4 SKU
    )
    assert r.status_code == 400 and "không thuộc ngành" in r.json()["detail"]

    r = _decision(
        test_client, cat_headers, product_id="223600010", option_group="PRIORITY",
        decision_status="SELECTED", selected_rule_id="R_999",
    )
    assert r.status_code == 400

    r = _decision(
        test_client, cat_headers, product_id="999999999", option_group="PRIORITY",
        decision_status="ON_HOLD", evidence_json={"note": "x"},
    )
    assert r.status_code == 404

    # ADMIN (and unauthenticated) cannot record decisions
    assert _decision(test_client, admin_headers, **base, decision_status="ON_HOLD").status_code == 403
    assert test_client.post("/api/v1/decisions", json={**base, "decision_status": "ON_HOLD"}).status_code == 401

    # MKT cannot attach a decision to a CAT DRAFT shortlist (not shared yet)
    draft = _create_shortlist(test_client, cat_headers, ["223600010"], "Draft for decision")
    r = _decision(
        test_client, mkt_headers, product_id="223600010", shortlist_id=draft["id"],
        option_group="PRIORITY", decision_status="SELECTED", selected_rule_id="R_044",
    )
    assert r.status_code == 403

    # ── Filters on decision history ─────────────────────────────────────────
    def ids(params):
        rr = test_client.get("/api/v1/decisions", headers=cat_headers, params=params)
        assert rr.status_code == 200, rr.text
        return {x["id"] for x in rr.json()}

    all_ids = ids({})
    assert {dec1_id, dec2_id} <= all_ids
    on_hold_rows = test_client.get(
        "/api/v1/decisions", headers=cat_headers, params={"decision_status": "ON_HOLD"}
    ).json()
    assert len(on_hold_rows) == 1
    assert on_hold_rows[0]["sku"] == "223600010"
    assert on_hold_rows[0]["category_code"] == "C4"
    assert on_hold_rows[0]["disclaimer"] == EX_01_DISCLAIMER
    assert ids({"decision_status": "ON_HOLD"}) == {dec1_id}
    assert ids({"decision_status": "REJECTED"}) == {dec2_id}
    mkt_ids = ids({"actor": "mkt_manager"})
    assert dec2_id in mkt_ids and dec1_id not in mkt_ids
    assert ids({"actor": "cat_manager"}) == {dec1_id}
    assert ids({"category_code": "C4"}) >= {dec1_id, dec2_id}
    assert ids({"product_id": "422217969"}) == {dec2_id}
    assert ids({"product_id": "116985"}) == {dec2_id}
    assert ids({"option_group": "NEEDS_DATA"}) == {dec2_id}
    assert ids({"objective": "PROMOTION_SELECTION"}) >= {dec1_id, dec2_id}
    assert ids({"objective": "PORTFOLIO_ANALYSIS"}) == set()
    assert ids({"run_id": RUN_ID}) >= {dec1_id, dec2_id}
    assert ids({"model_version": MODEL_VERSION}) >= {dec1_id, dec2_id}
    assert ids({"score_source": d2["score_source"]}) >= {dec2_id}
    assert ids({"decision_status": "ON_HOLD", "actor": "mkt_manager"}) == set()
    assert ids({"date_from": "2020-01-01", "date_to": "2099-12-31"}) >= {dec1_id, dec2_id}
    assert dec1_id not in ids({"date_from": "2099-01-01"})

    # Invalid date format → 400
    assert test_client.get("/api/v1/decisions", headers=cat_headers, params={"date_from": "not-a-date"}).status_code == 400

    # Detail with alternatives + evidence
    detail = test_client.get(f"/api/v1/decisions/{dec1_id}", headers=mkt_headers)
    assert detail.status_code == 200
    dd = detail.json()
    assert len(dd["alternatives"]) == 1
    alt0 = dd["alternatives"][0]
    assert alt0["rule_id"] == "R_044"
    assert alt0["option_group"] == "PRIORITY"
    assert alt0["match_status"] == "CANDIDATE"
    assert len(alt0["evidence"]) == 1
    assert test_client.get("/api/v1/decisions/999999", headers=cat_headers).status_code == 404

    # ADMIN can read history (F14 read-only) but not mutate
    assert test_client.get("/api/v1/decisions", headers=admin_headers).status_code == 200
    assert test_client.get(f"/api/v1/decisions/{dec1_id}", headers=admin_headers).status_code == 200
    assert test_client.get("/api/v1/decisions").status_code == 401


def test_decision_record_filter_shortlist_id(test_client, cat_headers, mkt_headers):
    sl = _create_shortlist(test_client, cat_headers, ["223600010"], "SL decision filter")
    for state, headers in [("SHARED",cat_headers),("IN_REVIEW",mkt_headers)]:
        sl = _status(test_client, headers, sl["id"], state, sl["version"]).json()
    r = _decision(
        test_client,
        cat_headers,
        product_id="223600010",
        expected_version=sl["version"], expected_item_version=0,
        expected_run_id=RUN_ID, expected_model_version=MODEL_VERSION, rationale="Tạm giữ để kiểm tra",
        shortlist_id=sl["id"],
        option_group="PRIORITY",
        decision_status="ON_HOLD",
        selected_rule_id="R_044",
    )
    assert r.status_code == 201, r.text
    dec_id = r.json()["id"]
    r = test_client.get(
        "/api/v1/decisions", headers=cat_headers, params={"shortlist_id": sl["id"]}
    )
    assert r.status_code == 200
    assert {x["id"] for x in r.json()} == {dec_id}
    # item status synced
    detail = test_client.get(f"/api/v1/shortlists/{sl['id']}", headers=cat_headers).json()
    assert detail["items"][0]["item_status"] == "ON_HOLD"
    assert detail["items"][0]["product_id"] == "11472"


# ── S12 export: UTF-8 BOM + EX-01 + RBAC ─────────────────────────────────────
def test_reports_export_csv_bom_ex01_filters_and_rbac(
    test_client, cat_headers, mkt_headers, admin_headers
):
    r = _decision(
        test_client,
        cat_headers,
        product_id="223600010",
        option_group="PRIORITY",
        decision_status="ON_HOLD",
        selected_rule_id="R_044",
        rationale="Xuất báo cáo thử",
    )
    assert r.status_code == 201, r.text

    for path in ("/api/v1/reports/decisions/export", "/api/v1/reports/decisions.csv"):
        resp = test_client.get(path, headers=cat_headers)
        assert resp.status_code == 200, resp.text
        assert resp.headers["content-type"].startswith("text/csv")
        assert "attachment" in resp.headers.get("content-disposition", "")
        assert resp.headers.get("x-ex-01-disclaimer") == "included"
        text = resp.content.decode("utf-8")
        assert text.startswith("\ufeff"), "CSV must start with UTF-8 BOM"
        assert EX_01_DISCLAIMER in text
        assert "EX-01" in text
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        header = rows[0]
        for col in ("Run_ID", "Model_Version", "Score_Source", "Product_ID", "SKU", "Option_Group", "Decision_Status"):
            assert col in header
        assert any("223600010" in r for r in rows)
        assert any("R_044" in r for r in rows)
        # Last non-empty line carries the disclaimer row
        footer = [r for r in rows if r and r[0] == "EX-01"]
        assert footer and footer[0][1] == EX_01_DISCLAIMER

    # MKT allowed; ADMIN forbidden; unauthenticated 401
    assert test_client.get("/api/v1/reports/decisions/export", headers=mkt_headers).status_code == 200
    assert test_client.get("/api/v1/reports/decisions.csv", headers=mkt_headers).status_code == 200
    assert test_client.get("/api/v1/reports/decisions/export", headers=admin_headers).status_code == 403
    assert test_client.get("/api/v1/reports/decisions.csv", headers=admin_headers).status_code == 403
    assert test_client.get("/api/v1/reports/decisions/export").status_code == 401

    # Filtered export only contains the matching product
    r = test_client.get(
        "/api/v1/reports/decisions/export",
        headers=cat_headers,
        params={"product_id": "422217969"},
    )
    assert r.status_code == 200
    txt = r.content.decode("utf-8")
    assert "422217969" not in txt  # no decision exists for this SKU in this test
    assert EX_01_DISCLAIMER in txt
    # Export with invalid date → 400
    assert test_client.get(
        "/api/v1/reports/decisions/export", headers=cat_headers, params={"date_from": "bad"}
    ).status_code == 400

    # Audit logs include export? Export itself is read-only; ensure decision audit exists
    with SessionLocal() as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.action == "DECISION_RECORDED")).all()
        assert len(logs) >= 1
