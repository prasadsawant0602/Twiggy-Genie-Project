from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .auth import DB, router
from .chat import router as chat_router
from .limits import PublicLimits
from .mcp_transport import MCPGateway, lifespan
from .models import Dish, Restaurant
from .routes import router as commerce_router
from .rules import Rejected

app = FastAPI(title="Twiggy Genie", version="0.4.0", lifespan=lifespan)
app.router.add_route("/mcp", MCPGateway(), name="mcp")
app.include_router(router)
app.include_router(commerce_router)
app.include_router(chat_router)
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
