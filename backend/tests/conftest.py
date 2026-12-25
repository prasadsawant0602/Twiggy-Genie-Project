from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import ROOT, engine, session


@pytest.fixture(scope="session")
def connection():
    # Keep all DDL and data inside an uncommitted PostgreSQL transaction.
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            schema = "phase1_" + uuid4().hex
            conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
            conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
            assert (
                conn.exec_driver_sql("SELECT current_schema()").scalar_one() == schema
            )
            config = Config(str(ROOT / "backend" / "alembic.ini"))
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            yield conn
        finally:
            outer.rollback()


@pytest.fixture
def db(connection):
    savepoint = connection.begin_nested()
    try:
        with Session(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as db:
            yield db
    finally:
        savepoint.rollback()


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    app.dependency_overrides[session] = lambda: db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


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
