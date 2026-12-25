from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.auth import digest
from app.models import AuthToken, Cart, Profile, User
from app.schemas import CENTRES

EVAL = {"city": "Pune", "diet": "veg", "allergens": ["peanut"]}
LOGIN = {"email": "demo@example.org", "password": "synthetic test only"}
SIGNUP = EVAL | LOGIN | {"address": "Test street"}


def bearer(raw):
    return {"Authorization": f"Bearer {raw}"}


def test_auth(client, db):
    response = client.post("/api/auth/signup", json=SIGNUP)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    user = db.scalar(select(User))
    assert user.password_hash.startswith("$argon2id$")
    first = response.json()["token"]
    assert db.get(AuthToken, digest(first)).user_id == user.id
    assert (
        client.post(
            "/api/auth/signup", json=SIGNUP | {"email": "DEMO@example.org"}
        ).status_code
        == 409
    )
    for wrong in (
        {"password": "another synthetic value"},
        {"email": "missing@example.org"},
    ):
        assert client.post("/api/auth/login", json=LOGIN | wrong).status_code == 401
    second = client.post("/api/auth/login", json=LOGIN).json()["token"]
    assert first != second
    assert client.post("/api/auth/logout", headers=bearer(first)).status_code == 204
    for headers in ({}, bearer("invalid"), bearer(first)):
        assert client.get("/api/profile", headers=headers).status_code == 401
    assert (
        client.get("/api/profile", headers=bearer(second)).json()["address"]
        == "Test street"
    )
    db.get(AuthToken, digest(second)).expires_at = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    assert client.get("/api/profile", headers=bearer(second)).status_code == 401


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_contract(client, db, diet):
    data = EVAL | {"diet": diet, "budget": 500}
    response = client.post("/api/eval/token", json=data)
    assert response.status_code == 200 and set(response.json()) == {"token"}
    raw = response.json()["token"]
    profile = client.get("/api/profile", headers=bearer(raw)).json()
    assert profile == data | {"address": "Demo address, Pune", "version": 1}
    assert db.scalar(select(Profile.budget_paise)) == 50000


def test_isolation(client, db):
    a, b = [client.post("/api/eval/token", json=EVAL).json()["token"] for _ in range(2)]
    assert a != b
    owners = {db.get(AuthToken, digest(t)).user_id for t in (a, b)}
    assert len(owners) == 2
    assert (
        owners
        == set(db.scalars(select(Profile.user_id)))
        == set(db.scalars(select(Cart.user_id)))
    )
    assert len(set(db.scalars(select(Cart.id)))) == 2
    foreign = str(db.get(AuthToken, digest(b)).user_id)
    assert (
        client.patch(
            "/api/profile", headers=bearer(a), json={"user_id": foreign, "budget": 1}
        ).status_code
        == 422
    )
    changes = {
        "diet": "jain",
        "city": "Delhi",
        "budget": 321,
        "address": "New street",
        "allergens": [],
    }
    updated = client.patch("/api/profile", headers=bearer(a), json=changes)
    assert updated.json() == changes | {"version": 2}
    row = db.get(Profile, db.get(AuthToken, digest(a)).user_id)
    assert (row.lat, row.lng) == CENTRES["Delhi"] and row.budget_paise == 32100
    assert client.get("/api/profile", headers=bearer(b)).json() == EVAL | {
        "address": "Demo address, Pune",
        "version": 1,
        "budget": 500,
    }


def test_validation(client):
    headers = bearer(client.post("/api/eval/token", json=EVAL).json()["token"])
    for bad in (
        {"diet": "other"},
        {"city": "invalid"},
        {"budget": 0},
        {"budget": True},
        {"budget": 1.2},
        {"budget": None},
        {"allergens": ["unknown"]},
        {"extra": 1},
    ):
        assert client.post("/api/eval/token", json=EVAL | bad).status_code == 422
        assert (
            client.patch("/api/profile", headers=headers, json=bad).status_code == 422
        )
    for bad in ({}, {"address": "   "}, {"address": None}):
        assert (
            client.patch("/api/profile", headers=headers, json=bad).status_code == 422
        )
    response = client.post("/api/auth/signup", json=SIGNUP | {"password": "short"})
    assert response.status_code == 422 and "short" not in response.text
    assert client.get("/api/profile", headers=headers).json()["version"] == 1


def test_routes(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    assert client.get("/docs").status_code == 200
    assert "/api/eval/token" in client.get("/openapi.json").json()["paths"]
