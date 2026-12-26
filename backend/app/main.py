from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .auth import DB, router
from .chat import router as chat_router
from .events import router as event_router
from .limits import PublicLimits
from .mcp_transport import MCPGateway, lifespan
from .models import Dish, Restaurant
from .routes import router as commerce_router
from .rules import Rejected

app = FastAPI(title="Twiggy Genie", version="0.5.0", lifespan=lifespan)
app.router.add_route("/mcp", MCPGateway(), name="mcp")
app.include_router(router)
app.include_router(commerce_router)
app.include_router(chat_router)
app.include_router(event_router)
app.add_middleware(PublicLimits)


@app.exception_handler(Rejected)
async def rejected(request, exc):
    return JSONResponse({"code": exc.code}, exc.status)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    # Validation details can contain passwords or entire request bodies.
    if request.url.path.startswith(("/api/auth/", "/api/eval/", "/api/profile")):
        return JSONResponse(
            {"detail": "Invalid request. Check the documented fields."}, 422
        )
    fields = {e["loc"][-1] for e in exc.errors() if e["loc"]}
    code = "INVALID_QUANTITY" if "quantity" in fields else "INVALID_REQUEST"
    if "confirmation_id" in fields:
        code = "CONFIRMATION_INVALID"
    return JSONResponse(
        {"detail": "Invalid request. Check the documented fields.", "code": code}, 422
    )


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Database unavailable"}, 503)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(db: DB):
    counts = db.execute(
        select(
            select(func.count(Restaurant.id)).scalar_subquery(),
            select(func.count(Dish.id)).scalar_subquery(),
        )
    ).one()
    if tuple(counts) != (120, 3000):
        return JSONResponse({"status": "not ready"}, 503)
    return {"status": "ready"}


def install_frontend(api: FastAPI, dist: Path):
    if not (dist / "index.html").is_file():
        return
    api.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @api.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        reserved = {
            "api",
            "mcp",
            "health",
            "ready",
            "docs",
            "redoc",
            "openapi.json",
            "assets",
        }
        if path.lstrip("/").partition("/")[0] in reserved or "." in path:
            raise HTTPException(404)
        return FileResponse(
            dist / "index.html",
            headers={
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; img-src 'self' data:; form-action 'self'",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
        )


install_frontend(app, Path(__file__).resolve().parents[2] / "frontend" / "dist")
