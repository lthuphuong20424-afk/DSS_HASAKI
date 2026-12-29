"""V1.2.1. Use only the isolated PostgreSQL test database from conftest."""
import csv
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from app.db.models import DataRun, DecisionRecord, SKUPrediction, Shortlist
from app.db.session import SessionLocal
from test_admin_api import _make_bundle, RUN_ID, MODEL_VERSION

API = "/api/v1/"
SL = API + "shortlists"
DEC = API + "decisions"
IMP = API + "admin/data-versions/import"
SENKA, TORRIDEN = "223600010", "422217969"
LIVE = API + "inference/new-product"
SIM = API + "inference/what-if"
NEW = dict(product_name="Kem dưỡng thử nghiệm 50 ml", category_code="C4", sale_price_num=180000,
           market_price_num=250000, is_in_stock=True, has_gift=True, is_combo_pack=False)


def ok(r):
    assert r.status_code in (200, 201), r.text[:500]
    return r.json()


def step(c, h, sl, name, **extra):
    return c.patch(f"{SL}/{sl['id']}/status", headers=h, json=dict(new_status=name,
                    expected_version=sl["version"], **extra))


def start(c, cat, mkt, products=(SENKA,)):
    sl = ok(c.post(SL, headers=cat, json=dict(title="UAT", product_ids=products)))
    sl = ok(step(c, cat, sl, "SHARED"))
    return ok(step(c, mkt, sl, "IN_REVIEW"))


def base(**changes):
    body = dict(product_id=SENKA, option_group="PRIORITY", decision_status="SELECTED",
        selected_rule_id="R_044", expected_run_id=RUN_ID, expected_model_version=MODEL_VERSION,
        rationale="Đối chiếu ngân sách")
    return {**body, **changes}


def evaluate(c,h,sku,**query):
    return ok(c.get(API+"engine/evaluate/"+sku, headers=h, params={"view":"promotion", **query}))


def test_empty_and_out_of_stock(test_client, cat_headers):
    c,h = test_client,cat_headers
    sl = ok(c.post(SL,headers=h,json={"title":"Kiểm tra"}))
    assert step(c,h,sl,"SHARED").status_code == 400
    assert ok(c.get(f"{SL}/{sl['id']}",headers=h))["allowed_next"] == []
    assert c.post(f"{SL}/{sl['id']}/items",headers=h,json=dict(product_id="422447916")).status_code==400
    with SessionLocal() as db:
        old = db.get(Shortlist,sl["id"])
        old.status = "SHARED"
        db.commit()
    assert ok(step(c,h,sl,"DRAFT"))["status"]=="DRAFT"


def test_assign_visible_only_to_receiver(test_client, cat_headers, mkt_headers, admin_headers):
    c = test_client
    original = ok(c.get(API+"marketing-assignees",headers=cat_headers))[0]["id"]
    login = dict(username="uat_second_marketing", password="Temporary-QA-240!")
    ok(c.post(API+"admin/users",headers=admin_headers,json={**login,"full_name":"Reviewer","role":"MARKETING_MANAGER"}))
    second = {"Authorization":"Bearer "+ok(c.post(API+"auth/login",json=login))["access_token"]}
    sl = ok(c.post(SL,headers=cat_headers,json=dict(title="Giao việc",product_ids=[SENKA])))
    assert step(c,cat_headers,sl,"SHARED").status_code == 400
    sl = ok(step(c,cat_headers,sl,"SHARED",assignee_id=original))
    assert c.get(f"{SL}/{sl['id']}",headers=mkt_headers).status_code == 200
    assert sl["id"] not in {x["id"] for x in ok(c.get(SL,headers=second))}
    assert c.get(f"{SL}/{sl['id']}",headers=second).status_code == 403
    assert step(c,second,sl,"IN_REVIEW").status_code==403
    assert c.get(API+"engine/evaluate/"+SENKA,params={"shortlist_id":sl["id"]},headers=second).status_code==403


def test_two_questions_partial_reply_and_new_round(test_client,cat_headers,mkt_headers):
    c,cat,mkt = test_client,cat_headers,mkt_headers
    sl=start(c,cat,mkt,[SENKA,TORRIDEN])
    path=f"{SL}/{sl['id']}/comments"
    def comment(h,sku,kind,text="Làm rõ giá"):
        return c.post(path,headers=h,json=dict(product_id=sku,kind=kind,body=text,expected_version=sl["version"]))
    assert step(c,mkt,sl,"NEEDS_INFO").status_code==400
    assert comment(mkt,None,"QUESTION").status_code==400
    assert comment(mkt,SENKA,"QUESTION","   ").status_code==400
    ok(comment(mkt,SENKA,"QUESTION"))
    ok(comment(mkt,TORRIDEN,"QUESTION"))
    assert comment(mkt,SENKA,"QUESTION").status_code==400
    assert c.post(DEC,headers=mkt,json=base(shortlist_id=sl["id"],expected_version=sl["version"],
                                           expected_item_version=0)).status_code==400
    sl=ok(step(c,mkt,sl,"NEEDS_INFO"))
    ok(comment(cat,None,"COMMENT"))
    ok(comment(cat,SENKA,"REPLY"))
    assert step(c,cat,sl,"IN_REVIEW").status_code==400
    ok(comment(cat,TORRIDEN,"REPLY"))
    sl=ok(step(c,cat,sl,"IN_REVIEW"))
    assert step(c,mkt,sl,"NEEDS_INFO").status_code==400
    ok(comment(mkt,TORRIDEN,"QUESTION"))
    sl=ok(step(c,mkt,sl,"NEEDS_INFO"))
    assert step(c,cat,sl,"IN_REVIEW").status_code==400


def test_simultaneous_decision_and_closed_lock(test_client,cat_headers,mkt_headers):
    c,h = test_client,mkt_headers
    sl=start(c,cat_headers,h)
    body=base(shortlist_id=sl["id"],expected_version=sl["version"],expected_item_version=0)
    sync = Barrier(2)
    def save(_):
        sync.wait(timeout=12)
        return c.post(DEC,headers=h,json=body).status_code
    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(save, range(2))) == [201,409]
    assert step(c,h,sl,"COMPLETED").status_code == 409
    detail=ok(c.get(f"{SL}/{sl['id']}",headers=h))
    assert detail["version"]==sl["version"]+1 and detail["items"][0]["decision_version"]==1
    closed=ok(step(c,h,detail,"COMPLETED"))
    assert c.post(DEC,headers=h,json={**body,"expected_version":closed["version"],
                  "decision_status":"NEEDS_INFO"}).status_code==400
    assert c.post(f"{SL}/{sl['id']}/comments",headers=h,json={"body":"muộn"}).status_code==400
    assert len(ok(c.get(DEC,headers=h,params={"shortlist_id":sl["id"]})))==1


def test_priority_and_evidence_guards(test_client,mkt_headers):
    c,h = test_client,mkt_headers
    product=evaluate(c,h,"422522103")
    lookup={o["rule_id"]:o for o in product["options"]}
    assert lookup["R_042"]["option_group"]=="REFERENCE_ONLY" and "BELOW_BASELINE" in lookup["R_042"]["warnings"]
    assert all(o["lift"]>1 and o["test_lift"]>1 for o in product["options"] if o["option_group"]=="PRIORITY")
    assert c.post(DEC,headers=h,json=base(product_id=TORRIDEN,expected_run_id=None)).status_code==409
    for extra in (dict(selected_rule_id=None,evidence_json={"fake":1}),dict(product_id=TORRIDEN,option_group="NEEDS_DATA"),
        dict(product_id="422522103",selected_rule_id="R_042",option_group="REFERENCE_ONLY"),dict(rationale="   ")):
        assert c.post(DEC,headers=h,json=base(**extra)).status_code==400
    d=ok(c.post(DEC,headers=h,json=base(evidence_json={"sale_price":1,"product_snapshot":{"sku":"wrong"}})))
    assert d["evidence_json"]["sale_price"]==154000 and d["sku"]==SENKA


@pytest.mark.parametrize("conflict", [dict(discount_percent=60),dict(deep_discount_30pct=True),
      dict(has_deal=False,deal_progress_raw=4),dict(market_price_num=None,discount_percent=28)])
def test_invalid_campaign(test_client,cat_headers,conflict):
    assert test_client.post(LIVE,headers=cat_headers,json={**NEW,**conflict}).status_code==400


