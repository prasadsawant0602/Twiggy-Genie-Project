from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from . import commerce, orders
from .auth import DB, Current
from .contracts import (
    Basket,
    BlockedCart,
    Challenge,
    Mutation,
    Page,
    Place,
    Receipt,
    Replacement,
    Results,
    Search,
    Version,
)

router = APIRouter(prefix="/api", tags=["Simulated commerce"])


@router.post("/restaurants/search")
def search(db: DB, current: Current, filters: Search) -> Results:
    return commerce.search(db, current.user_id, filters)


@router.post("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: DB, current: Current, filters: Search) -> Results:
    return commerce.search(db, current.user_id, filters, restaurant_id)


@router.get("/cart")
def cart(db: DB, current: Current) -> Basket | BlockedCart:
    return commerce.view_cart(db, current.user_id)


@router.post("/cart/items")
def edit(db: DB, current: Current, data: Mutation) -> Basket:
    return commerce.edit_cart(db, current.user_id, data)


@router.put("/cart")
def replace(db: DB, current: Current, data: Replacement) -> Basket:
    return commerce.edit_cart(db, current.user_id, data)


@router.post("/orders/preview")
def preview(db: DB, current: Current, data: Version) -> Challenge:
    return orders.preview_order(db, current.user_id, data.expected_version)


@router.post("/orders/place")
def place(db: DB, current: Current, data: Place) -> Challenge | Receipt:
    return orders.place_order(db, current.user_id, data.confirmation_id)


@router.get("/orders")
def history(db: DB, current: Current, page: Annotated[Page, Query()]) -> list[Receipt]:
    return orders.orders(db, current.user_id, **page.model_dump())


@router.get("/orders/{order_id}")
def track(order_id: UUID, db: DB, current: Current) -> Receipt:
    return orders.orders(db, current.user_id, order_id)[0]


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: UUID, db: DB, current: Current) -> Receipt:
    return orders.orders(db, current.user_id, order_id, cancel=True)[0]
