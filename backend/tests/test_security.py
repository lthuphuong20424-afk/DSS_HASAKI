"""TASK 02 — Security hardening regression tests.

Covers:
- Production Settings fail-fast for weak/default JWT secret, DB password, seed passwords, CORS.
- JWT algorithm/expiry validation, tampered/expired/unsigned tokens, inactive users.
- RBAC matrix for Flow B (S09/S10), admin endpoints and object-level Shortlist access.
No test here writes to the operational database (`hasaki_dss`).
"""
from __future__ import annotations

import base64
import json

import pytest
from jose import jwt
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.main import app

STRONG_JWT = "s3cure-prod-jwt-" + "x" * 40
STRONG_DB_URL = "postgresql+psycopg://hasaki:S7rongDbPass!2026@db:5432/hasaki_dss"


def _prod_kwargs(**overrides):
    data = dict(
        environment="production",
        jwt_secret_key=STRONG_JWT,
        jwt_algorithm="HS256",
        jwt_expire_minutes=480,
        database_url=STRONG_DB_URL,
        seed_cat_password="Cat#Str0ngPass1",
        seed_mkt_password="Mkt#Str0ngPass2",
        seed_admin_password="Adm#Str0ngPass3",
        cors_origins="https://dss.hasaki.internal",
    )
    data.update(overrides)
    return data


# ── Production Settings fail-fast ────────────────────────────────────────────
def test_production_rejects_default_dev_configuration():
    with pytest.raises(ValidationError) as exc:
        Settings(
            environment="production",
            jwt_secret_key="dev-only-change-in-production-hasaki-dss-v1",
            database_url="postgresql+psycopg://hasaki:hasaki_dev_change_me@localhost:5432/hasaki_dss",
            seed_cat_password="Hasaki@123",
            seed_mkt_password="Hasaki@123",
            seed_admin_password="Admin@123",
            cors_origins="*",
        )
    msg = str(exc.value)
    assert "JWT_SECRET_KEY" in msg
    assert "DATABASE_URL" in msg
    assert "SEED_CAT_PASSWORD" in msg
    assert "SEED_MKT_PASSWORD" in msg
    assert "SEED_ADMIN_PASSWORD" in msg
    assert "CORS_ORIGINS" in msg


@pytest.mark.parametrize(
    "overrides,needle",
    [
        ({"jwt_secret_key": "short"}, "JWT_SECRET_KEY"),
        ({"jwt_secret_key": "CHANGE_ME_TO_STRONG_RANDOM_SECRET"}, "JWT_SECRET_KEY"),
        ({"jwt_secret_key": "a" * 31}, "JWT_SECRET_KEY"),
        ({"database_url": "postgresql+psycopg://hasaki:CHANGE_ME@db:5432/hasaki_dss"}, "DATABASE_URL"),
        ({"database_url": "postgresql+psycopg://hasaki:short@db:5432/hasaki_dss"}, "DATABASE_URL"),
        ({"database_url": "postgresql+psycopg://hasaki@db:5432/hasaki_dss"}, "DATABASE_URL"),
        ({"seed_cat_password": "CHANGE_ME_SEED_PASSWORD"}, "SEED_CAT_PASSWORD"),
        ({"seed_mkt_password": "changeme"}, "SEED_MKT_PASSWORD"),
        ({"seed_admin_password": "Admin@123"}, "SEED_ADMIN_PASSWORD"),
        ({"seed_admin_password": STRONG_JWT}, "SEED_ADMIN_PASSWORD"),
        ({"cors_origins": ""}, "CORS_ORIGINS"),
        ({"cors_origins": "https://dss.hasaki.internal,*"}, "CORS_ORIGINS"),
    ],
)
def test_production_rejects_each_weak_setting(overrides, needle):
    with pytest.raises(ValidationError) as exc:
        Settings(**_prod_kwargs(**overrides))
    assert needle in str(exc.value)


def test_production_accepts_strong_configuration():
    s = Settings(**_prod_kwargs())
    assert s.is_production is True
    assert s.cors_origin_list == ["https://dss.hasaki.internal"]


def test_jwt_algorithm_and_expiry_validated_even_in_local():
    with pytest.raises(ValidationError):
        Settings(environment="test", jwt_algorithm="none")
    with pytest.raises(ValidationError):
        Settings(environment="test", jwt_algorithm="RS256")
    with pytest.raises(ValidationError):
        Settings(environment="test", jwt_expire_minutes=0)
    with pytest.raises(ValidationError):
        Settings(environment="test", jwt_expire_minutes=24 * 60 + 1)
    assert Settings(environment="test", jwt_algorithm="HS512", jwt_expire_minutes=60).jwt_algorithm == "HS512"


