"""One bounded graph execution per authenticated turn. No model-controlled placement."""

import asyncio
import re
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Literal, TypedDict
from uuid import UUID

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError

from . import intent as provider
from .contracts import Limits
from .intent import Intent
from .meals import optimize
from .rules import merge

MAX_CALLS = 9
YES = {
    "yes",
    "yes please",
    "confirm",
    "confirm order",
    "place it",
    "place order",
    "i confirm",
    "approve",
}
NO = {
    "no",
    "no thanks",
    "decline",
    "don't order",
    "do not order",
    "cancel preview",
    "never mind",
}
NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class Memory(BaseModel):
    limits: Limits = Field(default_factory=Limits)
    candidates: list[dict] = Field(default_factory=list)
    cart_version: int = 0
    profile_version: int = 0
    pending: dict | None = None
    stage: Literal["none", "first", "second", "budget"] = "none"
    last_order: str | None = None
    last_search: dict = Field(default_factory=dict)
    meals: list[dict] = Field(default_factory=list)


class Turn(BaseModel):
    conversation_id: UUID
    owner: UUID
    message: str
    memory: Memory
    default_budget: int = 500
    history: dict = Field(default_factory=dict)
    cart: dict = Field(default_factory=dict)
    intent: Intent | None = None
    calls: int = 0
    attempts: int = 0
    outcome: str = "clarification"
    change: dict | None = None
    choice: dict | None = None
    target: dict | None = None
    next_node: str = END


class State(TypedDict):
    turn: Turn


def clean(text):
    return " ".join(text.casefold().strip(" .!?").split())


def route(text):
    if "?" in text and clean(text) in YES:
        return "uncertain"
    text = clean(text)
    if text in YES:
        return "yes"
    if text in NO:
        return "no"
    if text in {"preview", "preview order", "review cart", "checkout", "check out"}:
        return "preview"
    if text in {"cart", "view cart", "show cart", "show my cart"}:
        return "cart"
    if re.fullmatch(
        r"(?:track|cancel)(?: my| the| last)?(?: last)? order(?: [a-f0-9-]{36})?", text
    ):
        return text.split()[0]
    if text in {"track", "status", "order status", "where is my order"}:
        return "track"
    if text == "cancel":
        return "no"
    return "interpret"


def local_intent(text):
    text = re.sub(r"^(?:yes|confirm)[, ]+(?:but |and )?", "", clean(text))
    match = re.fullmatch(
        r"(?:make (?:it|that)|set (?:it|quantity) to|change (?:it|quantity) to) (\w+)",
        text,
    )
    if match:
        value = match[1]
        count = NUMBERS.get(
            value, int(value) if value.isdecimal() and len(value) <= 3 else 0
        )
        return (
            Intent(action="set", quantity=count)
            if 1 <= count <= 50
            else Intent(action="clarify")
        )
    if text == "compare two-dish meals":
        return Intent(action="combo")
    if text in {"remove it", "remove that", "remove", "delete it"}:
        return Intent(action="remove")
    if re.fullmatch(
        r"(?:swap|replace|make|change) (?:it|that)(?: (?:for|to|with) (?:a |something )?)? *(?:less spicy|milder|lower spice|lower-spice|mild)",
        text,
    ):
        return Intent(action="swap", spice="lower")
    return None


def discovery_intent(x):
    """Normalize category searches without granting permission to mutate."""
    if x.action not in {"recommend", "order", "search"}:
        return x
    if x.dish and clean(x.dish) in {"dessert", "desserts", "sweets"}:
        return x.model_copy(
            update={
                "dish": None,
                "cuisine": x.cuisine or "Desserts",
                "action": "recommend",
            }
        )
    if not x.dish and any(
        (
            x.diet,
            x.allergens,
            x.max_total,
            x.max_eta_minutes,
            x.cuisine,
            x.spice,
            x.restaurant,
        )
    ):
        return x.model_copy(update={"action": "recommend"})
    return x


