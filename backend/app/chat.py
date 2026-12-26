"""Persist one idempotent turn and stream sanitized LangGraph events."""

import asyncio
import base64
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import httpx
from anyio import to_thread
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from langsmith import tracing_context
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .auth import DB, Current
from .genie import Memory, Turn, clear, graph
from .intent import redact
from .meals import preferences
from .models import ChatTurn, Conversation, Profile
from .runtime import internal_port, pending_key
from .schemas import Request as Input

router = APIRouter(prefix="/api/chat", tags=["Genie"])


class Message(Input):
    conversation_id: UUID | None = None
    client_message_id: UUID
    message: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


def endpoint():
    # Never derive a bearer destination from Host, forwarded headers or chat input.
    return f"http://127.0.0.1:{internal_port()}/mcp"


def cipher(token, owner, cid):
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=cid.bytes,
        info=b"genie/pending/v1" + owner.bytes,
    ).derive(pending_key() + token.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def load_memory(data, box):
    state = Memory.model_validate(data)
    if state.pending:
        try:
            state.pending = json.loads(box.decrypt(state.pending["sealed"].encode()))
        except InvalidToken:
            clear(state)
    return state


def store_memory(state, box):
    data = state.model_dump(mode="json")
    if state.pending:
        data["pending"] = {
            "sealed": box.encrypt(json.dumps(state.pending).encode()).decode()
        }
    return data


def finish(sessions, t, mid, events, box):
    with sessions() as db:
        conversation = db.get(Conversation, t.conversation_id, with_for_update=True)
        if conversation.active != mid or conversation.user_id != t.owner:
            raise ValueError("Expired turn")
        conversation.state = store_memory(t.memory, box)
        conversation.active = None
        conversation.lease_until = None
        row = db.get(ChatTurn, (t.owner, mid))
        row.events = events
        row.outcome = t.outcome
        db.commit()


def frame(event):
    return (
        "event: "
        + event["event"]
        + "\ndata: "
        + json.dumps(event["data"], ensure_ascii=True)
        + "\n\n"
    )


def response(iterator):
    return StreamingResponse(
        iterator, media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


def record(request_id, conversation_id, event):
    kind = event["event"]
    if kind not in {"tool-completed", "guardrail", "model", "completion", "error"}:
        return
    data = event["data"]
    metrics = {
        k: v
        for k, v in data.items()
        if k
        in {
            "name",
            "code",
            "outcome",
            "duration_ms",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "tool_count",
            "recoveries",
        }
    }
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            dict(
                request_id=str(request_id),
                conversation_id=str(conversation_id),
                event=kind,
                **metrics,
            )
        )
    )


async def stream(sessions, t, mid, token, box):
    request_id = uuid4()
    events = [
        {
            "event": "conversation",
            "data": {
                "conversation_id": str(t.conversation_id),
                "client_message_id": str(mid),
            },
        }
    ]
    yield frame(events[0])
    try:
        async with (
            asyncio.timeout(120),
            httpx.AsyncClient(
                headers={"Authorization": "Bearer " + token},
                trust_env=False,
                follow_redirects=False,
                timeout=25,
            ) as http,
            streamable_http_client(endpoint(), http_client=http) as (read, write, _),
            ClientSession(read, write) as client,
        ):
            await client.initialize()
            with tracing_context(enabled=False):
                async for event in graph(client).astream(
                    {"turn": t}, stream_mode="custom", config={"recursion_limit": 15}
                ):
                    record(request_id, t.conversation_id, event)
                    events.append(event)
                    yield frame(event)
    except Exception:  # noqa: BLE001 - SDK exception groups may contain private data
        clear(t.memory)
        t.outcome = "TURN_INTERRUPTED"
        events.append(
            {
                "event": "error",
                "data": {
                    "code": t.outcome,
                    "message": "Check the cart and order history before retrying.",
                },
            }
        )
        yield frame(events[-1])
    completion = {
        "event": "completion",
        "data": {"outcome": t.outcome, "tool_count": t.calls, "recoveries": t.attempts},
    }
    events.append(completion)
    await to_thread.run_sync(finish, sessions, t, mid, events, box)
    record(request_id, t.conversation_id, completion)
    yield frame(completion)


@router.post("")
def chat(data: Message, request: Request, db: DB, current: Current):
    owner = current.user_id
    token = request.headers["authorization"].split(None, 1)[1]
    mid = data.client_message_id
    profile = db.get(Profile, owner)
    address = profile.address
    message = redact(
        re.sub(
            r"(?<!\w)" + re.escape(address) + r"(?!\w)",
            "[redacted]",
            data.message.replace(token, "[redacted]"),
            flags=re.IGNORECASE,
        )
    )
    prior = db.get(ChatTurn, (owner, mid))
    if prior:
        if (
            (data.conversation_id and prior.conversation_id != data.conversation_id)
            or prior.message != message
            or not prior.events
        ):
            raise HTTPException(409, "Duplicate or in-progress turn")
        return response(iter([frame(e) for e in prior.events]))
    if data.conversation_id:
        c = db.scalar(
            select(Conversation)
            .where(
                Conversation.user_id == owner, Conversation.id == data.conversation_id
            )
            .with_for_update()
        )
        if not c:
            raise HTTPException(404, "Conversation not found")
    else:
        c = Conversation(user_id=owner)
        db.add(c)
        db.flush()
    now = datetime.now(UTC)
    if c.active and c.lease_until > now:
        raise HTTPException(409, "Conversation busy")
    if c.active:
        db.get(ChatTurn, (owner, c.active)).outcome = "interrupted"
    box = cipher(token, owner, c.id)
    memory = load_memory(c.state, box)
    turn = Turn(
        conversation_id=c.id,
        owner=owner,
        message=message,
        memory=memory,
        default_budget=profile.budget_paise // 100,
        history=preferences(db, owner),
    )
    # Reserve before any network I/O. A crash cannot replay a pending capability.
    c.state = c.state | {"pending": None, "stage": "none"}
    c.active = mid
    c.lease_until = now + timedelta(seconds=150)
    db.add(
        ChatTurn(
            user_id=owner, conversation_id=c.id, client_message_id=mid, message=message
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate turn") from None
    return response(stream(request.app.state.mcp_db, turn, mid, token, box))


@router.get("")
def conversations(db: DB, current: Current):
    """Return recent thread labels from the owner's redacted messages."""
    latest = (
        select(ChatTurn.conversation_id, ChatTurn.message, ChatTurn.created_at)
        .where(ChatTurn.user_id == current.user_id)
        .distinct(ChatTurn.conversation_id)
        .order_by(ChatTurn.conversation_id, ChatTurn.created_at.desc())
        .subquery()
    )
    return [
        {
            "id": row.conversation_id,
            "title": row.message[:80],
            "updated": row.created_at,
        }
        for row in db.execute(
            select(latest).order_by(latest.c.created_at.desc()).limit(50)
        )
    ]


@router.get("/{conversation_id}")
def history(conversation_id: UUID, db: DB, current: Current):
    if not db.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id, Conversation.user_id == current.user_id
        )
    ):
        raise HTTPException(404, "Conversation not found")
    rows = db.scalars(
        select(ChatTurn)
        .where(
            ChatTurn.user_id == current.user_id,
            ChatTurn.conversation_id == conversation_id,
        )
        .order_by(ChatTurn.created_at.desc())
        .limit(50)
    ).all()
    return [
        {
            "client_message_id": r.client_message_id,
            "message": r.message,
            "created_at": r.created_at,
            "events": r.events,
            "outcome": r.outcome,
        }
        for r in reversed(rows)
    ]
