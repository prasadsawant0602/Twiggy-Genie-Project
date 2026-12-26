"""Real loopback HTTP with committed data only in the isolated fixture."""

import subprocess
import sys
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app.auth import digest
from app.db import ROOT
from app.models import AuthToken, Order
from app.seed import load_catalogue, seed


def test_official_client(live, isolated):
    with isolated() as db:
        seed(db.connection(), load_catalogue())
        db.commit()
    result = subprocess.run(
        [sys.executable, str(ROOT / "backend" / "mcp_smoke.py"), "--port", str(live)],
        timeout=300,
        check=False,
    )
    assert result.returncode == 0
    with isolated() as db:
        assert sorted(db.scalars(select(Order.status))) == ["CANCELED", "PLACED"]


def test_transport(live, isolated, caplog):
    with httpx.Client(
        base_url=f"http://127.0.0.1:{live}",
        trust_env=False,
        timeout=20,
        follow_redirects=False,
    ) as http:

        def token():
            return http.post(
                "/api/eval/token", json={"diet": "veg", "city": "Pune", "allergens": []}
            ).json()["token"]

        for method in ("GET", "POST", "DELETE"):
            assert http.request(method, "/mcp").status_code == 401
        for invalid in ("Basic invalid", "Bearer invalid", "Bearer"):
            assert (
                http.post("/mcp", headers={"Authorization": invalid}).status_code == 401
            )
        key = token()
        auth = {"Authorization": "Bearer " + key, "Accept": "application/json"}

        def post(**headers):
            return http.post(
                "/mcp",
                headers=auth | headers,
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1},
            )

        ok = post(Origin="http://localhost:6274")
        assert ok.status_code == 200 and "mcp-session-id" not in ok.headers
        assert all(key not in part for part in (ok.text, caplog.text))
        assert (
            http.post(
                "/mcp",
                headers=[
                    ("Authorization", "Bearer " + key),
                    ("Authorization", "Bearer invalid"),
                ],
            ).status_code
            == 401
        )
        invalid = http.post(
            "/mcp",
            headers=auth,
            json={
                "jsonrpc": "2.0",
                "method": "tools/call",
                "id": 2,
                "params": {
                    "name": "view_cart",
                    "arguments": {"user_id": "redaction-sentinel"},
                },
            },
        )
        assert invalid.json()["result"]["structuredContent"] == {
            "code": "INVALID_REQUEST"
        }
        assert "redaction-sentinel" not in invalid.text
        assert post(Origin="https://invalid.example").status_code == 403
        assert post(Host="invalid.example").status_code == 421
        assert post(**{"Mcp-Session-Id": "foreign"}).status_code == 400
        assert (
            http.post(
                "/mcp", headers=auth | {"Content-Type": "application/json"}, content="{"
            ).status_code
            == 400
        )
        assert (
            http.post("/mcp", headers=auth, json={"data": "a" * 65536}).status_code
            == 413
        )
        assert http.post("/api/auth/logout", headers=auth).status_code == 204
        assert post().status_code == 401
        expired = token()
        with isolated() as db:
            db.get(AuthToken, digest(expired)).expires_at = datetime.now(
                UTC
            ) - timedelta(minutes=1)
            db.commit()
        assert post(Authorization="Bearer " + expired).status_code == 401
        assert all(
            value not in caplog.text for value in (key, expired, "redaction-sentinel")
        )
