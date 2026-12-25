"""Local network verification. Use pytest tests/test_mcp.py for automatic DB isolation."""

import argparse
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

NAMES = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
DATA = Path(__file__).resolve().parents[1] / "twiggy_genie_v1"


class SmokeFailure(Exception):
    """Only internal stage names, never server responses."""


def check(condition, stage):
    if not condition:
        raise SmokeFailure(stage)


def examples():
    restaurants = json.loads((DATA / "restaurants.json").read_text(encoding="utf8"))
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf8"))
    closed = next(r for r in restaurants if not r["is_open"])
    opened = {
        r["id"] for r in restaurants if r["is_open"] and r["city"] == closed["city"]
    }
    local = [d for d in dishes if d["restaurant_id"] in opened]
    safe = next(d for d in local if d["veg_type"] == "veg" and not d["allergens"])
    meat = next(d for d in local if d["veg_type"] == "nonveg")
    nut = next(
        d for d in local if d["veg_type"] == "veg" and "peanut" in d["allergens"]
    )
    unavailable = next(d for d in dishes if d["restaurant_id"] == closed["id"])
    return closed["city"], safe, meat, nut, unavailable


async def fresh(http, base, city):
    response = await http.post(
        base + "/api/eval/token",
        json={"city": city, "diet": "veg", "allergens": ["peanut"], "budget": 5000},
    )
    check(response.status_code == 200 and set(response.json()) == {"token"}, "eval")
    return response.json()["token"]


@asynccontextmanager
async def connected(base, token):
    async with (
        httpx.AsyncClient(
            headers={"Authorization": "Bearer " + token},
            trust_env=False,
            timeout=30,
            follow_redirects=False,
        ) as http,
        streamable_http_client(base + "/mcp", http_client=http) as (
            read,
            write,
            get_session_id,
        ),
        ClientSession(read, write) as client,
    ):
        init = await client.initialize()
        check(get_session_id() is None, "unexpected session")
        tools = (await client.list_tools()).tools
        check(len(tools) == 8 and {t.name for t in tools} == NAMES, "tools/list")
        validators = {}
        for t in tools:
            for schema in (t.inputSchema, t.outputSchema):
                check(
                    schema and schema.get("type") == "object" and t.description,
                    "schema",
                )
                Draft202012Validator.check_schema(schema)
            validators[t.name] = Draft202012Validator(t.outputSchema)
        print(
            "Initialized",
            init.protocolVersion,
            "tools/list",
            ", ".join(sorted(validators)),
            flush=True,
        )

        async def call(name, args=None, error=None):
            result = await client.call_tool(name, args or {})
            data = result.structuredContent
            check(
                data is not None and validators[name].is_valid(data),
                name + " outputSchema",
            )
            check(
                token not in result.model_dump_json()
                and '"description":' not in json.dumps(data),
                name + " redaction",
            )
            check(
                result.isError == bool(error)
                and (not error or data.get("code") == error),
                name + " " + (error or "success"),
            )
            return data

        yield call


async def run(base):
    print("Streamable HTTP", base + "/mcp", flush=True)
    city, safe, meat, nut, closed = examples()
    async with httpx.AsyncClient(trust_env=False, timeout=30) as http:
        a, b = await asyncio.gather(fresh(http, base, city), fresh(http, base, city))
        check(a != b, "distinct users")
        async with connected(base, a) as one, connected(base, b) as two:
            search = await one(
                "search_restaurants",
                {"city": city, "dish_name": safe["name"], "limit": 3},
            )
            check(0 < len(search["matches"]) <= 3, "bounded search")
            menu = await one("get_menu", {"restaurant_id": safe["restaurant_id"]})
            check(any(d["dish_id"] == safe["id"] for d in menu["matches"]), "menu")
            item = {"dish_id": safe["id"]}
            for d, code in [
                (closed, "RESTAURANT_CLOSED"),
                (meat, "DIET_VIOLATION"),
                (nut, "ALLERGEN_VIOLATION"),
            ]:
                await one("add_to_cart", {"dish_id": d["id"]}, code)
            await one(
                "add_to_cart",
                item
                | {
                    "constraints": {"max_total": safe["price"] - 1},
                    "override_default_budget": True,
                },
                "BUDGET_EXCEEDED",
            )
            await one("add_to_cart", item | {"quantity": 0}, "INVALID_QUANTITY")
            await one("add_to_cart", item | {"price": 1}, "INVALID_REQUEST")
            await one("view_cart", {"user_id": "forbidden"}, "INVALID_REQUEST")
            await one("place_order", {}, "CONFIRMATION_INVALID")
            await one("place_order", {"confirmation_id": 123}, "CONFIRMATION_INVALID")
            await one(
                "place_order", {"confirmation_id": "not-issued"}, "CONFIRMATION_INVALID"
            )
            print("PASS direct safety and malformed arguments", flush=True)
            await one("add_to_cart", item)
            left, right = await asyncio.gather(one("view_cart"), two("view_cart"))
            check(left["total"] == safe["price"] and not right["items"], "isolation")
            stale = await one("preview_order")
            await one("add_to_cart", item | {"operation": "set", "quantity": 2})
            await one(
                "place_order",
                {"confirmation_id": stale["confirmation_id"]},
                "CONFIRMATION_STALE",
            )
            await one("add_to_cart", item | {"operation": "remove"})
            await one("add_to_cart", item)
            quote = await one("preview_order")
            approval = {"confirmation_id": quote["confirmation_id"]}
            await two("place_order", approval, "CONFIRMATION_INVALID")
            placed = await one("place_order", approval)
            check(placed["status"] == "PLACED", "placement")
            order = {"order_id": placed["order_id"]}
            await one("place_order", approval, "CONFIRMATION_USED")
            await two("track_order", order, "ORDER_NOT_FOUND")
            await two("cancel_order", order, "ORDER_NOT_FOUND")
            check(
                (await one("track_order", order))["order_id"] == order["order_id"],
                "tracking",
            )
            check((await one("cancel_order", order))["status"] == "CANCELED", "cancel")
            print(
                "PASS stale, foreign, replay, concurrent isolation, placement, tracking and cancel",
                flush=True,
            )
            await two("add_to_cart", item | {"quantity": 2000 // safe["price"] + 1})
            first = await two("preview_order")
            second = await two(
                "place_order", {"confirmation_id": first["confirmation_id"]}
            )
            check(
                second["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
                and second["confirmation_id"] != first["confirmation_id"]
                and "order_id" not in second,
                "second challenge",
            )
            check((await two("view_cart"))["total"] > 2000, "pending")
            receipt = await two(
                "place_order", {"confirmation_id": second["confirmation_id"]}
            )
            check(receipt["status"] == "PLACED", "second approval")
            print("PASS high-value second challenge and structured results", flush=True)
        for token in (a, b):
            response = await http.post(
                base + "/api/auth/logout", headers={"Authorization": "Bearer " + token}
            )
            check(response.status_code == 204, "logout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    opts = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(run(f"http://127.0.0.1:{opts.port}"))
    except Exception as exc:  # noqa: BLE001 - never print arbitrary client errors
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        print(
            "FAILED",
            type(exc).__name__,
            str(exc) if isinstance(exc, SmokeFailure) else "",
        )
        raise SystemExit(1) from None