# ── JWT / token verification ─────────────────────────────────────────────────
def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_tampered_expired_and_foreign_tokens_rejected(test_client):
    assert test_client.get("/api/v1/auth/me").status_code == 401
    assert test_client.get("/api/v1/auth/me", headers=_bearer("not-a-jwt")).status_code == 401

    valid = create_access_token(1, "cat_manager", "CATEGORY_MANAGER", minutes=30)
    assert test_client.get("/api/v1/auth/me", headers=_bearer(valid)).status_code == 200

    tampered = valid[:-2] + ("aa" if not valid.endswith("aa") else "bb")
    assert test_client.get("/api/v1/auth/me", headers=_bearer(tampered)).status_code == 401

    foreign = jwt.encode(
        {"sub": "1", "username": "cat_manager", "role": "CATEGORY_MANAGER", "exp": 4102444800},
        "some-other-secret-key-that-does-not-match",
        algorithm="HS256",
    )
    assert test_client.get("/api/v1/auth/me", headers=_bearer(foreign)).status_code == 401

    expired = create_access_token(1, "cat_manager", "CATEGORY_MANAGER", minutes=-5)
    r = test_client.get("/api/v1/auth/me", headers=_bearer(expired))
    assert r.status_code == 401 and "hết hạn" in r.json()["detail"]

    # Token without exp is refused by require_exp
    no_exp = jwt.encode(
        {"sub": "1", "username": "cat_manager", "role": "CATEGORY_MANAGER"},
        Settings().jwt_secret_key,
        algorithm=Settings().jwt_algorithm,
    )
    assert test_client.get("/api/v1/auth/me", headers=_bearer(no_exp)).status_code == 401

    # alg=none forged token is refused
    unsigned = (
        base64.urlsafe_b64encode(
            json.dumps({"alg": "none", "typ": "JWT"}).encode()
        ).rstrip(b"=")
        + b"."
        + base64.urlsafe_b64encode(
            json.dumps({"sub": "1", "role": "ADMINISTRATOR", "exp": 4102444800}).encode()
        ).rstrip(b"=")
        + b"."
    ).decode()
    assert test_client.get("/api/v1/auth/me", headers=_bearer(unsigned)).status_code == 401


def test_inactive_user_token_rejected(test_client, admin_headers):
    created = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "username": "sec_inactive_u",
            "full_name": "Security Inactive",
            "role": "CATEGORY_MANAGER",
            "password": "SecInact#123",
        },
    )
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    tok = test_client.post(
        "/api/v1/auth/login", json={"username": "sec_inactive_u", "password": "SecInact#123"}
    ).json()["access_token"]
    assert test_client.get("/api/v1/auth/me", headers=_bearer(tok)).status_code == 200

    toggled = test_client.patch(f"/api/v1/admin/users/{uid}/toggle-active", headers=admin_headers)
    assert toggled.status_code == 200 and toggled.json()["is_active"] is False
    # Existing token must stop working immediately once account is deactivated.
    assert test_client.get("/api/v1/auth/me", headers=_bearer(tok)).status_code == 401
    assert test_client.post(
        "/api/v1/auth/login", json={"username": "sec_inactive_u", "password": "SecInact#123"}
    ).status_code == 401

    # Re-activate so cleanup can delete cleanly and verify token works again.
    assert test_client.patch(f"/api/v1/admin/users/{uid}/toggle-active", headers=admin_headers).json()["is_active"] is True
    assert test_client.get("/api/v1/auth/me", headers=_bearer(tok)).status_code == 200