def ranked(rows, phrase, budget=None, quantity=1):
    def key(row):
        name = clean(row["dish_name"])
        return (
            budget is not None and row["price"] * quantity > budget,
            name != clean(phrase or ""),
            -row["rating"],
            -row["dish_rating"],
            row["eta_minutes"],
            row["price"],
            row["restaurant_id"],
            row["dish_id"],
        )

    return sorted(rows, key=key)


def emit(kind, **data):
    get_stream_writer()({"event": kind, "data": data})


def public(data):
    if isinstance(data, list):
        return [public(x) for x in data]
    if isinstance(data, dict):
        return {
            k: public(v)
            for k, v in data.items()
            if k not in {"address", "confirmation_id", "token", "description"}
        }
    return data


class StopTurn(Exception):
    pass


def tell(t, text, outcome="clarification"):
    t.outcome = outcome
    emit("message", text=text)
    return END


def clear(mem):
    mem.pending = None
    mem.stage = "none"


def line(item):
    return {"dish_id": item["dish_id"], "quantity": item["quantity"]}


def target_for(items, name):
    options = [
        i
        for i in items
        if not name
        or clean(name) in clean(i.get("name", ""))
        or i["dish_id"].lower() == clean(name)
    ]
    return options[0] if len(options) == 1 else None


