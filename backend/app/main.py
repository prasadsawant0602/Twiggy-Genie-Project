from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .auth import DB, router
from .models import Dish, Restaurant

app = FastAPI(title="Twiggy Genie", version="0.1.0")
app.include_router(router)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    # Validation details can contain passwords or entire request bodies.
    return JSONResponse(
        {"detail": "Invalid request. Check the documented fields."}, 422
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
