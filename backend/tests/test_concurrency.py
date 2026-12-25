"""Committed PostgreSQL fixtures isolated from public and the rollback-only suite."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema
from test_commerce import catalogue

from app.commerce import edit_cart
from app.contracts import Mutation
from app.db import ROOT, engine
from app.models import Cart, CartItem, Order, OrderEvent, Profile, User
from app.orders import STAGES, orders, place_order, preview_order
from app.rules import Rejected
from app.schemas import CENTRES


@pytest.fixture
def isolated():
    schema = "phase2_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        assert conn.exec_driver_sql("SELECT current_schema()").scalar_one() == schema
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    try:
        sessions = sessionmaker(engine, expire_on_commit=False)

        @event.listens_for(sessions, "after_begin")
        def scope(session, transaction, connection):
            connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")

        yield sessions
    finally:
        # Only the UUID schema successfully created above belongs to this fixture.
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


def race(sessions, action):
    barrier = Barrier(2, timeout=20)

    def attempt(_):
        with sessions() as db:
            db.execute(select(1))
            barrier.wait()
            try:
                return action(db).status
            except Rejected as error:
                db.rollback()
                return error.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        return set(workers.map(attempt, range(2)))


def test_concurrent_checkout_and_cancel(isolated, monkeypatch):
    owner = uuid4()
    with isolated() as db:
        dish = catalogue(db)[0]
        db.add(User(id=owner))
        db.flush()
        lat, lng = CENTRES["Pune"]
        db.add_all(
            [
                Cart(user_id=owner),
                Profile(
                    user_id=owner,
                    address="Test",
                    lat=lat,
                    lng=lng,
                    city="Pune",
                    diet="veg",
                    allergens=[],
                    budget_paise=50000,
                ),
            ]
        )
        db.commit()
        edit_cart(db, owner, Mutation(dish_id=dish))
        key = preview_order(db, owner).confirmation_id
    # Simulate a failed commit after order insertion and cart deletion.
    with isolated() as db:

        @event.listens_for(db, "before_commit")
        def fail(session):
            session.flush()
            raise RuntimeError("injected failure")

        with pytest.raises(RuntimeError, match="injected failure"):
            place_order(db, owner, key)
    with isolated() as db:
        assert db.scalar(select(Order)) is None
        assert db.scalar(select(CartItem.dish_id)) == dish
    assert race(isolated, lambda db: place_order(db, owner, key)) == {
        "PLACED",
        "CONFIRMATION_USED",
    }
    with isolated() as db:
        order_id = db.scalars(select(Order.id)).one()
        assert db.scalar(select(CartItem)) is None
    assert race(isolated, lambda db: orders(db, owner, order_id, cancel=True)[0]) == {
        "CANCELED",
        "CANCELLATION_NOT_ALLOWED",
    }
    with isolated() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(OrderEvent)
                .where(OrderEvent.status == "CANCELED")
            )
            == 1
        )
        edit_cart(db, owner, Mutation(dish_id=dish))
        second = place_order(db, owner, preview_order(db, owner).confirmation_id)
    # New sessions must recover elapsed transitions from persistent state alone.
    later = second.history[0].at + timedelta(minutes=3)
    monkeypatch.setattr("app.orders.now", lambda _: later)
    for _ in range(2):
        with isolated() as db:
            result = orders(db, owner, second.order_id)[0]
            assert [e.status for e in result.history] == list(STAGES)
            assert orders(db, owner, order_id)[0].status == "CANCELED"