class Flow:
    def __init__(self, client):
        self.client = client

    async def call(self, t, name, **args):
        if t.calls >= MAX_CALLS:
            raise StopTurn("TOOL_LIMIT")
        t.calls += 1
        emit("tool-start", name=name, index=t.calls)
        start = perf_counter()
        try:
            async with asyncio.timeout(25):
                response = await self.client.call_tool(name, args)
            result = response.structuredContent
            if not isinstance(result, dict):
                raise StopTurn("INVALID_TOOL_RESULT")
        except Exception as exc:
            emit(
                "tool-completed",
                name=name,
                index=t.calls,
                duration_ms=round((perf_counter() - start) * 1000),
                code="TRANSPORT_ERROR",
            )
            raise StopTurn("TRANSPORT_ERROR") from exc
        safe = public(result)
        if "matches" in safe:
            safe["matches"] = safe["matches"][:5]
        emit(
            "tool-completed",
            name=name,
            index=t.calls,
            duration_ms=round((perf_counter() - start) * 1000),
            code=result.get("code", "OK"),
            result=safe,
        )
        if response.isError:
            code = result.get("code", "TOOL_ERROR")
            emit("guardrail", code=code)
            raise StopTurn(code)
        return result

    async def load(self, t):
        t.cart = await self.call(t, "view_cart")
        return "decide"

    async def decide(self, t):
        m = t.memory
        action = route(t.message)
        previous = m.pending
        stage = m.stage
        clear(m)
        stale = (m.cart_version, m.profile_version) != (
            t.cart["cart_version"],
            t.cart["profile_version"],
        )
        m.cart_version = t.cart["cart_version"]
        m.profile_version = t.cart["profile_version"]
        m.limits = merge(m.limits, Limits(**t.cart["constraints"]))
        choices, m.meals = m.meals, []
        if match := re.fullmatch(r"add meal ([1234])", clean(t.message)):
            index = int(match[1]) - 1
            if stale or t.cart["items"] or index >= len(choices):
                return tell(t, "Please compare meals again with an empty cart.")
            t.change = choices[index]
            return "mutate"
        if action == "uncertain":
            return tell(t, "I haven't placed an order. Would you like a fresh preview?")
        if action == "no":
            return tell(
                t, "I won't place an order. Your cart is unchanged.", "declined"
            )
        if action == "yes":
            if not previous:
                return tell(
                    t,
                    "There is no pending approval. Would you like to review the cart?",
                )
            if stale:
                raise StopTurn("CONFIRMATION_STALE")
            if datetime.fromisoformat(previous["expires_at"]) <= datetime.now(UTC):
                raise StopTurn("CONFIRMATION_EXPIRED")
            if stage == "budget":
                t.change = previous["change"]
                if "max_total" in previous:
                    if not t.change:
                        m.limits.max_total = previous["max_total"]
                        return tell(
                            t,
                            "Budget updated. What would you like to order?",
                            "budget_updated",
                        )
                    t.change["constraints"] = m.limits.model_dump(exclude_none=True) | {
                        "max_total": previous["max_total"]
                    }
                return "mutate"
            if stage in ("first", "second"):
                m.stage = stage
                m.pending = previous
                return "place"
        if action in {"track", "cancel"}:
            return "status"
        if action == "cart":
            return tell(t, "Here is your current cart.", "cart")
        if action == "preview":
            if not t.cart["items"]:
                return tell(t, "What would you like to add?")
            if merge(Limits(**t.cart["constraints"]), m.limits) != merge(
                Limits(**t.cart["constraints"]), Limits()
            ):
                t.change = {"items": [line(i) for i in t.cart["items"]]}
                return "mutate"
            return "preview"
        cap = re.fullmatch(
            r"(?:change|raise|increase|set|lower) (?:my |the )?(?:hard )?budget (?:to )?(?:rs\.? ?|₹)?(\d{1,8})",
            clean(t.message),
        )
        if cap and 0 < int(cap[1]) <= 21474836:
            amount = int(cap[1])
            old = t.cart["constraints"].get("max_total")
            change = (
                {"items": [line(i) for i in t.cart["items"]]} if t.cart["items"] else {}
            )
            if old:
                change["approved_previous_max_total"] = old
            return self.budget_prompt(
                t,
                change,
                f"Change your hard budget to INR {amount}? This will not place an order.",
                amount,
            )
        select = re.fullmatch(
            r"(?:order|add|choose|pick) (?:the |option )?(first|second|third|[1-5]|d\d{4})(?: one)?",
            clean(t.message),
        )
        if select:
            choice = select[1]
            index = {"first": "1", "second": "2", "third": "3"}.get(choice, choice)
            t.choice = next(
                (
                    x
                    for i, x in enumerate(m.candidates, 1)
                    if str(i) == index or x["dish_id"].lower() == index
                ),
                None,
            )
            if not t.choice:
                return tell(t, "Which available dish would you like?")
            t.intent = Intent(action="order", quantity=m.last_search.get("quantity", 1))
            return "menu"
        return "interpret"

    def budget_prompt(self, t, change, text, amount=None):
        t.memory.stage = "budget"
        t.memory.pending = {
            "change": change,
            "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
        }
        if amount:
            t.memory.pending["max_total"] = amount
        return tell(t, text, "budget_approval")

    async def interpret(self, t):
        t.intent = local_intent(t.message)
        if not t.intent:
            start = perf_counter()
            usage = {"cost": None}
            try:
                async with asyncio.timeout(22):
                    parsed, usage = await provider.extract(t.message)
                t.intent = Intent.model_validate(parsed)
            except TimeoutError as exc:
                raise StopTurn("MODEL_TIMEOUT") from exc
            except ValidationError as exc:
                raise StopTurn("INVALID_INTENT") from exc
            except Exception as exc:
                raise StopTurn("MODEL_UNAVAILABLE") from exc
            finally:
                emit(
                    "model", duration_ms=round((perf_counter() - start) * 1000), **usage
                )
        return "plan"

    async def plan(self, t):
        x = t.intent = discovery_intent(t.intent)
        m = t.memory
        text = clean(t.message)
        try:
            extra = Limits(
                diet=x.diet,
                allergens=x.allergens,
                max_total=x.max_total,
                max_eta_minutes=x.max_eta_minutes,
            )
        except ValidationError as exc:
            raise StopTurn("INVALID_CONSTRAINT") from exc
        m.limits = merge(m.limits, extra)
        if x.city and t.cart.get("city") != x.city:
            raise StopTurn("CITY_MISMATCH")
        if x.action == "combo":
            if t.cart["items"]:
                return tell(
                    t,
                    "Meal comparisons start with an empty cart. Your cart is unchanged.",
                )
            if x.dish or x.spice == "lower":
                return tell(
                    t,
                    "Try a two-dish combo with a cuisine, budget or spice preference.",
                )
            return "combo"
        if x.action == "clarify":
            return tell(t, "Which dish or cuisine would you like?")
        if x.action in ("set", "remove", "swap"):
            items = t.cart["items"]
            name = x.target or (x.dish if x.action != "swap" else None)
            t.target = target_for(items, name)
            if not t.target:
                return tell(
                    t,
                    "Which item should I change?"
                    if items
                    else "Which dish would you like to add?",
                )
            if x.action != "swap":
                if x.action == "set" and x.quantity is None:
                    return tell(t, "How many would you like?")
                t.change = {
                    "dish_id": t.target["dish_id"],
                    "operation": x.action,
                    "quantity": x.quantity or 1,
                }
                return "mutate"
        if x.action == "order" and not x.dish:
            return tell(t, "Which dish should I add?")
        if x.action == "order" and re.search(r"\bfrom\b", text) and not x.restaurant:
            return tell(t, "Which exact restaurant should I use?")
        if (
            x.action in {"order", "swap"}
            and x.restaurant
            and clean(x.restaurant) not in text
        ):
            return tell(t, "Which exact restaurant should I use?")
        if x.action == "swap" and not x.dish and not x.spice:
            return tell(t, "Which replacement dish would you like?")
        if x.action in ("order", "swap") and x.dish and clean(x.dish) not in text:
            return tell(t, "What exact dish should I look for?")
        if not any((x.dish, x.restaurant, x.cuisine, x.spice, x.action == "recommend")):
            return tell(t, "What dish or cuisine should I search for?")
        return "discover"

    async def combo(self, t):
        x, m = t.intent, t.memory
        cap = min(t.default_budget, m.limits.max_total or t.default_budget)
        quantity = x.quantity or 1
        args = m.limits.model_dump(exclude_none=True)
        args.update(
            max_total=cap,
            quantity=quantity,
            limit=100,
            min_spice=4 if x.spice == "spicy" else 0,
            max_spice=2 if x.spice == "mild" else 5,
        )
        if x.cuisine:
            args["cuisine"] = x.cuisine
        if x.restaurant:
            args["restaurant_name"] = x.restaurant
        rows = []
        for offset in range(0, 500, 100):
            result = await self.call(t, "search_restaurants", **args, offset=offset)
            rows.extend(result["matches"])
            if len(rows) >= result["count"]:
                break
        if x.restaurant:
            rows = [
                r for r in rows if clean(r["restaurant_name"]) == clean(x.restaurant)
            ]
        choices = optimize(rows, quantity, cap, m.limits.max_eta_minutes, t.history)
        m.candidates = []
        if not choices:
            return tell(
                t,
                "No two distinct eligible dishes fit together under these limits. Your cart is unchanged.",
                "unavailable",
            )
        m.meals = [
            {
                "items": [
                    {"dish_id": d["dish_id"], "quantity": quantity} for d in c["items"]
                ]
            }
            for c in choices
        ]
        emit("meals", options=choices, cap=cap)
        return tell(
            t,
            f"Each pair uses one open restaurant and fits ₹{cap} with your diet, exclusions and time limit applied. Ranked by variety, ratings and eligible order history when available. Choose a pair to preview.",
            "meals",
        )

    async def discover(self, t):
        x = t.intent
        m = t.memory
        args = m.limits.model_dump(exclude_none=True)
        args.update(limit=100, quantity=x.quantity or 1)
        if x.action == "swap":
            args["quantity"] = x.quantity or t.target["quantity"]
            menu = await self.call(t, "get_menu", restaurant_id=t.cart["restaurant_id"])
            old = next(
                (d for d in menu["matches"] if d["dish_id"] == t.target["dish_id"]),
                None,
            )
            if not old:
                raise StopTurn("ITEM_UNAVAILABLE")
            if x.spice == "lower":
                if not old["spice_level"]:
                    return tell(
                        t,
                        "That item is already at the lowest spice level.",
                        "unavailable",
                    )
                args["max_spice"] = old["spice_level"] - 1
            args["restaurant_name"] = t.cart["restaurant_name"]
        if x.dish:
            args["dish_name"] = x.dish
        if x.restaurant:
            args["restaurant_name"] = x.restaurant
        if x.cuisine:
            args["cuisine"] = x.cuisine
        if x.spice == "mild":
            args["max_spice"] = 2
        if x.spice == "spicy":
            args["min_spice"] = 4
        m.last_search = args
        rows = (await self.call(t, "search_restaurants", **args))["matches"]
        if t.target:
            rows = [
                r
                for r in rows
                if r["restaurant_id"] == t.cart["restaurant_id"]
                and r["dish_id"] != t.target["dish_id"]
            ]
        if x.restaurant:
            rows = [
                r for r in rows if clean(x.restaurant) == clean(r["restaurant_name"])
            ]
        if not rows:
            raise StopTurn("NO_MATCH")
        m.candidates = ranked(rows, x.dish, t.default_budget, args["quantity"])[:5]
        emit("candidates", items=m.candidates)
        if x.action in ("search", "recommend"):
            return tell(
                t, "Here are eligible options. Which one would you like?", "suggestions"
            )
        best = m.candidates[0]
        if x.dish and clean(best["dish_name"]) != clean(x.dish):
            return tell(
                t,
                "I found related dishes, but no exact match. Which option would you like?",
            )
        if (
            x.action == "order"
            and not x.restaurant
            and len(
                {
                    r["restaurant_id"]
                    for r in rows
                    if clean(r["dish_name"]) == clean(x.dish)
                }
            )
            > 1
        ):
            return tell(t, "Which restaurant should I use?")
        t.choice = best
        return "menu"

    async def menu(self, t):
        c = t.choice
        args = {**t.memory.last_search, **t.memory.limits.model_dump(exclude_none=True)}
        rows = (
            await self.call(t, "get_menu", restaurant_id=c["restaurant_id"], **args)
        )["matches"]
        if c not in rows:
            raise StopTurn("ITEM_UNAVAILABLE")
        x = t.intent
        if x.action == "swap":
            counts = {i["dish_id"]: i["quantity"] for i in t.cart["items"]}
            old = counts.pop(t.target["dish_id"])
            counts[c["dish_id"]] = counts.get(c["dish_id"], 0) + (x.quantity or old)
            t.change = {
                "items": [{"dish_id": k, "quantity": v} for k, v in counts.items()]
            }
        else:
            t.change = {"dish_id": c["dish_id"], "quantity": x.quantity or 1}
        return "mutate"

    async def mutate(self, t):
        m = t.memory
        change = {"constraints": m.limits.model_dump(exclude_none=True)} | t.change
        t.cart = await self.call(
            t,
            "add_to_cart",
            **change,
            expected_version=m.cart_version,
        )
        if t.cart["items"]:
            m.limits = Limits(**t.cart["constraints"])
        m.cart_version = t.cart["cart_version"]
        m.profile_version = t.cart["profile_version"]
        m.candidates = []
        if not t.cart["items"]:
            return tell(t, "Your cart is empty.", "empty")
        return "preview"

    async def preview(self, t):
        return self.present(
            t,
            await self.call(t, "preview_order", expected_version=t.memory.cart_version),
        )

    def present(self, t, result):
        m = t.memory
        q = result["quote"]
        m.pending = {
            "confirmation_id": result["confirmation_id"],
            "expires_at": result["expires_at"],
        }
        m.cart_version = q["cart_version"]
        m.profile_version = q["profile_version"]
        m.stage = (
            "second"
            if result["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
            else "first"
        )
        emit("preview", stage=m.stage, **public(result))
        names = ", ".join(f"{i['quantity']} x {i['name']}" for i in q["items"])
        question = (
            "This exceeds INR 2,000. Confirm again?"
            if m.stage == "second"
            else "Confirm this simulated order?"
        )
        return tell(
            t,
            f"{q['restaurant_name']}: {names}. INR {q['total']:.2f}, estimated {q['eta_minutes']} min. {question}",
            "preview",
        )

    async def place(self, t):
        if (
            route(t.message) != "yes"
            or t.memory.stage not in ("first", "second")
            or not t.memory.pending
        ):
            raise StopTurn("APPROVAL_REQUIRED")
        key = t.memory.pending["confirmation_id"]
        clear(t.memory)
        result = await self.call(t, "place_order", confirmation_id=key)
        if result.get("code") == "HIGH_VALUE_CONFIRMATION_REQUIRED":
            return self.present(t, result)
        t.memory.last_order = result["order_id"]
        t.memory.limits = Limits()
        t.memory.candidates = []
        emit("order", **public(result))
        return tell(t, "Simulated order placed.", "placed")

    async def status(self, t):
        last = clean(t.message).split()[-1]
        key = last if len(last) == 36 else t.memory.last_order
        if not key:
            return tell(t, "Which order ID should I use?")
        result = await self.call(t, route(t.message) + "_order", order_id=key)
        emit("order", **public(result))
        return tell(t, "Order status: " + result["status"], "status")

    async def recover(self, t):
        t.attempts += 1
        t.cart = await self.call(t, "view_cart")
        if t.outcome == "NO_MATCH" or t.outcome in {
            "RESTAURANT_CLOSED",
            "ITEM_UNAVAILABLE",
        }:
            args = {
                k: v
                for k, v in t.memory.last_search.items()
                if k
                not in {"dish_name", "restaurant_name", "cuisine", "offset", "limit"}
            }
            rows = (
                await self.call(
                    t,
                    "search_restaurants",
                    **(args | t.memory.limits.model_dump(exclude_none=True)),
                    limit=10,
                )
            )["matches"]
            t.memory.candidates = ranked(rows, None)[:5]
            t.memory.last_search = args
            emit("candidates", items=t.memory.candidates)
            return tell(
                t,
                "No exact available match. Would you like one of these alternatives?"
                if rows
                else "No eligible match. What other dish should I look for?",
                "unavailable",
            )
        return tell(
            t,
            "Your quote or cart changed. Review the cart and request a new preview.",
            "stale",
        )


def graph(client):
    flow = Flow(client)
    builder = StateGraph(State)

    def wrap(fn):
        async def step(state):
            t = state["turn"]
            try:
                t.next_node = await fn(t)
            except StopTurn as exc:
                code = str(exc)
                clear(t.memory)
                t.outcome = code
                if code.startswith("CONFIRMATION_") and fn.__name__ == "decide":
                    emit("guardrail", code=code)
                if code == "DEFAULT_BUDGET_OVERRIDE_REQUIRED" and t.change:
                    t.next_node = flow.budget_prompt(
                        t,
                        t.change | {"override_default_budget": True},
                        "This exceeds your profile budget. Approve this cart edit only?",
                    )
                elif not t.attempts and code in {
                    "NO_MATCH",
                    "ITEM_UNAVAILABLE",
                    "RESTAURANT_CLOSED",
                    "VERSION_CONFLICT",
                    "CONFIRMATION_STALE",
                    "CONFIRMATION_EXPIRED",
                }:
                    t.next_node = "recover"
                else:
                    emit("error", code=code)
                    t.next_node = tell(
                        t,
                        "I couldn't complete that request. Please check your cart or order history before retrying.",
                        code,
                    )
            return {"turn": t}

        return step

    for name in (
        "load",
        "decide",
        "interpret",
        "plan",
        "combo",
        "discover",
        "menu",
        "mutate",
        "preview",
        "place",
        "status",
        "recover",
    ):
        builder.add_node(name, wrap(getattr(flow, name)))
        builder.add_conditional_edges(name, lambda state: state["turn"].next_node)
    builder.add_edge(START, "load")
    return builder.compile()
