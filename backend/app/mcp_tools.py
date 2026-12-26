"""Stateless SDK adapter. All pricing, eligibility and writes live in Phase 2."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter
from uuid import UUID, uuid4

from anyio import to_thread
from mcp import types
from mcp.server.lowlevel import Server
from pydantic import Field, RootModel, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from . import commerce, orders
from .contracts import (
    Basket,
    BlockedCart,
    CartRevision,
    Challenge,
    Mutation,
    Place,
    Receipt,
    Results,
    Search,
    Version,
)
from .rules import Rejected
from .schemas import Request


class CartInput(RootModel[Mutation | CartRevision]):
    @classmethod
    def model_json_schema(cls, **kwargs):
        schema = super().model_json_schema(**kwargs)
        schema["type"] = "object"
        schema["properties"] = {
            **schema["$defs"]["Mutation"]["properties"],
            **schema["$defs"]["CartRevision"]["properties"],
        }
        schema["properties"]["expected_version"] = schema["$defs"]["Mutation"][
            "properties"
        ]["expected_version"]
        return schema


class Menu(Search):
    restaurant_id: str = Field(
        pattern=r"^R[0-9]{3}$", description="Original restaurant ID from search."
    )


class OrderRef(Request):
    order_id: UUID = Field(description="Order UUID from a successful placement.")


class Failure(Request):
    code: str = Field(
        description="Machine-readable tool error. Check order history after an ambiguous transport failure."
    )


@dataclass(frozen=True)
class Operation:
    description: str
    inputs: type[Request]
    outputs: TypeAdapter
    run: Callable

    def definition(self, name):
        result = self.outputs.json_schema(mode="serialization")
        result.update(type="object", description=self.description)
        schema = self.inputs.model_json_schema()
        schema["description"] = self.description
        return types.Tool(
            name=name,
            description=self.description,
            inputSchema=schema,
            outputSchema=result,
        )


TOOLS = {
    "search_restaurants": Operation(
        "Find eligible open restaurants and dishes. Filter by city, query, diet, allergens, rupee limits or ETA. Pages default to 25.",
        Search,
        TypeAdapter(Results | Failure),
        commerce.search,
    ),
    "get_menu": Operation(
        "Get a restaurant's eligible dishes by restaurant_id using the same optional search filters.",
        Menu,
        TypeAdapter(Results | Failure),
        lambda db, user, x: commerce.search(db, user, x, x.restaurant_id),
    ),
    "add_to_cart": Operation(
        "Add, set or remove by dish_id, or replace atomically with items and expected_version. Budget exceptions need explicit approval.",
        CartInput,
        TypeAdapter(Basket | Failure),
        lambda db, user, x: commerce.edit_cart(db, user, x.root),
    ),
    "view_cart": Operation(
        "Read your basket, total in rupees, ETA and versions, or a blocked cart with recovery details.",
        Request,
        TypeAdapter(Basket | BlockedCart | Failure),
        lambda db, user, _: commerce.view_cart(db, user),
    ),
    "preview_order": Operation(
        "Review your current quote and obtain a five-minute confirmation_id. Does not place an order.",
        Version,
        TypeAdapter(Challenge | Failure),
        lambda db, user, x: orders.preview_order(db, user, x.expected_version),
    ),
    "place_order": Operation(
        "Only after approval, submit confirmation_id once. Above INR 2000 get separate approval for the new confirmation_id.",
        Place,
        TypeAdapter(Receipt | Challenge | Failure),
        lambda db, user, x: orders.place_order(db, user, x.confirmation_id),
    ),
    "track_order": Operation(
        "Read your simulated order and its status history by order_id.",
        OrderRef,
        TypeAdapter(Receipt | Failure),
        lambda db, user, x: orders.orders(db, user, x.order_id)[0],
    ),
    "cancel_order": Operation(
        "Cancel your simulated order by order_id only while PLACED or ACCEPTED.",
        OrderRef,
        TypeAdapter(Receipt | Failure),
        lambda db, user, x: orders.orders(db, user, x.order_id, cancel=True)[0],
    ),
}


def invoke(sessions, owner, name, arguments):
    op = TOOLS.get(name)
    if not op:
        return Failure(code="UNKNOWN_TOOL")
    try:
        data = op.inputs.model_validate(arguments)
    except ValidationError as exc:
        fields = {e["loc"][-1] for e in exc.errors(include_input=False) if e["loc"]}
        if "confirmation_id" in fields:
            return Failure(code="CONFIRMATION_INVALID")
        return Failure(
            code="INVALID_QUANTITY" if "quantity" in fields else "INVALID_REQUEST"
        )
    try:
        with sessions() as db:
            return op.outputs.validate_python(op.run(db, owner, data))
    except Rejected as exc:
        return Failure(code=exc.code)
    except SQLAlchemyError:
        return Failure(code="DATABASE_UNAVAILABLE")


def build_server(sessions):
    server = Server("twiggy-genie", version="0.3.0")

    @server.list_tools()
    async def definitions():
        return [op.definition(name) for name, op in TOOLS.items()]

    # Validate with Pydantic ourselves so invalid arguments never appear in SDK errors.
    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        start = perf_counter()
        try:
            owner = server.request_context.request.scope["twiggy_owner"]
            result = await to_thread.run_sync(invoke, sessions, owner, name, arguments)
            payload = result.model_dump(mode="json")
        except Exception:  # noqa: BLE001 - shield SDK's default exception-to-text handler
            result = Failure(code="INTERNAL_ERROR")
            payload = result.model_dump()
        logging.getLogger("uvicorn.error").info(
            json.dumps(
                {
                    "event": "mcp",
                    "request_id": str(uuid4()),
                    "name": name if name in TOOLS else "unknown",
                    "duration_ms": round(1000 * (perf_counter() - start)),
                    "outcome": payload.get("code", "OK"),
                }
            )
        )
        return types.CallToolResult(
            isError=isinstance(result, Failure),
            structuredContent=payload,
            content=[types.TextContent(type="text", text=json.dumps(payload))],
        )

    return server
