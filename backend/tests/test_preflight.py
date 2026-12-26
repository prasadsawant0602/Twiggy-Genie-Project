"""Production configuration, throttling and source-only startup checks."""

import os
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.chat import cipher, endpoint
from app.db import ROOT, engine
from app.limits import LIMITS, PublicLimits
from app.main import app
from app.runtime import settings


def configure(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("GENIE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PORT", "10037")
    monkeypatch.setenv("GENIE_MCP_PORT", "8000")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
    monkeypatch.setenv("LLM_MODEL", "gemini-3.1-flash-lite")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "example.onrender.com")
    for k in ("MCP_ALLOWED_HOSTS", "MCP_ALLOWED_ORIGINS"):
        monkeypatch.delenv(k, raising=False)


def test_render_defaults(monkeypatch):
    configure(monkeypatch)
    config = settings()
    assert config.allowed_hosts == ["example.onrender.com", "127.0.0.1:10037"]
    assert config.allowed_origins == ["https://example.onrender.com"]
    assert endpoint() == "http://127.0.0.1:10037/mcp"
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "example.org, example.onrender.com")
    monkeypatch.setenv(
        "MCP_ALLOWED_ORIGINS", "https://example.org, http://localhost:6274"
    )
    assert settings().allowed_hosts == [
        "example.org",
        "example.onrender.com",
        "127.0.0.1:10037",
    ]
    assert settings().allowed_origins == [
        "https://example.org",
        "http://localhost:6274",
    ]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PORT", "0"),
        ("PORT", "65536"),
        ("PORT", "8000@evil.test"),
        ("PORT", "https://evil.test"),
        ("MCP_ALLOWED_HOSTS", "https://example.org"),
        ("MCP_ALLOWED_HOSTS", "*"),
        ("MCP_ALLOWED_ORIGINS", "http://example.org"),
        ("MCP_ALLOWED_ORIGINS", "https://example.org/mcp"),
        ("GENIE_ENCRYPTION_KEY", "invalid"),
        ("GENIE_ENCRYPTION_KEY", ""),
    ],
)
def test_invalid_config(monkeypatch, name, value):
    configure(monkeypatch)
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        settings()


def test_stable_key(monkeypatch):
    configure(monkeypatch)
    user, cid = uuid4(), uuid4()
    sealed = cipher("test", user, cid).encrypt(b"sample")
    assert cipher("test", user, cid).decrypt(sealed) == b"sample"
    for other in [
        cipher("different", user, cid),
        cipher("test", uuid4(), cid),
        cipher("test", user, uuid4()),
    ]:
        with pytest.raises(InvalidToken):
            other.decrypt(sealed)
    monkeypatch.setenv("GENIE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    with pytest.raises(InvalidToken):
        cipher("test", user, cid).decrypt(sealed)


@pytest.mark.parametrize("path", LIMITS)
def test_window(path):
    limiter = PublicLimits(None)
    for _ in range(LIMITS[path][0]):
        assert not limiter.retry_after(path, "peer", 0)
    assert limiter.retry_after(path, "peer", 1) == 59
    assert not limiter.retry_after(path, "another", 1)
    assert not limiter.retry_after(path, "peer", 60)


def test_rate_response_and_liveness(monkeypatch):
    calls = []

    def count(*args):
        calls.append(1)

    event.listen(engine, "checkout", count)
    try:
        monkeypatch.setitem(LIMITS, "/api/eval/token", (2, 240))
        with TestClient(app, client=("preflight-peer", 1234)) as client:
            for i in range(2):
                assert (
                    client.post(
                        "/api/eval/token", json={}, headers={"X-Forwarded-For": str(i)}
                    ).status_code
                    == 422
                )
            r = client.post(
                "/api/eval/token", json={}, headers={"X-Forwarded-For": "another"}
            )
            assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
            assert (
                client.post("/api/auth/login", content=b"x" * 16385).status_code == 413
            )
            for _ in range(5):
                assert client.get("/health").status_code == 200
        assert calls == []
    finally:
        event.remove(engine, "checkout", count)


def test_source_only_boot(tmp_path):
    # Copy only importable application code. Never place secrets on disk or argv.
    work = tmp_path / "backend"
    shutil.copytree(
        ROOT / "backend" / "app",
        work / "app",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    assert (
        not (tmp_path / ".env").exists() and not (tmp_path / "twiggy_genie_v1").exists()
    )
    env = os.environ.copy()
    for k in ("PYTHONPATH", "MCP_ALLOWED_HOSTS", "MCP_ALLOWED_ORIGINS"):
        env.pop(k, None)
    env.update(
        APP_ENV="production",
        RENDER="true",
        RENDER_EXTERNAL_HOSTNAME="example.onrender.com",
        DATABASE_URL=engine.url.render_as_string(hide_password=False),
        GENIE_ENCRYPTION_KEY=Fernet.generate_key().decode(),
        LLM_MODEL="gemini-3.1-flash-lite",
        GEMINI_API_KEY="synthetic",
    )
    script = """
import os,socket,threading,time,httpx,uvicorn
from app.main import app
from app.chat import endpoint
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
    os.environ['PORT']=str(port)
    assert endpoint()==f'http://127.0.0.1:{port}/mcp'
    server=uvicorn.Server(uvicorn.Config(app,log_level='error',proxy_headers=False))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with httpx.Client(base_url=f'http://127.0.0.1:{port}',trust_env=False,timeout=25) as client:
            assert client.get('/health').status_code==200
            assert client.get('/ready').status_code==200
            assert client.post('/mcp').status_code==401
    finally:
        server.should_exit=True
        thread.join(10)
        assert not thread.is_alive()
"""
    rc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=work,
        env=env,
        timeout=60,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    ).returncode
    assert rc == 0
