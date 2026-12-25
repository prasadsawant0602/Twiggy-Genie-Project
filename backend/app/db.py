import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]


def database_url(value):
    try:
        url = make_url(value)
        if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
            raise ValueError
        url = url.set(drivername="postgresql+psycopg")
        if url.host not in ("localhost", "127.0.0.1", "::1") and url.query.get(
            "sslmode"
        ) not in ("require", "verify-ca", "verify-full"):
            url = url.update_query_dict({"sslmode": "require"})
        return url
    except (ArgumentError, ValueError, TypeError):
        raise RuntimeError("Set a valid PostgreSQL DATABASE_URL") from None


def build_engine():
    value = os.getenv("DATABASE_URL") or dotenv_values(
        ROOT / ".env", interpolate=False
    ).get("DATABASE_URL")
    return create_engine(
        database_url(value),
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )


engine = build_engine()


def session():
    with Session(engine, expire_on_commit=False) as db:
        yield db
