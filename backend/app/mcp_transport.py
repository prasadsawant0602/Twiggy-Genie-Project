"""Exact ASGI route for the official SDK's Streamable HTTP transport."""

from contextlib import asynccontextmanager

from anyio import to_thread
from fastapi import HTTPException
from fastapi.security import HTTPBearer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request
from starlette.responses import JSONResponse

from .auth import authenticate
from .db import engine
from .mcp_tools import build_server
from .runtime import settings


@asynccontextmanager
async def lifespan(app):
    sessions = getattr(
        app.state, "mcp_sessions", sessionmaker(engine, expire_on_commit=False)
    )
    security = settings()
    manager = StreamableHTTPSessionManager(
        app=build_server(sessions),
        stateless=True,
        json_response=True,
        security_settings=security,
        max_request_body_size=65536,
    )
    async with manager.run():
        app.state.mcp_manager = manager
        app.state.mcp_db = sessions
        yield


def verify(sessions, credentials):
    with sessions() as db:
        return authenticate(db, credentials).user_id


class MCPGateway:
    async def __call__(self, scope, receive, send):
        request = Request(scope)
        headers = request.headers
        state = request.app.state
        try:
            if len(headers.getlist("authorization")) != 1:
                raise HTTPException(401)
            credentials = await HTTPBearer(auto_error=False)(request)
            owner = await to_thread.run_sync(verify, state.mcp_db, credentials)
        except HTTPException:
            response = JSONResponse(
                {"code": "UNAUTHORIZED"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
        except SQLAlchemyError:
            response = JSONResponse({"code": "DATABASE_UNAVAILABLE"}, 503)
        else:
            if "mcp-session-id" in headers:
                response = JSONResponse({"code": "STATELESS_TRANSPORT"}, 400)
            elif (
                len(headers.getlist("host")) != 1 or len(headers.getlist("origin")) > 1
            ):
                response = JSONResponse({"code": "INVALID_HEADERS"}, 400)
            else:
                # Only the verified UUID crosses into SDK request context.
                clean = [
                    (k, v)
                    for k, v in scope["headers"]
                    if k.lower()
                    not in {b"authorization", b"cookie", b"proxy-authorization"}
                ]
                await state.mcp_manager.handle_request(
                    dict(scope, twiggy_owner=owner, headers=clean), receive, send
                )
                return
        await response(scope, receive, send)
