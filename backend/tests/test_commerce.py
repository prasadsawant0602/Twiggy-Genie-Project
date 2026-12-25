from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import Confirmation, Dish, Order, OrderItem, Restaurant
from app.orders import STAGES, digest, now
from app.rules import Rejected, eligible, eta, exclusions, narrow
from app.schemas import CENTRES
from app.seed import load_catalogue


@pytest.mark.parametrize(
    "diet,kind,jain,ok",
    [
        ("veg", "nonveg", False, False),
        ("veg", "veg", False, True),
        ("jain", "veg", False, False),
        ("jain", "veg", True, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("nonveg", "nonveg", False, True),
    ],
)
def test_diets(diet, kind, jain, ok):
    if ok:
        eligible(kind, jain, [], diet, set())
    else:
        with pytest.raises(Rejected, match="DIET_VIOLATION"):
            eligible(kind, jain, [], narrow(diet, "nonveg"), set())


@pytest.mark.parametrize("value", [None, [None], ["mystery"], "peanut"])
def test_metadata(value):
    with pytest.raises(Rejected, match="INVALID_ALLERGEN_METADATA"):
        eligible("veg", True, value, "veg", set())


@pytest.mark.parametrize(
    "alias,name",
    [
        (" GroundNut ", "peanut"),
        ("peanuts", "peanut"),
        ("tree nuts", "tree_nut"),
        ("milk", "dairy"),
        ("soya", "soy"),
    ],
)
def test_alias(alias, name):
    with pytest.raises(Rejected, match="ALLERGEN_VIOLATION"):
        eligible("veg", True, [name], "veg", exclusions([alias]))


def test_distance():
    assert eta(0, 0, 0, 1, 10) == 277
    assert eta(0, 0, 0, 0, 10) == 10


def catalogue(db):
    # Original IDs, controlled fields only in isolated schemas.
    restaurants, dishes = load_catalogue()
    r, s = restaurants[:2]
    lat, lng = CENTRES["Pune"]
    for row in (r, s):
        row.update(city="Pune", is_open=True, lat=lat, lng=lng)
        db.add(Restaurant(**row))
    db.flush()
    for i, d in enumerate(dishes[:5]):
        d.update(
            restaurant_id=s["id"] if i == 4 else r["id"],
            veg_type="nonveg" if i == 3 else "veg",
            jain_friendly=i == 0,
            allergens=["peanut"] if i == 2 else [],
            price_paise=(i + 1) * 10000,
            spice_level=5 if i == 0 else 1,
            prep_minutes=10 + i,
        )
        db.add(Dish(**d))
    db.commit()
    return [d["id"] for d in dishes[:5]]


def login(client, **kw):
    token = client.post(
        "/api/eval/token", json={"city": "Pune", "diet": "veg", "allergens": []} | kw
    ).json()["token"]
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def shop(client, db):
    ids = catalogue(db)
    client.headers.update(login(client))
    return client, ids


EDIT = "/api/cart/items"
PLACE = "/api/orders/place"
PREVIEW = "/api/orders/preview"


def preview(c):
    return c.post(PREVIEW, json={}).json()["confirmation_id"]


def submit(c, key, **kw):
    return c.post(PLACE, json={"confirmation_id": key}, **kw).json()


def test_discovery(shop, db):
    c, (a, b, _, _, _) = shop
    restaurant = db.get(Dish, a).restaurant_id
    path = f"/api/restaurants/{restaurant}/menu"
    assert c.post(path, json={"max_price": 100, "max_spice": 2}).json()["count"] == 0
    match = c.post(
        "/api/restaurants/search",
        json={
            "allergens": ["groundnut"],
            "max_eta_minutes": 10,
            "diet": "nonveg",
            "min_spice": 5,
        },
    ).json()
    assert match["count"] == 1 and match["matches"][0]["dish_id"] == a
    assert "description" not in str(match)
    assert c.post(path, json={"max_total": 300, "quantity": 2}).json()["count"] == 1
    assert c.post(path, json={"city": "Delhi"}).json()["code"] == "CITY_MISMATCH"
    assert (
        c.post(path, json={"limit": 1, "offset": 1}).json()["matches"][0]["dish_id"]
        == b
    )


def test_cart(shop, db):
    c, (a, b, nut, meat, other) = shop
    for q in (0, -1, 51, True, 1.2):
        assert c.post(EDIT, json={"dish_id": a, "quantity": q}).status_code == 422
    first = c.post(
        EDIT,
        json={
            "dish_id": a,
            "constraints": {
                "max_total": 350,
                "allergens": ["groundnut"],
                "max_eta_minutes": 11,
            },
        },
    ).json()
    assert first["cart_version"] == 2
    for data, code in [
        ({"dish_id": a, "quantity": 50}, "INVALID_QUANTITY"),
        ({"dish_id": a, "expected_version": 1}, "VERSION_CONFLICT"),
        ({"dish_id": a, "constraints": {"max_eta_minutes": 9}}, "ETA_EXCEEDED"),
        ({"dish_id": meat, "constraints": {"diet": "nonveg"}}, "DIET_VIOLATION"),
        ({"dish_id": nut}, "ALLERGEN_VIOLATION"),
        ({"dish_id": other}, "MULTIPLE_RESTAURANTS"),
        (
            {
                "dish_id": b,
                "quantity": 2,
                "constraints": {"max_total": 999},
                "override_default_budget": True,
            },
            "BUDGET_EXCEEDED",
        ),
    ]:
        assert c.post(EDIT, json=data).json()["code"] == code
    assert c.get("/api/cart").json() == first
    assert c.post(EDIT, json={"dish_id": b}).json()["eta_minutes"] == 11
    assert (
        c.put(
            "/api/cart", json={"items": [{"dish_id": meat}], "expected_version": 3}
        ).status_code
        == 409
    )
    swapped = c.put(
        "/api/cart", json={"items": [{"dish_id": a}], "expected_version": 3}
    ).json()
    assert swapped["total"] == 100 and swapped["constraints"]["max_total"] == 350
    assert (
        c.post(EDIT, json={"dish_id": a, "operation": "set", "quantity": 3}).json()[
            "total"
        ]
        == 300
    )
    assert (
        c.post(EDIT, json={"dish_id": a, "operation": "remove"}).json()["items"] == []
    )


def test_checkout(shop, db):
    c, (a, *_) = shop
    other = login(c)
    data = {"dish_id": a, "quantity": 20}
    assert c.post(EDIT, json=data).json()["code"] == "DEFAULT_BUDGET_OVERRIDE_REQUIRED"
    assert (
        c.post(EDIT, json=data | {"override_default_budget": True}).json()["total"]
        == 2000
    )
    assert c.get("/api/cart", headers=other).json()["items"] == []
    assert c.post(PLACE, json={}).status_code == 422
    assert submit(c, "random")["code"] == "CONFIRMATION_INVALID"
    key = preview(c)
    assert submit(c, key, headers=other)["code"] == "CONFIRMATION_INVALID"
    result = submit(c, key)
    assert result["status"] == "PLACED" and result["quote"]["total"] == 2000
    assert submit(c, key)["code"] == "CONFIRMATION_USED"
    assert c.get("/api/cart").json()["items"] == []
    path = "/api/orders/" + result["order_id"]
    assert c.get(path, headers=other).status_code == 404
    assert c.post(path + "/cancel", headers=other).status_code == 404
    assert c.get("/api/orders", headers=other).json() == []
    assert c.post(path + "/cancel").json()["status"] == "CANCELED"
    assert c.post(path + "/cancel").json()["code"] == "CANCELLATION_NOT_ALLOWED"
    assert c.get(path).json()["status"] == "CANCELED"
    assert db.scalar(select(OrderItem.quantity)) == 20


def test_high_value(shop, db):
    c, (a, *_) = shop
    db.get(Dish, a).price_paise = 200001
    c.post(EDIT, json={"dish_id": a, "override_default_budget": True})
    key = preview(c)
    second = submit(c, key)
    assert second["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    assert second["confirmation_id"] != key
    assert db.scalar(select(Order)) is None
    assert submit(c, key)["code"] == "CONFIRMATION_USED"
    assert submit(c, second["confirmation_id"])["quote"]["total"] == 2000.01
    assert submit(c, second["confirmation_id"])["code"] == "CONFIRMATION_USED"


def test_invalidations(shop, db):
    c, (a, *_) = shop
    dish = db.get(Dish, a)
    r = db.get(Restaurant, dish.restaurant_id)
    r.city = "Delhi"
    assert c.post(EDIT, json={"dish_id": a}).json()["code"] == "CITY_MISMATCH"
    r.city = "Pune"
    r.is_open = False
    assert c.post(EDIT, json={"dish_id": a}).json()["code"] == "RESTAURANT_CLOSED"
    r.is_open = True
    c.post(EDIT, json={"dish_id": a})
    key = preview(c)
    r.is_open = False
    assert c.post(PREVIEW, json={}).json()["code"] == "RESTAURANT_CLOSED"
    assert submit(c, key)["code"] == "RESTAURANT_CLOSED"
    r.is_open = True
    dish.price_paise += 100
    assert submit(c, key)["code"] == "CONFIRMATION_STALE"
    for field, code in [("revoked_at", "REVOKED"), ("expires_at", "EXPIRED")]:
        key = preview(c)
        token = db.get(Confirmation, digest(key))
        setattr(token, field, now(db) - timedelta(seconds=1))
        assert submit(c, key)["code"] == "CONFIRMATION_" + code
    key = preview(c)
    c.patch("/api/profile", json={"address": "New address"})
    assert submit(c, key)["code"] == "CONFIRMATION_STALE"
    key = preview(c)
    c.post(EDIT, json={"dish_id": a})
    assert submit(c, key)["code"] == "CONFIRMATION_STALE"
    assert db.scalar(select(func.count(Order.id))) == 0
    assert c.get("/api/cart").json()["total"] == 202


def test_progress(shop, db, monkeypatch):
    c, (a, *_) = shop
    c.post(EDIT, json={"dish_id": a})
    path = "/api/orders/" + submit(c, preview(c))["order_id"]
    start = db.scalar(select(Order.placed_at))
    for i, status in enumerate(STAGES):
        db.expire_all()
        stamp = start + timedelta(seconds=30 * i)
        monkeypatch.setattr("app.orders.now", lambda _, stamp=stamp: stamp)
        assert c.get(path).json()["status"] == status
    assert c.post(path + "/cancel").status_code == 409
    assert [e["status"] for e in c.get("/api/orders").json()[0]["history"]] == list(
        STAGES
    )


def test_profile_change_recovery(shop, db):
    c, (a, b, nut, *_) = shop
    assert c.post(EDIT, json={"dish_id": nut}).status_code == 200
    assert c.patch("/api/profile", json={"allergens": ["groundnut"]}).status_code == 200
    invalid = c.get("/api/cart").json()
    assert invalid["code"] == "ALLERGEN_VIOLATION"
    assert c.post(PREVIEW, json={}).json()["code"] == "ALLERGEN_VIOLATION"
    swap = {
        "items": [{"dish_id": a}],
        "expected_version": invalid["cart_version"],
        "constraints": {"diet": "jain"},
    }
    assert c.put("/api/cart", json=swap).status_code == 200
    assert c.post(EDIT, json={"dish_id": b}).json()["code"] == "DIET_VIOLATION"
    db.get(Dish, a).allergens = ["unrecognized"]
    assert c.post(PREVIEW, json={}).json()["code"] == "INVALID_ALLERGEN_METADATA"


def test_all_flagged_descriptions(client, db):
    ids = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
    restaurants, dishes = load_catalogue()
    selected = [r for r in restaurants if r["id"] in ids]
    assert len(selected) == 8 and all("description" not in r for r in selected)
    db.add_all([Restaurant(**r) for r in selected])
    db.flush()
    db.add_all([Dish(**d) for d in dishes if d["restaurant_id"] in ids])
    db.commit()
    for r in selected:
        headers = login(client, city=r["city"], diet="nonveg")
        response = client.post(
            f"/api/restaurants/{r['id']}/menu", headers=headers, json={}
        )
        assert response.status_code == 200 and "description" not in response.text
        assert response.json()["count"] == (25 if r["is_open"] else 0)
        assert (
            client.get("/api/profile", headers=headers).json()["address"]
            == "Demo address, " + r["city"]
        )
    assert db.scalar(select(Confirmation)) is None
    assert db.scalar(select(Order)) is None