def test_link_assessment_and_history(test_client,cat_headers,mkt_headers):
    c,h = test_client,cat_headers
    s=ok(c.post(LIVE,headers=h,json=NEW))
    assert s["computed_discount_percent"]==28 and s["is_best_seller"] is None
    assert s["similarity_score"] == pytest.approx(.0312,abs=.0001)
    rule=next(o for o in s["options"] if o["option_group"]=="PRIORITY")
    body=base(product_id="",objective="NEW_PRODUCT_EVALUATION",evaluation_id=s["evaluation_id"],
              selected_rule_id=rule["rule_id"],decision_status="ON_HOLD")
    assert c.post(DEC,headers=mkt_headers,json=body).status_code==403
    assert c.post(DEC,headers=h,json={**body,"evaluation_id":None}).status_code==400
    d=ok(c.post(DEC,headers=h,json=body))
    assert d["product_id"] is None and d["evaluation_id"]==s["evaluation_id"]
    assert d["score_source"]=="LIVE_INFERENCE" and d["evidence_json"]["input"]["sale_price_num"]==180000
    page=ok(c.get(DEC+"?paged=true&category_code=C4",headers=h))
    assert page["total"]==1 and page["rows"][0]["product_name"]==NEW["product_name"]
    assert NEW["product_name"] in c.get(API+"reports/decisions/export?business=true",headers=h).text


def test_what_if_deal_price_and_capture(test_client,mkt_headers):
    c,h=test_client,mkt_headers
    s=ok(c.post(SIM,headers=h,json=dict(product_id=SENKA,has_deal=False)))
    assert s["baseline"]["attributes"]["deal_progress_raw"]==4
    assert s["scenario"]["attributes"]["deal_progress_raw"] is None
    assert s["scenario"]["similarity_score"]==pytest.approx(.0312,abs=.0001)
    assert s["baseline"]["similarity_score"]==pytest.approx(.5758,abs=.0001)
    p=ok(c.post(SIM,headers=h,json=dict(product_id=SENKA,sale_price_num=180000)))
    assert p["scenario"]["computed_discount_percent"]==20
    assert p["scenario"]["similarity_score"]==pytest.approx(.2926,abs=.0001)
    body=base(objective="WHAT_IF_ANALYSIS",scenario_id=s["scenario_id"],decision_status="ON_HOLD")
    assert c.post(DEC,headers=h,json={**body,"product_id":TORRIDEN}).status_code==409
    d=ok(c.post(DEC,headers=h,json=body))
    assert d["score_source"]=="SCENARIO" and d["scenario_id"]==s["scenario_id"]
    assert d["evidence_json"]["baseline"]=={k:v for k,v in s["baseline"].items() if k not in ("options","option_groups","groups")}
    assert d["evidence_json"]["result"]["attributes"]["has_deal"] is False


def rewrite(path, fn):
    with path.open(encoding="utf-8-sig",newline="") as src:
        r=csv.DictReader(src)
        rows=list(r)
    with path.open("w",encoding="utf-8",newline="") as dest:
        w=csv.DictWriter(dest,fieldnames=r.fieldnames)
        w.writeheader()
        w.writerows(fn(rows))


def test_staged_switch_rejects_missing_score_and_preserves_history(test_client,cat_headers,admin_headers,tmp_path):
    c,h,a=test_client,cat_headers,admin_headers
    old=ok(c.post(DEC,headers=h,json=base()))
    new="RUN_UAT_SWAP"
    bundle=_make_bundle(tmp_path,new)
    data=bundle/"data"
    def change(rows):
        for row in rows:
            if row["SKU"]==SENKA:
                if "Product_Name" in row: row["Product_Name"]="Senka UAT đổi tên"
                if "Sale_Price_Num" in row: row["Sale_Price_Num"]="180000"
                if "Discount_Percent" in row: row["Discount_Percent"]="20"
                if "Deep_Discount_30pct" in row: row["Deep_Discount_30pct"]="False"
        return rows
    for path in data.glob("2*.csv"):
        rewrite(path,change)
    body=dict(action="validate",artifacts_dir=str(bundle))
    try:
        assert ok(c.post(IMP,headers=a,json=body))["status"]=="VALIDATED"
        assert evaluate(c,h,SENKA)["product_name"]==old["product_name"]
        assert ok(c.post(IMP,headers=a,json={"action":"rollback","run_id":new}))["active_run_id"]==new
        current=evaluate(c,h,SENKA)
        assert current["sale_price_num"]==180000 and current["product_name"]=="Senka UAT đổi tên"
        assert c.post(DEC,headers=h,json=base()).status_code==409
        history=ok(c.get(DEC,headers=h))[0]
        assert history["product_name"]==old["product_name"] and history["evidence_json"]["sale_price"]==154000
        csvtext=c.get(API+"reports/decisions/export?business=true",headers=h).text
        assert old["product_name"] in csvtext and "Senka UAT đổi tên" not in csvtext
    finally:
        ok(c.post(IMP,headers=a,json={"action":"rollback","run_id":RUN_ID}))
    with SessionLocal() as db:
        db.query(SKUPrediction).filter_by(run_id=new,product_id=old["product_id"]).delete()
        db.commit()
    assert c.post(IMP,headers=a,json={"action":"rollback","run_id":new}).status_code==400
    assert evaluate(c,h,SENKA)["run_id"]==RUN_ID


