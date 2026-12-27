"""Owner-authorized public smoke using a fresh evaluator only."""

import argparse
import asyncio
import json
import logging
from time import perf_counter
from uuid import uuid4

import httpx

from mcp_smoke import connected

BASE = "https://twiggy-genie-okl7.onrender.com"


async def main(approve):
    async with httpx.AsyncClient(
        base_url=BASE, trust_env=False, timeout=150, follow_redirects=False
    ) as http:
        for path in ["/health", "/ready", "/docs", "/", "/openapi.json"]:
            start = perf_counter()
            r = await http.get(path)
            print(path, r.status_code, round(perf_counter() - start, 3), flush=True)
            r.raise_for_status()
        for method, path in [
            ("POST", "/mcp"),
            ("GET", "/api/events"),
            ("POST", "/api/chat"),
        ]:
            assert (await http.request(method, path, json={})).status_code == 401
        print("unauthenticated MCP, events and chat rejected", flush=True)
        r = await http.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500},
        )
        token = r.raise_for_status().json()["token"]
        http.headers["Authorization"] = "Bearer " + token
        try:
            async with connected(BASE, token) as call:
                async with http.stream("GET", "/api/events") as stream:
                    stream.raise_for_status()
                    lines = stream.aiter_lines()

                    async def state():
                        async with asyncio.timeout(45):
                            async for line in lines:
                                if line.startswith("data: "):
                                    assert "address" not in line and token not in line
                                    return json.loads(line[6:])
                        raise RuntimeError("No state")

                    first = await state()
                    assert not first["cart"]["items"] and not first["orders"]
                    await call(
                        "place_order",
                        {"confirmation_id": "invalid"},
                        error="CONFIRMATION_INVALID",
                    )
                    await call("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    second = await state()
                    assert (
                        second["cart"]["cart_version"] > first["cart"]["cart_version"]
                    )
                    preview = await call("preview_order")
                    assert (
                        preview["code"] == "CONFIRMATION_REQUIRED"
                        and preview["quote"]["total"] == 343
                    )
                    assert not (await http.get("/api/orders")).json()
                    print(
                        "state SSE external update and MCP preview passed", flush=True
                    )
                # The normal check stops at preview. Explicit opt-in controls this simulation.
                async with http.stream(
                    "POST",
                    "/api/chat",
                    json={"message": "view cart", "client_message_id": str(uuid4())},
                ) as chat:
                    chat.raise_for_status()
                    events = [
                        line[7:]
                        async for line in chat.aiter_lines()
                        if line.startswith("event: ")
                    ]
                    assert "tool-completed" in events and events[-1] == "completion"
                    print("chat SSE passed", flush=True)
                if approve:
                    receipt = await call(
                        "place_order", {"confirmation_id": preview["confirmation_id"]}
                    )
                    ref = {"order_id": receipt["order_id"]}
                    assert (
                        receipt["status"] == "PLACED"
                        and receipt["quote"] == preview["quote"]
                    )
                    assert (await call("track_order", ref))["order_id"] == ref[
                        "order_id"
                    ]
                    assert (await call("cancel_order", ref))["status"] == "CANCELED"
                    print(
                        "Explicit simulation approved, tracked and canceled", flush=True
                    )
                else:
                    await call(
                        "add_to_cart", {"operation": "remove", "dish_id": "D0001"}
                    )
                assert not (await call("view_cart"))["items"]
        finally:
            logout = await http.post("/api/auth/logout")
            print("logout", logout.status_code, flush=True)
            logout.raise_for_status()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--approve-simulation", action="store_true")
        asyncio.run(main(parser.parse_args().approve_simulation))
    except Exception as exc:  # noqa: BLE001 - never serialize transport errors
        print("Public smoke failed", type(exc).__name__)
        raise SystemExit(1) from None
