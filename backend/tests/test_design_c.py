import csv
from pathlib import Path
from types import SimpleNamespace

from app.services.constants import DISPLAY_NAMES
from app.services.sample_counts import sample_counts
from conftest import client, SEED_MKT_PASSWORD


def test_industries_follow_source():
    with (Path(__file__).resolve().parents[2] / "reference/data/category_map.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            assert DISPLAY_NAMES[row["Category_L1"]] == row["Category_L1_Name_VI"]


def test_mismatched_evidence_never_reused():
    assert sample_counts("DIFFERENT_RUN", [SimpleNamespace(rule_id="R_043")]) == {}


def test_promotion_comparison_uses_actual_counts():
    token = client.post("/api/v1/auth/login",json={"username":"mkt_manager","password":SEED_MKT_PASSWORD}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    products = client.get("/api/v1/products?category_code=C156&limit=2",headers=h).json()
    assert len(products)==2 and all(p["category_display_name"]=="Thực phẩm chức năng" for p in products)
    r = client.get("/api/v1/engine/evaluate/422217969",headers=h)
    assert r.status_code == 200
    result = r.json()
    assert result["sale_price_num"] == 240000 and result["market_price_num"] is None
    assert result["counts"] == dict(PRIORITY=9, NEEDS_DATA=8, REFERENCE_ONLY=6, BLOCKED=0)
    assert len(result["options"]) == 23
    assert all(o.get("seller_count") is not None for o in result["options"])
    rule = next(o for o in result["options"] if o["rule_id"] == "R_043")
    assert (rule["seller_count"],rule["sample_count"]) == (12,45)
    evidence = client.get("/api/v1/rules",headers=h).json()
    assert len(evidence) == 55 and all(row.get("sample_count",0)>0 for row in evidence)


def test_promotion_save_guard_and_business_csv():
    import io
    from uuid import uuid4
    token = client.post("/api/v1/auth/login", json={"username":"mkt_manager","password":SEED_MKT_PASSWORD}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    row = client.get("/api/v1/engine/evaluate/422217969", headers=h).json()
    body = {
        "product_id": row["product_id"], "expected_model_version": row["model_version"],
        "objective": "PROMOTION_SELECTION", "selected_rule_id": "R_043",
        "option_group": "PRIORITY", "decision_status": "ON_HOLD",
        "rationale": "Kiểm tra đối chiếu " + uuid4().hex, "note": "=1+1",
        "evidence_json": {"sample_count": 9999, "seller_count": 9999,
                          "rule": {"antecedents": "invalid"}, "market_price": None},
    }
    for stale in [{"expected_run_id": "other"}, {"expected_model_version": "other"},
                  {"option_group": "NEEDS_DATA", "expected_run_id": row["run_id"]}]:
        assert client.post("/api/v1/decisions", headers=h, json={**body, **stale}).status_code == 409
    saved = client.post("/api/v1/decisions", headers=h, json={**body, "expected_run_id": row["run_id"]})
    # POST /decisions declares HTTP_201_CREATED. Verify the created record too.
    assert saved.status_code == 201, saved.text
    assert saved.json()["id"] > 0 and saved.json()["decision_status"] == "ON_HOLD"
    export = client.get("/api/v1/reports/decisions/export?business=true&product_id=422217969", headers=h)
    assert export.status_code == 200
    rows = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
    entries = [x for x in rows if x["Lý do"] == body["rationale"]]
    assert len(entries) == 1 and "Evidence_JSON" not in entries[0]
    x = entries[0]
    assert x["Số sản phẩm bán chạy"] == "12" and x["Cỡ mẫu"] == "45"
    assert x["Tỷ lệ bán chạy"] == "26,67%" and x["Giá gốc (đ)"] == ""
    assert x["Hình thức khuyến mãi"] == "Tặng quà và thông báo ưu đãi" and x["Ghi chú"] == "'=1+1"