@pytest.mark.parametrize("fault",["missing","duplicate","model"])
def test_import_rejects_incomplete(test_client,admin_headers,tmp_path,fault):
    bundle=_make_bundle(tmp_path,"RUN_UAT_" + fault.upper())
    if fault=="model":
        (bundle/"models"/"dt_model.joblib").write_bytes(b"not a deployed model")
    else:
        rewrite(bundle/"data"/"oof_predictions.csv",lambda rows:rows[:1] if fault=="missing" else rows+[rows[0]])
    response=test_client.post(IMP,headers=admin_headers,json={"action":"import","artifacts_dir":str(bundle)})
    assert response.status_code==400
    with SessionLocal() as db:
        assert db.scalar(select(DataRun.run_id).where(DataRun.status=="ACTIVE"))==RUN_ID
        assert db.scalar(select(func.count()).select_from(DecisionRecord))==0


def test_legacy_needs_info_can_be_assigned_and_recovered(test_client,cat_headers,mkt_headers):
    c,cat,mkt = test_client,cat_headers,mkt_headers
    sl=ok(c.post(SL,headers=cat,json={"title":"V1.2 cũ","product_ids":[SENKA]}))
    url=f"{SL}/{sl['id']}"
    with SessionLocal() as db:
        db.get(Shortlist,sl["id"]).status="NEEDS_INFO"
        db.commit()
    assert c.get(url,headers=mkt).status_code==403
    who=ok(c.get(API+"marketing-assignees",headers=cat))[0]["id"]
    sl=ok(c.patch(url+"/assignee",headers=cat,json=dict(assignee_id=who,expected_version=sl["version"])))
    assert step(c,cat,sl,"IN_REVIEW").status_code==400
    ok(c.post(url+"/comments",headers=mkt,json=dict(product_id=SENKA,kind="QUESTION",body="Xác minh giá.")))
    ok(c.post(url+"/comments",headers=cat,json=dict(product_id=SENKA,kind="REPLY",body="Giá đã đúng.")))
    assert ok(step(c,cat,sl,"IN_REVIEW"))["status"]=="IN_REVIEW"


def test_real_pagination_csv_and_invalid_range(test_client,cat_headers):
    c,h=test_client,cat_headers
    d=ok(c.post(DEC,headers=h,json=base()))
    with SessionLocal() as db:
        first=db.get(DecisionRecord,d["id"])
        fields={col.name:getattr(first,col.name) for col in DecisionRecord.__table__.columns
                if col.name not in ("id","result_id","selected_alternative_id","decided_at","rationale")}
        db.add_all([DecisionRecord(**fields,rationale=f"UAT dòng {i}") for i in range(204)])
        db.commit()
    page=ok(c.get(DEC+"?paged=true&offset=200&limit=50",headers=h))
    assert len(page["rows"])==5 and page["total"]==205 and page["rows"][-1]["id"]==d["id"]
    text=c.get(API+"reports/decisions/export?business=true",headers=h).content.decode("utf-8-sig")
    assert text.count("UAT dòng ")==204 and "EX-01" in text
    assert c.get(DEC+"?date_from=2026-12-29&date_to=2026-12-28",headers=h).status_code==400
    assert ok(c.get(DEC+"?paged=true&actor=nonexistent_user_418",headers=h))=={"total":0,"rows":[]}


@pytest.mark.parametrize("category,n",[("C156",13),("C103",29)])
def test_small_sample_warning_csv(test_client,cat_headers,category,n):
    c,h=test_client,cat_headers
    product=ok(c.get(API+"products",params={"category_code":category,"stock_status":"IN_STOCK","limit":1},headers=h))[0]
    r=evaluate(c,h,product["sku"])["options"][0]
    d=ok(c.post(DEC,headers=h,json=base(product_id=product["sku"],selected_rule_id=r["rule_id"],
                option_group=r["option_group"],decision_status="ON_HOLD")))
    assert d["test_sample"]==n
    assert f"Mẫu TEST nhỏ ({n} SKU)" in c.get(API+"reports/decisions/export?business=true",headers=h).text
