from uuid import uuid4

import pytest
from chat_helpers import Chat, setup

from app.genie import local_intent, route
from app.intent import Intent


@pytest.mark.parametrize(
    "text",
    [
        "yes but make it two",
        "yes if free",
        "confirm and remove",
        "not yes",
        "order tomorrow",
        "yes? maybe",
        "yes?",
    ],
)
def test_no_mixed_approval(text):
    assert route(text) != "yes"


def test_local():
    assert route("Yes!") == "yes"
    assert local_intent("yes but make it two").quantity == 2


async def fake(message):
    if message == "slow":
        raise TimeoutError
    if message == "invalid":
        return {"action": "place_order"}, {}
    if message == "missing":
        return Intent(action="search", restaurant="Absent Kitchen"), {}
    if message == "recommend":
        return Intent(
            action="recommend",
            diet="veg",
            spice="mild",
            allergens=["peanut"],
            max_total=500,
        ), {}
    if message == "missing dish":
        return Intent(action="search", dish="Nonexistent meal"), {}
    return Intent(
        action="order",
        restaurant="Chaat Hub 1",
        dish="Mysore Masala Dosa",
        allergens=["peanut"],
        max_total=4000,
    ), {}


ORDER = "Order Mysore Masala Dosa from Chaat Hub 1"


@pytest.fixture
def chat(live, isolated, monkeypatch):
    setup(isolated)
    monkeypatch.setattr("app.intent.extract", fake)
    return Chat(live)


def test_turns(chat, live):
    c = chat
    assert c.turn("make it two") == "clarification"
    assert c.turn(ORDER) == "preview"
    assert c.names == [
        "view_cart",
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "preview_order",
    ]
    assert c.turn("yes but make it two") == "preview"
    assert "place_order" not in c.names
    q = c.event("preview")["quote"]
    assert q["items"][0]["quantity"] == 2
    assert q["constraints"]["max_total"] == 4000 and q["constraints"]["allergens"] == [
        "peanut"
    ]
    assert c.turn("no") == "declined"
    assert c.turn("yes") == "clarification"
    assert c.turn("preview") == "preview"
    other = Chat(live)
    assert other.http.get("/api/chat/" + c.cid).status_code == 404
    assert (
        other.http.post(
            "/api/chat",
            json={
                "client_message_id": str(uuid4()),
                "conversation_id": c.cid,
                "message": "yes",
            },
        ).status_code
        == 404
    )
    mid = uuid4()
    assert c.turn("yes", mid) == "placed"
    assert c.turn("yes", mid) == "placed"
    assert len(c.http.get("/api/orders").json()) == 1
    assert c.turn("track order") == "status"
    assert c.turn("cancel order") == "status"
    assert c.event("order")["status"] == "CANCELED"
    history = c.http.get("/api/chat/" + c.cid)
    assert "confirmation_id" not in history.text and "Demo address" not in history.text


def test_stale_and_high(chat):
    c = chat
    assert c.turn(ORDER) == "preview"
    item = c.event("preview")["quote"]["items"][0]
    assert (
        c.http.post("/api/cart/items", json={"dish_id": item["dish_id"]}).status_code
        == 200
    )
    assert c.turn("yes") == "stale"
    assert "place_order" not in c.names
    assert c.turn("make it six") == "preview"
    mid = uuid4()
    assert c.turn("yes", mid) == "preview" and c.event("preview")["stage"] == "second"
    assert c.turn("yes", mid) == "preview"
    assert not c.http.get("/api/orders").json()
    assert c.turn("yes") == "placed"


def test_adjust(chat):
    c = chat
    assert c.turn(ORDER) == "preview"
    assert c.turn("swap it for something milder") == "preview"
    assert c.event("candidates")["items"][0]["spice_level"] < 4
    assert c.turn("change budget to 4500") == "budget_approval"
    assert c.turn("yes") == "preview"
    assert c.event("preview")["quote"]["constraints"]["max_total"] == 4500
    assert c.turn("remove it") == "empty"
    assert c.turn("missing") == "unavailable"
    assert "add_to_cart" not in c.names
    assert c.turn("slow") == "MODEL_TIMEOUT"
    assert c.turn("invalid") == "INVALID_INTENT"


def test_budget_approval_and_retention(chat):
    c = chat
    assert c.http.patch("/api/profile", json={"budget": 100}).status_code == 200
    assert c.turn("recommend") == "suggestions"
    assert c.names == ["view_cart", "search_restaurants"]
    assert all(
        i["spice_level"] <= 2 and i["veg_type"] == "veg"
        for i in c.event("candidates")["items"]
    )
    assert c.turn(ORDER) == "budget_approval"
    assert c.turn("yes") == "preview"
    assert "place_order" not in c.names
    q = c.event("preview")["quote"]
    assert q["default_budget_overridden"]
    assert q["constraints"]["diet"] == "veg" and q["constraints"]["max_total"] == 500
    assert c.turn("make it two") == "BUDGET_EXCEEDED"
    assert c.turn("yes") == "clarification"
    assert not c.http.get("/api/orders").json()
    assert c.turn("missing dish") == "unavailable"
    assert "add_to_cart" not in c.names


def test_ambiguous_and_expired(chat, isolated):
    from sqlalchemy import func, update

    from app.models import Confirmation

    c = chat
    assert c.turn(ORDER) == "preview"
    with isolated() as db:
        db.execute(update(Confirmation).values(expires_at=func.clock_timestamp()))
        db.commit()
    assert c.turn("yes") == "stale"
    assert not c.http.get("/api/orders").json()
    menu = c.http.post(
        "/api/restaurants/" + c.http.get("/api/cart").json()["restaurant_id"] + "/menu",
        json={},
    ).json()["matches"]
    assert (
        c.http.post("/api/cart/items", json={"dish_id": menu[1]["dish_id"]}).status_code
        == 200
    )
    assert c.turn("make it two") == "clarification"
    assert c.names == ["view_cart"]
    assert c.turn("preview") == "preview"
    assert c.http.patch("/api/profile", json={"budget": 4900}).status_code == 200
    assert c.turn("yes") == "stale"
    assert "place_order" not in c.names


def test_retained_exclusions_and_sealed_history(chat, isolated, monkeypatch):
    from uuid import UUID

    from app.models import Conversation

    async def extract(message):
        if message == "vague":
            return Intent(action="clarify"), {}
        if message == ORDER:
            return await fake(message)
        return Intent(
            action="order",
            dish=message.removeprefix("Order ").split(" from ")[0],
            restaurant="Chaat Hub 1",
            diet="nonveg",
        ), {}

    monkeypatch.setattr("app.intent.extract", extract)
    c = chat
    assert c.turn("vague") == "clarification"
    assert c.turn(ORDER) == "preview"
    with isolated() as db:
        state = db.get(Conversation, UUID(c.cid)).state
        assert set(state["pending"]) == {"sealed"}
    for name in ("Chettinad Chicken", "Lemon Rice (Regular)"):
        assert c.turn(f"Order {name} from Chaat Hub 1") == "unavailable"
        assert "add_to_cart" not in c.names
        assert all(
            row["veg_type"] == "veg" and "peanut" not in row["allergens"]
            for row in c.event("candidates")["items"]
        )
    assert c.turn("yes") == "clarification"
    assert len(c.http.get("/api/cart").json()["items"]) == 1
    assert not c.http.get("/api/orders").json()
