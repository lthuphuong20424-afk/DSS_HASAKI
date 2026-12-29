"""TG-07/TG-08: Admin S13 (users/audit/data versions/rollback), API alignment,
catalog/cluster/rule filters, export parity and OpenAPI contract."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from app.db.models import (
    AuditLog,
    CategoryVersionThreshold,
    DataRun,
    DecisionRecord,
    ModelArtifactVersion,
    Shortlist,
    User,
)
from app.db.session import SessionLocal
from app.services.constants import EX_01_DISCLAIMER

RUN_ID = "RUN_20261224_233851_HN_SITE_DEFAULT"
MODEL_VERSION = "V3.1.0"
ADMIN_ONLY_GET = [
    "/api/v1/admin/system-status",
    "/api/v1/admin/data-runs",
    "/api/v1/admin/users",
    "/api/v1/admin/audit-logs",
]


def _make_bundle(tmp_path: Path, run_id: str, *, include_model_file: bool = True) -> Path:
    root = tmp_path / f"bundle_{run_id}"
    data = root / "data"
    models = root / "models"
    data.mkdir(parents=True)
    models.mkdir(parents=True)
    manifest = {
        "Run_ID": run_id,
        "Schema_Version": "3.1",
        "Region": "HN_SITE_DEFAULT",
        "Started_At": "2026-12-25T10:00:00+07:00",
        "Ended_At": "2026-12-25T10:05:00+07:00",
    }
    (data / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    import csv
    import shutil
    from app.core.config import settings
    src = Path(settings.artifacts_path)
    shutil.copytree(src / "models", models, dirs_exist_ok=True)
    if not include_model_file:
        (models / "dt_model.joblib").unlink()
    for path in (src / "data").glob("*.csv"):
        if path.name == "3c_apriori_rules.csv":
            shutil.copyfile(path, data / path.name)
            continue
        with path.open(encoding="utf-8-sig", newline="") as inp, (data / path.name).open("w",encoding="utf8",newline="") as out:
            rows = csv.DictReader(inp)
            writer = csv.DictWriter(out,fieldnames=rows.fieldnames)
            writer.writeheader()
            for row in rows:
                if row["SKU"] in ("223600010","422217969"):
                    writer.writerow({**row,"Run_ID":run_id})
    return root


# ── Auth / OpenAPI / Health ──────────────────────────────────────────────────
def test_health_openapi_and_auth_basics(test_client, cat_headers):
    assert test_client.get("/health").json()["status"] == "ok"
    assert test_client.get("/docs").status_code == 200

    spec = test_client.get("/openapi.json").json()
    paths = spec["paths"]
    for path in (
        "/api/v1/auth/login",
        "/api/v1/auth/me",
        "/api/v1/dashboard/summary",
        "/api/v1/products",
        "/api/v1/products/{product_id}",
        "/api/v1/clusters/summary",
        "/api/v1/clusters/detail",
        "/api/v1/rules",
        "/api/v1/engine/evaluate/{product_id}",
        "/api/v1/shortlists",
        "/api/v1/shortlists/{shortlist_id}",
        "/api/v1/shortlists/{shortlist_id}/items",
        "/api/v1/shortlists/{shortlist_id}/items/{product_id}",
        "/api/v1/shortlists/{shortlist_id}/comments",
        "/api/v1/shortlists/{shortlist_id}/status",
        "/api/v1/decisions",
        "/api/v1/decisions/{decision_id}",
        "/api/v1/reports/decisions/export",
        "/api/v1/inference/new-product",
        "/api/v1/inference/what-if",
        "/api/v1/admin/system-status",
        "/api/v1/admin/data-runs",
        "/api/v1/admin/data-versions/import",
        "/api/v1/admin/users",
        "/api/v1/admin/users/{user_id}",
        "/api/v1/admin/users/{user_id}/toggle-active",
        "/api/v1/admin/audit-logs",
    ):
        assert path in paths, path

    assert test_client.post(
        "/api/v1/auth/login", json={"username": "cat_manager", "password": "wrong"}
    ).status_code == 401
    assert test_client.get("/api/v1/auth/me").status_code == 401
    assert test_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    ).status_code == 401
    me = test_client.get("/api/v1/auth/me", headers=cat_headers)
    assert me.status_code == 200
    assert me.json()["username"] == "cat_manager"
    assert me.json()["role"] == "CATEGORY_MANAGER"


# ── S04 clusters & S02/S03 catalog / rules filters ───────────────────────────
def test_clusters_summary_and_detail_are_identical(test_client, cat_headers):
    summary = test_client.get("/api/v1/clusters/summary", headers=cat_headers)
    detail = test_client.get("/api/v1/clusters/detail", headers=cat_headers)
    assert summary.status_code == 200 and detail.status_code == 200
    s, d = summary.json(), detail.json()
    assert s == d
    assert s["disclaimer"] == EX_01_DISCLAIMER
    assert s["tier1_count"] == 5
    assert s["tier2_count"] == 14
    assert len(s["tier1"]) == 5
    assert len(s["tier2"]) == 14
    assert sum(t["total"] for t in s["tier1"]) == 6953
    t1 = {t["cluster_t1"]: t for t in s["tier1"]}
    assert t1[3]["note"] and "CP-04" in t1[3]["note"]
    assert s["small_sample_badges"] == [
        "Cảnh báo mẫu nhỏ trên tập TEST (C156: n=13)",
        "Cảnh báo mẫu nhỏ trên tập TEST (C103: n=29)",
    ]
    cats = {c["category_code"]: c for c in s["categories"]}
    assert len(cats) == 7
    assert cats["C156"]["test_count"] == 13 and cats["C156"]["small_sample_warning"] is True
    assert cats["C103"]["test_count"] == 29 and cats["C103"]["small_sample_warning"] is True
    assert cats["C12"]["test_count"] == 161 and cats["C12"]["small_sample_warning"] is False
    assert cats["C4"]["test_count"] == 592
    assert cats["C4"]["q80_threshold"] == 35.6
    assert sum(c["test_count"] for c in s["categories"]) == 1397
    assert test_client.get("/api/v1/clusters/summary").status_code == 401

    legacy = test_client.get("/api/v1/clusters", headers=cat_headers)
    assert legacy.status_code == 200 and len(legacy.json()) == 5


def test_products_catalog_filters_and_detail(test_client, cat_headers, admin_headers):
    c156 = test_client.get(
        "/api/v1/products", headers=cat_headers, params={"category_code": "C156", "limit": 200}
    )
    assert c156.status_code == 200
    rows = c156.json()
    assert len(rows) == 60
    assert all(p["category_code"] == "C156" and p["category_name"] == "Phụ kiện làm đẹp" for p in rows)

    bs = test_client.get(
        "/api/v1/products", headers=cat_headers, params={"is_best_seller": True, "limit": 5}
    ).json()
    assert len(bs) == 5 and all(p["is_best_seller_q80"] is True for p in bs)

    non_bs = test_client.get(
        "/api/v1/products", headers=cat_headers, params={"is_best_seller": False, "limit": 5}
    ).json()
    assert len(non_bs) == 5 and all(p["is_best_seller_q80"] is False for p in non_bs)

    pot = test_client.get(
        "/api/v1/products", headers=cat_headers, params={"only_priority_potential": True, "limit": 200}
    ).json()
    assert len(pot) == 200
    assert all(
        p["stock_status"] == "IN_STOCK"
        and p["is_best_seller_q80"] is False
        and p["similarity_level"] == "HIGH"
        for p in pot
    )

    high = test_client.get(
        "/api/v1/products", headers=cat_headers, params={"similarity_level": "HIGH", "limit": 10}
    ).json()
    assert len(high) == 10 and all(p["similarity_level"] == "HIGH" for p in high)

    q = test_client.get("/api/v1/products", headers=cat_headers, params={"q": "223600010"}).json()
    assert len(q) == 1 and q[0]["sku"] == "223600010" and q[0]["product_id"] == "11472"

    page = test_client.get("/api/v1/products", headers=cat_headers, params={"limit": 5, "offset": 2}).json()
    full = test_client.get("/api/v1/products", headers=cat_headers, params={"limit": 7}).json()
    assert [p["product_id"] for p in page] == [p["product_id"] for p in full[2:]]

    assert test_client.get("/api/v1/products").status_code == 401
    assert test_client.get("/api/v1/products/does-not-exist", headers=cat_headers).status_code == 404

    # S03 detail: product_id / SKU resolution + q80 threshold from category_version_thresholds
    r = test_client.get("/api/v1/products/223600010", headers=cat_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["product_id"] == "11472" and d["sku"] == "223600010"
    assert d["category_code"] == "C4" and d["category_name"] == "Chăm sóc da mặt"
    assert d["q80_threshold"] == 35.6
    assert d["run_id"] == RUN_ID and d["model_version"] == MODEL_VERSION
    assert d["small_sample_warning"] is False
    assert d["snapshot"]["stock_status"] == "IN_STOCK"
    assert d["snapshot"]["sale_price_num"] == 154000.0
    assert d["snapshot"]["market_price_num"] == 225000.0
    assert d["snapshot"]["is_best_seller_q80"] is False
    assert d["prediction"]["similarity_score_oof"] == 0.6111
    assert d["prediction"]["similarity_level"] == "HIGH"
    assert d["prediction"]["score_source"] == d["prediction"]["eval_source"]
    assert d["group_order"] == ["BLOCKED", "REFERENCE_ONLY", "NEEDS_DATA", "PRIORITY"]
    assert d["group_labels"]["PRIORITY"] == "Ưu tiên xem xét"
    assert d["counts"]["PRIORITY"] == len(d["option_groups"]["PRIORITY"])
    assert d["options"] and len(d["options"]) == sum(d["counts"].values())
    assert d["disclaimer"] == EX_01_DISCLAIMER

    # Small sample category gets warning + own threshold
    small_row = rows[0]
    sd = test_client.get(f"/api/v1/products/{small_row['product_id']}", headers=cat_headers).json()
    assert sd["small_sample_warning"] is True
    assert sd["q80_threshold"] == 14.6
    assert sd["disclaimer"] == EX_01_DISCLAIMER


def test_rules_endpoint_filters_and_rbac(test_client, cat_headers, admin_headers):
    all_rules = test_client.get("/api/v1/rules", headers=cat_headers)
    assert all_rules.status_code == 200
    rules = all_rules.json()
    assert len(rules) == 55
    assert {r["scope"] for r in rules} == {
        "ALL_TRAIN", "CAT_C4", "CAT_C23", "CAT_C96", "CAT_C12", "CAT_C103", "CAT_C2049", "CAT_C156"
    }

    c4 = test_client.get("/api/v1/rules", headers=cat_headers, params={"category_code": "C4"}).json()
    assert len(c4) == 23
    assert {r["scope"] for r in c4} == {"ALL_TRAIN", "CAT_C4"}

    cat_c4 = test_client.get("/api/v1/rules", headers=cat_headers, params={"scope": "CAT_C4"}).json()
    assert len(cat_c4) == 11 and all(r["scope"] == "CAT_C4" for r in cat_c4)

    all_train = test_client.get("/api/v1/rules", headers=cat_headers, params={"scope": "ALL_TRAIN"}).json()
    assert len(all_train) == 12 and all(r["scope"] == "ALL_TRAIN" for r in all_train)

    expl = test_client.get(
        "/api/v1/rules", headers=cat_headers, params={"rule_tier": "EXPLORATORY"}
    ).json()
    assert len(expl) == 13 and all(r["rule_tier"] == "EXPLORATORY" for r in expl)

    flip = test_client.get(
        "/api/v1/rules",
        headers=cat_headers,
        params={"test_validation_status": "DIRECTION_FLIP_ON_TEST"},
    ).json()
    assert len(flip) == 9
    assert all(r["test_stability"] == "DIRECTION_FLIP_ON_TEST" for r in flip)

    both = test_client.get(
        "/api/v1/rules",
        headers=cat_headers,
        params={"rule_tier": "EXPLORATORY", "test_validation_status": "DIRECTION_FLIP_ON_TEST"},
    ).json()
    assert all(
        r["rule_tier"] == "EXPLORATORY" and r["test_validation_status"] == "DIRECTION_FLIP_ON_TEST"
        for r in both
    )

    found = test_client.get("/api/v1/rules", headers=cat_headers, params={"q": "R_044"}).json()
    assert len(found) == 1
    r044 = found[0]
    assert r044["scope"] == "CAT_C4" and r044["category_code"] == "C4"
    assert r044["rule_quality"] == r044["rule_tier"] == "MAIN_RULE"
    assert r044["test_stability"] == "STABLE_ON_TEST"
    assert r044["lift"] == 1.6814 and r044["confidence"] == 0.377

    assert test_client.get("/api/v1/rules", headers=admin_headers).status_code == 403
    assert test_client.get("/api/v1/rules").status_code == 401


def test_engine_evaluate_rbac_and_unknown_sku(test_client, cat_headers, mkt_headers, admin_headers):
    assert test_client.get("/api/v1/engine/evaluate/223600010", headers=cat_headers).status_code == 200
    assert test_client.get("/api/v1/engine/evaluate/223600010", headers=mkt_headers).status_code == 200
    assert test_client.get("/api/v1/engine/evaluate/223600010", headers=admin_headers).status_code == 403
    assert test_client.get("/api/v1/engine/evaluate/223600010").status_code == 401
    assert test_client.get("/api/v1/engine/evaluate/000000000", headers=cat_headers).status_code == 404


# ── S13: RBAC & system status ────────────────────────────────────────────────
def test_admin_endpoints_forbidden_for_non_admin(test_client, cat_headers, mkt_headers):
    for path in ADMIN_ONLY_GET:
        assert test_client.get(path, headers=cat_headers).status_code == 403, path
        assert test_client.get(path, headers=mkt_headers).status_code == 403, path
        assert test_client.get(path).status_code == 401, path
    for headers in (cat_headers, mkt_headers):
        assert test_client.post(
            "/api/v1/admin/users",
            headers=headers,
            json={"username": "x_user", "full_name": "X", "role": "CATEGORY_MANAGER", "password": "Secret@123"},
        ).status_code == 403
        assert test_client.patch("/api/v1/admin/users/1/toggle-active", headers=headers).status_code == 403
        assert test_client.patch("/api/v1/admin/users/1/toggle", headers=headers).status_code == 403
        assert test_client.patch("/api/v1/admin/users/1", headers=headers, json={"full_name": "X"}).status_code == 403
        assert test_client.delete("/api/v1/admin/users/1", headers=headers).status_code == 403
        assert test_client.post(
            "/api/v1/admin/data-versions/import", headers=headers, json={"action": "validate"}
        ).status_code == 403


def test_admin_system_status_and_data_runs(test_client, admin_headers):
    r = test_client.get("/api/v1/admin/system-status", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["active_run_id"] == RUN_ID
    assert d["model_status"] == "READY"
    assert d["flow_b_ready"] is True
    assert d["flow_b_reason"] is None
    assert d["thresholds"] == {"p50": 0.1935, "p75": 0.3617}
    assert d["disclaimer"] == EX_01_DISCLAIMER
    assert ".joblib" in d["security_note"]
    assert "model_metrics" in d
    runs = {x["run_id"]: x for x in d["runs"]}
    assert RUN_ID in runs and runs[RUN_ID]["status"] == "ACTIVE"
    assert runs[RUN_ID]["region"] == "HN_SITE_DEFAULT"
    models = {m["model_version"]: m for m in d["models"]}
    assert MODEL_VERSION in models
    m = models[MODEL_VERSION]
    assert m["status"] == "READY" and m["is_ready"] is True
    assert m["similarity_p50"] == 0.1935 and m["similarity_p75"] == 0.3617
    assert m["checksum_sha256"] and len(m["checksum_sha256"]) == 64

    dr = test_client.get("/api/v1/admin/data-runs", headers=admin_headers)
    assert dr.status_code == 200
    dd = dr.json()
    assert dd["active_run_id"] == RUN_ID
    assert dd["runs"] == dd["data_runs"]
    assert any(x["run_id"] == RUN_ID and x["status"] == "ACTIVE" for x in dd["data_runs"])
    assert dd["disclaimer"] == EX_01_DISCLAIMER


# ── S13: user lifecycle ──────────────────────────────────────────────────────
def test_admin_users_crud_toggle_and_audit(test_client, admin_headers):
    listed = test_client.get("/api/v1/admin/users", headers=admin_headers)
    assert listed.status_code == 200
    base_users = {u["username"]: u for u in listed.json()}
    assert {"cat_manager", "mkt_manager", "admin"} <= set(base_users)
    assert all("password_hash" not in u for u in listed.json())

    bad_role = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"username": "bad_role_u", "full_name": "Bad", "role": "SUPERUSER", "password": "Secret@123"},
    )
    assert bad_role.status_code == 400

    created = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "username": "new_cat_s13",
            "full_name": "New CAT S13",
            "role": "CATEGORY_MANAGER",
            "password": "NewCat@123",
        },
    )
    assert created.status_code == 201, created.text
    u = created.json()
    uid = u["id"]
    assert u["username"] == "new_cat_s13" and u["role"] == "CATEGORY_MANAGER" and u["is_active"] is True

    dup = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"username": "new_cat_s13", "full_name": "Dup", "role": "CATEGORY_MANAGER", "password": "NewCat@123"},
    )
    assert dup.status_code == 409

    tok = test_client.post(
        "/api/v1/auth/login", json={"username": "new_cat_s13", "password": "NewCat@123"}
    ).json()["access_token"]
    me = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["full_name"] == "New CAT S13" and me["role"] == "CATEGORY_MANAGER"

    # Update full_name / role / password
    upd = test_client.patch(
        f"/api/v1/admin/users/{uid}",
        headers=admin_headers,
        json={"full_name": "Renamed MKT", "role": "MARKETING_MANAGER", "password": "NewPass@123"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["full_name"] == "Renamed MKT" and upd.json()["role"] == "MARKETING_MANAGER"
    assert test_client.post(
        "/api/v1/auth/login", json={"username": "new_cat_s13", "password": "NewCat@123"}
    ).status_code == 401
    tok2 = test_client.post(
        "/api/v1/auth/login", json={"username": "new_cat_s13", "password": "NewPass@123"}
    ).json()["access_token"]
    me2 = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok2}"}).json()
    assert me2["role"] == "MARKETING_MANAGER"
    assert test_client.patch(
        f"/api/v1/admin/users/{uid}", headers=admin_headers, json={"full_name": "   "}
    ).status_code == 400
    assert test_client.patch(
        f"/api/v1/admin/users/{uid}", headers=admin_headers, json={"role": "ROOT"}
    ).status_code == 400
    assert test_client.patch(
        "/api/v1/admin/users/999999", headers=admin_headers, json={"full_name": "X"}
    ).status_code == 404

    # Toggle active blocks login; legacy /toggle alias still works
    t1 = test_client.patch(f"/api/v1/admin/users/{uid}/toggle-active", headers=admin_headers)
    assert t1.status_code == 200 and t1.json()["is_active"] is False
    blocked = test_client.post(
        "/api/v1/auth/login", json={"username": "new_cat_s13", "password": "NewPass@123"}
    )
    assert blocked.status_code == 401 and "khóa" in blocked.json()["detail"]
    t2 = test_client.patch(f"/api/v1/admin/users/{uid}/toggle", headers=admin_headers)
    assert t2.status_code == 200 and t2.json()["is_active"] is True
    assert test_client.post(
        "/api/v1/auth/login", json={"username": "new_cat_s13", "password": "NewPass@123"}
    ).status_code == 200

    # Self-protection: cannot lock/delete/demote the current admin
    admin_id = base_users["admin"]["id"]
    assert test_client.patch(
        f"/api/v1/admin/users/{admin_id}/toggle-active", headers=admin_headers
    ).status_code == 400
    assert test_client.patch(
        f"/api/v1/admin/users/{admin_id}", headers=admin_headers, json={"is_active": False}
    ).status_code == 400
    assert test_client.patch(
        f"/api/v1/admin/users/{admin_id}", headers=admin_headers, json={"role": "CATEGORY_MANAGER"}
    ).status_code == 400
    assert test_client.delete(f"/api/v1/admin/users/{admin_id}", headers=admin_headers).status_code == 400
    assert test_client.delete("/api/v1/admin/users/999999", headers=admin_headers).status_code == 404

    # Users list reflects the updated user
    after = {x["username"]: x for x in test_client.get("/api/v1/admin/users", headers=admin_headers).json()}
    assert after["new_cat_s13"]["role"] == "MARKETING_MANAGER"
    assert after["new_cat_s13"]["full_name"] == "Renamed MKT"

    # Audit logs: create + updates + toggles
    logs = test_client.get(
        "/api/v1/admin/audit-logs",
        headers=admin_headers,
        params={"action": "USER_", "actor": "admin", "limit": 50},
    )
    assert logs.status_code == 200
    rows = logs.json()
    actions = {l["action"] for l in rows}
    assert {"USER_CREATED", "USER_UPDATED", "USER_TOGGLED"} <= actions
    created_log = [l for l in rows if l["action"] == "USER_CREATED" and l["entity_id"] == str(uid)]
    assert len(created_log) == 1 and created_log[0]["actor"] == "admin"
    assert created_log[0]["detail_json"]["username"] == "new_cat_s13"
    assert len(test_client.get("/api/v1/admin/audit-logs", headers=admin_headers, params={"limit": 1}).json()) <= 1
    assert test_client.get(
        "/api/v1/admin/audit-logs", headers=admin_headers, params={"actor": "no-such-actor"}
    ).json() == []
    assert test_client.get(
        "/api/v1/admin/audit-logs", headers=admin_headers, params={"limit": 0}
    ).status_code == 422


def test_admin_delete_user_hard_vs_soft_delete_preserves_history(test_client, admin_headers):
    # 1) Unreferenced user → hard delete
    r = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"username": "temp_hard", "full_name": "Temp Hard", "role": "CATEGORY_MANAGER", "password": "Temp@123"},
    )
    assert r.status_code == 201
    hid = r.json()["id"]
    d = test_client.delete(f"/api/v1/admin/users/{hid}", headers=admin_headers)
    assert d.status_code == 200
    assert d.json() == {"ok": True, "id": hid, "deleted": True}
    with SessionLocal() as db:
        assert db.get(User, hid) is None

    # 2) Referenced user (owns a shortlist) → soft deactivate, history intact
    r = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"username": "temp_soft", "full_name": "Temp Soft", "role": "CATEGORY_MANAGER", "password": "Temp@123"},
    )
    assert r.status_code == 201
    sid = r.json()["id"]
    tok = test_client.post(
        "/api/v1/auth/login", json={"username": "temp_soft", "password": "Temp@123"}
    ).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    sl = test_client.post(
        "/api/v1/shortlists", headers=hdr, json={"title": "Owned by temp_soft", "product_ids": ["223600010"]}
    )
    assert sl.status_code == 201
    sl_id = sl.json()["id"]

    d = test_client.delete(f"/api/v1/admin/users/{sid}", headers=admin_headers)
    assert d.status_code == 200, d.text
    assert d.json() == {"ok": True, "id": sid, "soft_deleted": True, "is_active": False}
    with SessionLocal() as db:
        user = db.get(User, sid)
        assert user is not None and user.is_active is False
        shortlist = db.get(Shortlist, sl_id)
        assert shortlist is not None and shortlist.created_by_id == sid
        log = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "USER_DEACTIVATED_FOR_HISTORY", AuditLog.entity_id == str(sid)
            )
        )
        assert log is not None and log.detail_json["references"] >= 1
    assert test_client.post(
        "/api/v1/auth/login", json={"username": "temp_soft", "password": "Temp@123"}
    ).status_code == 401


# ── S13: data version staging / validation / atomic activation / rollback ────
def _seed_shortlist_and_decision(test_client, cat_headers, mkt_headers):
    """Create history rows owned by this test so assertions never rely on prior DB state."""
    sl_resp = test_client.post(
        "/api/v1/shortlists",
        headers=cat_headers,
        json={"title": "Historical baseline for rollback", "product_ids": ["223600010"]},
    )
    assert sl_resp.status_code == 201, sl_resp.text
    sl_id = sl_resp.json()["id"]
    assert sl_resp.json()["run_id"] == RUN_ID

    version = sl_resp.json()["version"]
    for state, headers in [("SHARED",cat_headers),("IN_REVIEW",mkt_headers)]:
        step = test_client.patch(f"/api/v1/shortlists/{sl_id}/status", headers=headers,
            json={"new_status":state, "expected_version":version})
        assert step.status_code == 200, step.text
        version = step.json()["version"]
    dec_resp = test_client.post(
        "/api/v1/decisions",
        headers=cat_headers,
        json={
            "product_id": "223600010",
            "shortlist_id": sl_id, "expected_version":version, "expected_item_version":0,
            "expected_run_id":RUN_ID, "expected_model_version":MODEL_VERSION,
            "objective": "PROMOTION_SELECTION",
            "option_group": "PRIORITY",
            "decision_status": "SELECTED",
            "selected_rule_id": "R_044",
            "rationale": "Baseline history for data-version rollback immutability test",
        },
    )
    assert dec_resp.status_code == 201, dec_resp.text
    dec_id = dec_resp.json()["id"]
    return sl_id, dec_id


def test_data_version_stage_validate_rollback_without_changing_history(
    test_client, admin_headers, cat_headers, mkt_headers, tmp_path
):
    sl_id, dec_id = _seed_shortlist_and_decision(test_client, cat_headers, mkt_headers)
    new_run = "RUN_TEST_STAGE_0001"
    bundle = _make_bundle(tmp_path, new_run)

    # stage/validate only → ACTIVE stays the baseline run
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "validate", "artifacts_dir": str(bundle)},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["action"] == "validate"
    assert d["run_id"] == new_run and d["status"] == "VALIDATED"
    assert d["active_run_id"] == RUN_ID and d["previous_active_run_id"] == RUN_ID

    with SessionLocal() as db:
        assert db.get(DataRun, new_run).status == "VALIDATED"
        assert db.get(DataRun, RUN_ID).status == "ACTIVE"
    assert test_client.get("/api/v1/admin/system-status", headers=admin_headers).json()[
        "active_run_id"
    ] == RUN_ID

    # stage action + activate=false also stage only (no swap)
    r2 = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "stage", "activate": False, "artifacts_dir": str(bundle)},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["status"] == "VALIDATED" and r2.json()["active_run_id"] == RUN_ID

    # rollback to the validated run → archive baseline, activate new run
    rb = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "rollback", "run_id": new_run},
    )
    assert rb.status_code == 200, rb.text
    rbd = rb.json()
    assert rbd["ok"] is True and rbd["run_id"] == new_run and rbd["status"] == "ACTIVE"
    assert rbd["previous_active_run_id"] == RUN_ID and rbd["active_run_id"] == new_run
    with SessionLocal() as db:
        assert db.get(DataRun, new_run).status == "ACTIVE"
        assert db.get(DataRun, RUN_ID).status == "ARCHIVED"

    # rollback back to baseline run; historical decisions/shortlists keep old Run_ID
    rb2 = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "rollback", "run_id": RUN_ID},
    )
    assert rb2.status_code == 200, rb2.text
    assert rb2.json()["previous_active_run_id"] == new_run
    assert rb2.json()["active_run_id"] == RUN_ID
    with SessionLocal() as db:
        assert db.get(DataRun, RUN_ID).status == "ACTIVE"
        assert db.get(DataRun, new_run).status == "ARCHIVED"
        # baseline history rows untouched by rollback
        assert db.get(Shortlist, sl_id).run_id == RUN_ID
        assert db.get(DecisionRecord, dec_id).run_id == RUN_ID
        assert db.get(DecisionRecord, dec_id).model_version == MODEL_VERSION

    # rollback error paths
    assert test_client.post(
        "/api/v1/admin/data-versions/import", headers=admin_headers, json={"action": "rollback"}
    ).status_code == 400
    assert test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "rollback", "run_id": "RUN_DOES_NOT_EXIST"},
    ).status_code == 404


def test_data_version_atomic_import_activates_new_run(
    test_client, admin_headers, cat_headers, mkt_headers, tmp_path
):
    sl_id, dec_id = _seed_shortlist_and_decision(test_client, cat_headers, mkt_headers)
    new_run = "RUN_TEST_IMPORT_0002"
    bundle = _make_bundle(tmp_path, new_run)
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "import", "artifacts_dir": str(bundle)},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["status"] == "ACTIVE"
    assert d["run_id"] == new_run and d["model_version"] == MODEL_VERSION
    assert d["active_run_id"] == new_run and d["previous_active_run_id"] == RUN_ID
    assert "CP-34" in d["message"]

    with SessionLocal() as db:
        assert db.get(DataRun, new_run).status == "ACTIVE"
        assert db.get(DataRun, RUN_ID).status == "ARCHIVED"
        th = db.scalar(
            select(CategoryVersionThreshold).where(
                CategoryVersionThreshold.run_id == new_run,
                CategoryVersionThreshold.model_version == MODEL_VERSION,
                CategoryVersionThreshold.category_code == "C4",
            )
        )
        assert th is not None and th.q80_threshold == 35.6
        acts = set(
            db.scalars(
                select(AuditLog.action).where(AuditLog.entity_id == new_run)
            ).all()
        )
        assert {"DATA_VERSION_STAGED", "DATA_VERSION_VALIDATED", "DATA_VERSION_ACTIVATED"} <= acts
        # historical records keep old Run_ID (no cascade)
        assert db.get(Shortlist, sl_id).run_id == RUN_ID
        assert db.get(DecisionRecord, dec_id).run_id == RUN_ID
    status = test_client.get("/api/v1/admin/system-status", headers=admin_headers).json()
    assert status["active_run_id"] == new_run


def test_data_version_import_rejects_mismatch_checksum_and_missing_model(
    test_client, admin_headers, tmp_path
):
    # 1) Request run_id differs from manifest Run_ID
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "validate", "run_id": "RUN_WRONG_REQUEST"},
    )
    assert r.status_code == 400
    assert "Run_ID lệch" in r.json()["detail"]
    assert "giữ nguyên bản ACTIVE" in r.json()["detail"]

    # 2) Body manifest differs from bundle manifest.json
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "validate", "manifest": {"Run_ID": "RUN_FAKE_BODY"}},
    )
    assert r.status_code == 400
    assert "Run_ID lệch" in r.json()["detail"]

    # 3) Model_Version mismatch
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "validate", "model_version": "V9.9.9"},
    )
    assert r.status_code == 400
    assert "Model_Version lệch" in r.json()["detail"]

    # 4) Checksum mismatch
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "validate", "files": {"manifest.json": "0" * 64}},
    )
    assert r.status_code == 400
    assert "Checksum SHA-256 lệch" in r.json()["detail"]

    # 5) Missing model artifact → FAILED DataRun recorded, no activation
    broken_run = "RUN_TEST_BROKEN_0003"
    broken = _make_bundle(tmp_path, broken_run, include_model_file=False)
    r = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "import", "artifacts_dir": str(broken)},
    )
    assert r.status_code == 400
    assert "dt_model.joblib" in r.json()["detail"]
    with SessionLocal() as db:
        failed = db.get(DataRun, broken_run)
        assert failed is not None and failed.status == "FAILED"
        assert failed.manifest_json["validation_errors"]
        assert db.get(DataRun, RUN_ID).status == "ACTIVE"
        log = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "DATA_VERSION_IMPORT_FAILED", AuditLog.entity_id == broken_run
            )
        )
        assert log is not None
    assert test_client.get("/api/v1/admin/system-status", headers=admin_headers).json()[
        "active_run_id"
    ] == RUN_ID

    # 6) FAILED run cannot be rolled back
    assert test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "rollback", "run_id": broken_run},
    ).status_code == 400

    # 7) Rolling back to the already ACTIVE run is a safe no-op
    noop = test_client.post(
        "/api/v1/admin/data-versions/import",
        headers=admin_headers,
        json={"action": "rollback", "run_id": RUN_ID},
    )
    assert noop.status_code == 200
    assert noop.json()["status"] == "ACTIVE" and noop.json()["active_run_id"] == RUN_ID