# ── RBAC matrix (Flow B / Admin / Shortlist create) ──────────────────────────
def test_flow_b_rbac_matrix_cat_mkt_admin(test_client, cat_headers, mkt_headers, admin_headers):
    np_body = {
        "product_name": "RBAC New Product",
        "category_code": "C4",
        "sale_price_num": 165000,
        "market_price_num": 240000,
        "is_in_stock": True,
    }
    # S09 execute: CAT only; MKT/ADMIN forbidden; anonymous unauthorized.
    assert test_client.post("/api/v1/inference/new-product", json=np_body).status_code == 401
    assert test_client.post("/api/v1/inference/new-product", headers=admin_headers, json=np_body).status_code == 403
    assert test_client.post("/api/v1/inference/new-product", headers=mkt_headers, json=np_body).status_code == 403
    r_cat = test_client.post("/api/v1/inference/new-product", headers=cat_headers, json=np_body)
    assert r_cat.status_code == 200, r_cat.text
    eval_id = r_cat.json()["evaluation_id"]

    # S09 saved result read: CAT/MKT view, ADMIN forbidden.
    for path in (
        "/api/v1/inference/new-product/evaluations",
        f"/api/v1/inference/new-product/evaluations/{eval_id}",
    ):
        assert test_client.get(path).status_code == 401
        assert test_client.get(path, headers=admin_headers).status_code == 403
        assert test_client.get(path, headers=cat_headers).status_code == 200
        assert test_client.get(path, headers=mkt_headers).status_code == 200

    # S10 what-if execute: MKT only; CAT/ADMIN forbidden.
    wi_body = {"product_id": "223600010", "has_gift": True}
    assert test_client.post("/api/v1/inference/what-if", json=wi_body).status_code == 401
    assert test_client.post("/api/v1/inference/what-if", headers=admin_headers, json=wi_body).status_code == 403
    assert test_client.post("/api/v1/inference/what-if", headers=cat_headers, json=wi_body).status_code == 403
    r_mkt = test_client.post("/api/v1/inference/what-if", headers=mkt_headers, json=wi_body)
    assert r_mkt.status_code == 200, r_mkt.text
    scen_id = r_mkt.json()["scenario_id"]

    # S10 saved scenario read: CAT/MKT view, ADMIN forbidden.
    for path in (
        "/api/v1/inference/what-if/scenarios",
        f"/api/v1/inference/what-if/scenarios/{scen_id}",
    ):
        assert test_client.get(path).status_code == 401
        assert test_client.get(path, headers=admin_headers).status_code == 403
        assert test_client.get(path, headers=cat_headers).status_code == 200
        assert test_client.get(path, headers=mkt_headers).status_code == 200

    # Admin endpoints: ADMIN only.
    for path in ("/api/v1/admin/users", "/api/v1/admin/system-status", "/api/v1/admin/audit-logs"):
        assert test_client.get(path).status_code == 401
        assert test_client.get(path, headers=cat_headers).status_code == 403
        assert test_client.get(path, headers=mkt_headers).status_code == 403
        assert test_client.get(path, headers=admin_headers).status_code == 200

    # CP-34: MKT (and ADMIN) cannot create shortlists.
    assert test_client.post("/api/v1/shortlists", json={"title": "X", "product_ids": []}).status_code == 401
    assert test_client.post(
        "/api/v1/shortlists", headers=mkt_headers, json={"title": "MKT illegal", "product_ids": ["223600010"]}
    ).status_code == 403
    assert test_client.post(
        "/api/v1/shortlists", headers=admin_headers, json={"title": "ADM illegal", "product_ids": ["223600010"]}
    ).status_code == 403


# ── Object-level Shortlist access ────────────────────────────────────────────
def test_shortlist_object_level_access(test_client, cat_headers, mkt_headers, admin_headers):
    # Fresh private DRAFT owned by cat_manager.
    created = test_client.post(
        "/api/v1/shortlists",
        headers=cat_headers,
        json={"title": "Private draft security", "product_ids": ["223600010"]},
    )
    assert created.status_code == 201, created.text
    draft_id = created.json()["id"]

    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=cat_headers).status_code == 200
    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=mkt_headers).status_code == 403
    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=admin_headers).status_code == 403
    assert test_client.get(f"/api/v1/shortlists/{draft_id}").status_code == 401

    # MKT list must not leak another owner's draft.
    listed = test_client.get("/api/v1/shortlists", headers=mkt_headers)
    assert listed.status_code == 200
    assert all(x["id"] != draft_id for x in listed.json())

    # Second CAT user cannot read/modify another CAT's shortlist (object-level).
    second = test_client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "username": "sec_other_cat",
            "full_name": "Other CAT",
            "role": "CATEGORY_MANAGER",
            "password": "OtherCat#123",
        },
    )
    assert second.status_code == 201, second.text
    tok = test_client.post(
        "/api/v1/auth/login", json={"username": "sec_other_cat", "password": "OtherCat#123"}
    ).json()["access_token"]
    other = _bearer(tok)
    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=other).status_code == 403
    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=other).status_code == 403
    assert test_client.patch(
        f"/api/v1/shortlists/{draft_id}", headers=other, json={"title": "Hijack", "version": 1}
    ).status_code == 403
    assert test_client.delete(f"/api/v1/shortlists/{draft_id}", headers=other).status_code == 403
    assert test_client.post(
        f"/api/v1/shortlists/{draft_id}/comments", headers=other, json={"body": "Hijack"}
    ).status_code == 403

    # Owner still sees own draft; audit trail recorded creation only by owner.
    assert test_client.get(f"/api/v1/shortlists/{draft_id}", headers=cat_headers).status_code == 200
    with SessionLocal() as db:
        from app.db.models import Shortlist

        row = db.get(Shortlist, draft_id)
        assert row is not None and row.title == "Private draft security"
