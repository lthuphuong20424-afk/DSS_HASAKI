import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app

client = TestClient(app)


def _cat_pw() -> str:
    return settings.seed_cat_password


def _mkt_pw() -> str:
    return settings.seed_mkt_password


def _login(username: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_health_and_auth_required():
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_cp21_dashboard_real_kpis():
    tok = _login("cat_manager", _cat_pw())
    r = client.get("/api/v1/dashboard/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    d = r.json()
    assert d["total_skus"] == 6953
    assert d["in_stock"] == 5494
    assert d["out_of_stock"] == 1459
    assert d["best_sellers_q80"] == 1372
    assert d["priority_potential_skus"] == 1076
    assert d["apriori_rules"] == 55


def test_cp34_rbac_blocks_mkt_creating_shortlist():
    mkt_tok = _login("mkt_manager", _mkt_pw())
    r = client.post(
        "/api/v1/shortlists",
        headers={"Authorization": f"Bearer {mkt_tok}"},
        json={"title": "Test RBAC", "product_ids": []},
    )
    assert r.status_code == 403


def test_cp26_blocks_out_of_stock_in_shortlist():
    cat_tok = _login("cat_manager", _cat_pw())
    hdr = {"Authorization": f"Bearer {cat_tok}"}
    oos = client.get("/api/v1/products?stock_status=OUT_OF_STOCK&limit=1", headers=hdr).json()
    assert len(oos) == 1
    r = client.post(
        "/api/v1/shortlists",
        headers=hdr,
        json={"title": "Test CP-26", "product_ids": [oos[0]["product_id"]]},
    )
    assert r.status_code == 400
    assert "CP-26" in r.json()["detail"]


def test_flow_b_new_product_and_cp15_what_if():
    # 2026-12-26 RBAC remediation (người dùng phê duyệt): MKT chỉ View S09, CAT thực thi S09.
    # Cập nhật test baseline: MKT POST /inference/new-product -> 403; CAT -> 200.
    mkt_tok = _login("mkt_manager", _mkt_pw())
    mkt_hdr = {"Authorization": f"Bearer {mkt_tok}"}
    cat_tok = _login("cat_manager", _cat_pw())
    cat_hdr = {"Authorization": f"Bearer {cat_tok}"}
    body09 = {
        "product_name": "Test Sunscreen",
        "category_code": "C4",
        "sale_price_num": 165000,
        "market_price_num": 240000,
        "is_in_stock": True,
        "has_gift": True,
    }
    r_mkt_09 = client.post("/api/v1/inference/new-product", headers=mkt_hdr, json=body09)
    assert r_mkt_09.status_code == 403, r_mkt_09.text

    # S09 live inference — CAT
    r09 = client.post("/api/v1/inference/new-product", headers=cat_hdr, json=body09)
    assert r09.status_code == 200, r09.text
    assert r09.json()["similarity_level"] in ("LOW", "MEDIUM", "HIGH")

    # S10 CP-15 validation error stays at S10 — MKT
    bad = client.post(
        "/api/v1/inference/what-if",
        headers=mkt_hdr,
        json={"product_id": "102959", "sale_price_num": 300000, "market_price_num": 200000},
    )
    assert bad.status_code == 400
    assert "S10" in bad.json()["detail"]
