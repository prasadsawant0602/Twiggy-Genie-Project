"""Single-process invalidation hints, with committed snapshots on every connection."""

import asyncio
import json
from contextlib import contextmanager
from threading import Lock

from anyio import to_thread
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from . import commerce, orders
from .auth import DB, Current
from .models import AuthToken, Profile

router = APIRouter()
_lock = Lock()
_listeners = {}


@contextmanager
def subscribe(owner):
    wake = asyncio.Event()
    with _lock:
        _listeners.setdefault(owner, {})[wake] = asyncio.get_running_loop()
    try:
        yield wake
    finally:
        with _lock:
            del _listeners[owner][wake]
            if not _listeners[owner]:
                del _listeners[owner]


def changed(owner):
    """May run from a sync FastAPI or SDK worker thread after commit."""
    with _lock:
        for wake, loop in _listeners.get(owner, {}).items():
            if not loop.is_closed():
                loop.call_soon_threadsafe(wake.set)


def snapshot(sessions, owner, digest):
    with sessions() as db:
        if not db.scalar(
            select(AuthToken.user_id).where(
                AuthToken.user_id == owner,
                AuthToken.digest == digest,
                AuthToken.revoked_at.is_(None),
                AuthToken.expires_at > func.now(),
            )
        ):
            return None
        cart = commerce.view_cart(db, owner)
        profile = db.get(Profile, owner)
        diet, blocked = commerce.restrictions(profile, cart.constraints)
        checks = None
        if cart.items and not getattr(cart, "code", None):
            cap = cart.constraints.max_total
            if not cart.default_budget_overridden:
                cap = min(
                    profile.budget_paise // 100, cap or profile.budget_paise // 100
                )
            checks = {
                "diet": diet,
                "exclusions": sorted(blocked),
                "open": True,
                "remaining": round(cap - cart.total, 2) if cap else None,
                "max_eta": cart.constraints.max_eta_minutes,
            }
        # Release cart locks before taking order locks.
        data = cart.model_dump(mode="json", exclude={"address"})
        db.commit()
        receipts = orders.orders(db, owner)
        delay = 60.0
        active = [r for r in receipts if r.status in orders.STAGES[:-1]]
        if active:
            now = orders.now(db)
            for r in active:
                delay = min(
                    delay, max(0.5, 30 - (now - r.history[-1].at).total_seconds())
                )
        return {
            "cart": data,
            "checks": checks,
            "orders": [
                r.model_dump(mode="json", exclude={"quote": {"address"}})
                for r in receipts
            ],
        }, delay


async def updates(sessions, owner, digest):
    with subscribe(owner) as wake:
        while True:
            wake.clear()
            try:
                result = await to_thread.run_sync(snapshot, sessions, owner, digest)
            except SQLAlchemyError:
                return
            if result is None:
                yield "event: expired\ndata: {}\n\n"
                return
            data, delay = result
            yield (
                "event: state\ndata: "
                + json.dumps(data, separators=(",", ":"))
                + "\n\n"
            )
            loop = asyncio.get_running_loop()
            due = loop.time() + delay
            while not wake.is_set() and (remaining := due - loop.time()) > 0:
                try:
                    await asyncio.wait_for(wake.wait(), min(15, remaining))
                except TimeoutError:
                    yield ": heartbeat\n\n"


@router.get("/api/events")
def events(request: Request, db: DB, current: Current):
    owner, digest = current.user_id, current.digest
    db.rollback()
    return StreamingResponse(
        updates(request.app.state.mcp_db, owner, digest),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )
