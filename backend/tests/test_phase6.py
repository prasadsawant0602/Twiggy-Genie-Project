import asyncio
import json
from datetime import timedelta

import httpx
from chat_helpers import Chat, setup
from sqlalchemy import select

from app.auth import digest
from app.chat import record
from app.meals import optimize, preferences
from app.models import AuthToken, Order
from mcp_smoke import connected


def test_optimizer():
    rows = [
        {
            "dish_id": str(i),
            "dish_name": name,
            "price": price,
            "eta_minutes": eta,
            "dish_rating": 4,
            "rating": 4,
            "restaurant_id": shop,
            "cuisine": "South",
        }
        for i, (name, price, eta, shop) in enumerate(
            [
                ("Dosa", 100, 15, "A"),
                ("Dosa (Large)", 90, 15, "A"),
                ("Idli", 60, 18, "A"),
                ("Rice", 40, 45, "A"),
                ("Soup", 5, 10, "B"),
            ]
        )
    ]
    result = optimize(rows, 2, 300, 20, {})
    assert result == optimize(rows[::-1], 2, 300, 20, {})
    assert (
        len(result) == 1
        and result[0]["total"] == 300
        and result[0]["eta_minutes"] == 18
    )
    assert not result[0]["repeated"]
    sweets = [
        rows[0] | {"dish_name": "Rasmalai", "dish_rating": 4.5},
        rows[1] | {"dish_name": "Gulab Jamun", "dish_rating": 4.5},
    ]
    assert any(
        d["dish_name"] == "Idli"
        for d in optimize([*sweets, rows[2]], 1, 500, 20, {})[0]["items"]
    )
    assert not optimize(rows, 2, 299, 20, {})
    assert not optimize(rows, 1, 500, 16, {})
    assert optimize(rows, 1, 500, 20, {"dishes": {"0": 1}})[0]["repeated"] == ["Dosa"]


def test_owner_wake_and_disconnect():
    from app.events import changed, subscribe

    async def scenario():
        with subscribe("other") as other:
            with subscribe("one") as first, subscribe("one") as second:
                await asyncio.to_thread(changed, "one")
                await asyncio.wait_for(asyncio.gather(first.wait(), second.wait()), 1)
                assert not other.is_set()
                first.clear()
                second.clear()
            changed("one")
            await asyncio.sleep(0)
            assert not first.is_set() and not second.is_set()

    asyncio.run(scenario())


def test_logs(caplog):
    with caplog.at_level("INFO", logger="uvicorn.error"):
        record(
            "r",
            "c",
            {
                "event": "tool-completed",
                "data": {
                    "name": "view_cart",
                    "duration_ms": 1,
                    "code": "OK",
                    "result": {"address": "private"},
                    "token": "private",
                },
            },
        )
    assert "private" not in caplog.text
    assert "view_cart" in caplog.text


def test_meal_mcp(live, isolated, monkeypatch):
    from app.intent import Intent

    setup(isolated)
    c = Chat(live)

    async def combo(_):
        return Intent(
            action="combo",
            diet="jain",
            allergens=["peanut"],
            quantity=2,
            max_total=2500,
            max_eta_minutes=110,
        ), {}

    monkeypatch.setattr("app.intent.extract", combo)
    assert c.turn("Suggest two Jain dishes twice each") == "meals"
    pair = c.event("meals")["options"][0]
    assert all(
        d["jain_friendly"] and "peanut" not in d["allergens"] for d in pair["items"]
    )
    assert pair["total"] <= 2500 and pair["eta_minutes"] <= 110
    assert c.turn("add meal 1") == "preview"
    quote = c.event("preview")["quote"]
    assert (
        quote["total"] == pair["total"] and quote["eta_minutes"] == pair["eta_minutes"]
    )
    assert [i["quantity"] for i in quote["items"]] == [2, 2]
    assert "place_order" not in c.names
    c.http.close()


def test_events_mcp(live, isolated):
    setup(isolated)
    a, b = Chat(live), Chat(live)
    base = str(a.http.base_url).rstrip("/")
    token = a.http.headers["authorization"].split()[1]

    def owner(c):
        with isolated() as db:
            return db.get(
                AuthToken, digest(c.http.headers["authorization"].split()[1])
            ).user_id

    first, second = owner(a), owner(b)

    async def scenario():
        async def state(lines):
            async with asyncio.timeout(40):
                async for line in lines:
                    if line.startswith("data: "):
                        assert "address" not in line and token not in line
                        return json.loads(line[6:])
            raise AssertionError("missing state")

        async with (
            httpx.AsyncClient(
                base_url=base, headers=a.http.headers, timeout=45, trust_env=False
            ) as http,
            connected(base, token) as call,
        ):
            async with http.stream("GET", "/api/events") as response:
                assert response.status_code == 200
                lines = response.aiter_lines()
                before = await state(lines)
                await call("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                after = await state(lines)
                assert after["cart"]["cart_version"] > before["cart"]["cart_version"]
                assert after["checks"]["open"] and after["checks"]["remaining"] == 4657
                assert after["cart"]["items"][0]["quantity"] == 1
            assert await asyncio.to_thread(a.turn, "preview") == "preview"
            await call("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            assert await asyncio.to_thread(a.turn, "yes") == "stale"
            async with http.stream("GET", "/api/events") as response:
                lines = response.aiter_lines()
                assert (await state(lines))["cart"]["items"][0]["quantity"] == 2
                challenge = await call("preview_order")
                result = await call(
                    "place_order", {"confirmation_id": challenge["confirmation_id"]}
                )
                placed = await state(lines)
                assert not placed["cart"]["items"]
                assert placed["orders"][0]["order_id"] == result["order_id"]
                assert placed["orders"][0]["status"] == "PLACED"
                assert (await state(lines))["orders"][0]["status"] == "ACCEPTED"
                with isolated() as db:
                    order = db.scalar(select(Order).where(Order.user_id == first))
                    order.placed_at -= timedelta(seconds=125)
                    db.commit()
            async with http.stream("GET", "/api/events") as response:
                delivered = (await state(response.aiter_lines()))["orders"][0]
                assert (
                    delivered["status"] == "DELIVERED"
                    and len(delivered["history"]) == 5
                )
            async with http.stream(
                "GET", "/api/events", headers=b.http.headers
            ) as response:
                other = await state(response.aiter_lines())
                assert not other["cart"]["items"] and not other["orders"]
            with isolated() as db:
                assert preferences(db, first)["dishes"] == {"D0001": 1}
                assert preferences(db, second) == {}
            async with http.stream("GET", "/api/events") as response:
                lines = response.aiter_lines()
                await state(lines)
                await http.post("/api/auth/logout")
                assert await state(lines) == {}
            assert (await http.get("/api/events")).status_code == 401

    try:
        asyncio.run(scenario())
    finally:
        a.http.close()
        b.http.close()
