import json
import secrets
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import func, select

from .commerce import basket, lock_cart, quantities, quote, write_cart
from .contracts import Challenge, Event, Receipt
from .models import Confirmation, Order, OrderEvent, OrderItem
from .rules import Rejected


def now(db):
    # Wall clock after lock waits, independent of transaction start time.
    return db.scalar(select(func.clock_timestamp()))


def digest(value):
    return sha256(value.encode()).hexdigest()


def fingerprint(snapshot):
    return digest(json.dumps(snapshot, sort_keys=True, separators=(",", ":")))


def challenge(db, cart, snapshot, second=False):
    raw = secrets.token_urlsafe(32)
    expires = now(db) + timedelta(minutes=5)
    db.add(
        Confirmation(
            digest=digest(raw),
            user_id=cart.user_id,
            cart_id=cart.id,
            cart_version=cart.version,
            profile_version=snapshot["profile_version"],
            quote_digest=fingerprint(snapshot),
            snapshot=snapshot,
            second=second,
            expires_at=expires,
        )
    )
    result = Challenge(
        quote=basket(snapshot),
        confirmation_id=raw,
        expires_at=expires,
        code="HIGH_VALUE_CONFIRMATION_REQUIRED" if second else "CONFIRMATION_REQUIRED",
    )
    db.commit()
    return result


def preview_order(db, owner, expected_version=None):
    p, cart = lock_cart(db, owner, expected_version)
    lines = quantities(db, cart)
    if not lines:
        raise Rejected("EMPTY_CART")
    return challenge(db, cart, quote(db, p, cart, lines))


def place_order(db, owner, confirmation_id):
    p, cart = lock_cart(db, owner)
    token = db.scalar(
        select(Confirmation)
        .where(
            Confirmation.user_id == owner,
            Confirmation.digest == digest(confirmation_id),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not token:
        raise Rejected("CONFIRMATION_INVALID", 404)
    if token.consumed_at:
        raise Rejected("CONFIRMATION_USED")
    if token.revoked_at:
        raise Rejected("CONFIRMATION_REVOKED")
    if (token.cart_id, token.cart_version, token.profile_version) != (
        cart.id,
        cart.version,
        p.version,
    ):
        raise Rejected("CONFIRMATION_STALE")
    snapshot = quote(db, p, cart, quantities(db, cart))
    stamp = now(db)
    if token.expires_at <= stamp:
        raise Rejected("CONFIRMATION_EXPIRED")
    if fingerprint(snapshot) != token.quote_digest:
        raise Rejected("CONFIRMATION_STALE")
    token.consumed_at = stamp
    if snapshot["total_paise"] > 200000 and not token.second:
        return challenge(db, cart, snapshot, True)
    order = Order(
        id=uuid4(),
        user_id=owner,
        confirmation_digest=token.digest,
        snapshot=snapshot,
        total_paise=snapshot["total_paise"],
        status="PLACED",
        placed_at=stamp,
    )
    db.add(order)
    db.flush()
    db.add_all([OrderItem(order_id=order.id, **item) for item in snapshot["items"]])
    db.add(OrderEvent(order_id=order.id, status="PLACED", at=stamp))
    write_cart(db, cart, {}, {})
    result = Receipt(
        order_id=order.id,
        status=order.status,
        quote=basket(snapshot),
        history=[Event(status=order.status, at=stamp)],
    )
    from .events import changed

    db.commit()
    changed(owner)
    return result


STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def advance(db, order, stamp, cancel=False):
    if order.status != "CANCELED":
        for index in range(STAGES.index(order.status) + 1, len(STAGES)):
            at = order.placed_at + timedelta(seconds=30 * index)
            if at > stamp:
                break
            order.status = STAGES[index]
            db.add(OrderEvent(order_id=order.id, status=order.status, at=at))
    if cancel:
        if order.status not in ("PLACED", "ACCEPTED"):
            return False
        order.status = "CANCELED"
        db.add(OrderEvent(order_id=order.id, status=order.status, at=stamp))
    return True


def orders(db, owner, order_id=None, *, cancel=False, offset=0, limit=25):
    query = select(Order).where(Order.user_id == owner)
    if order_id is not None:
        query = query.where(Order.id == order_id)
    elif cancel:
        raise Rejected("ORDER_NOT_FOUND", 404)
    rows = db.scalars(
        query.order_by(Order.placed_at.desc(), Order.id)
        .offset(offset)
        .limit(limit)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if order_id is not None and not rows:
        raise Rejected("ORDER_NOT_FOUND", 404)
    stamp = now(db)
    histories = {o.id: [] for o in rows}
    for order in rows:
        if not advance(db, order, stamp, cancel):
            db.commit()  # Persist elapsed transitions even on a late cancellation.
            raise Rejected("CANCELLATION_NOT_ALLOWED")
    for event in db.scalars(
        select(OrderEvent)
        .where(OrderEvent.order_id.in_(histories))
        .order_by(OrderEvent.at)
    ):
        histories[event.order_id].append(Event(status=event.status, at=event.at))
    results = [
        Receipt(
            order_id=o.id,
            status=o.status,
            quote=basket(o.snapshot),
            history=histories[o.id],
        )
        for o in rows
    ]
    db.commit()
    if cancel:
        from .events import changed

        changed(owner)
    return results
