from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import install_frontend


def test_spa(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "sample.js").write_text("sample")
    (tmp_path / "index.html").write_text("twiggy shell")
    api = FastAPI()
    install_frontend(api, tmp_path)
    with TestClient(api) as c:
        assert c.get("/").text == c.get("/chat/example").text == "twiggy shell"
        assert c.get("/assets/sample.js").text == "sample"
        for route in (
            "/api/missing",
            "/mcp",
            "/mcp/",
            "/health/unknown",
            "/ready/test",
            "/assets/no.js",
            "/bad.js",
            "/docs/extra",
            "/openapi.json/extra",
        ):
            assert c.get(route, follow_redirects=False).status_code == 404


def test_reserved_routes(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 503
    assert client.get("/api/chat").status_code == 401
    assert client.get("/api/unknown").status_code == 404
    assert client.get("/docs").status_code == 200
    assert "/api/chat" in client.get("/openapi.json").json()["paths"]
    for method in ("GET", "POST"):
        assert client.request(method, "/mcp", follow_redirects=False).status_code == 401


def test_thread_list(client, db):
    from uuid import uuid4

    from app.auth import digest
    from app.models import AuthToken, ChatTurn, Conversation

    def login():
        token = client.post(
            "/api/eval/token", json={"city": "Pune", "diet": "veg", "allergens": []}
        ).json()["token"]
        return {"Authorization": "Bearer " + token}, db.get(
            AuthToken, digest(token)
        ).user_id

    headers, owner = login()
    other, _ = login()
    thread = Conversation(user_id=owner)
    db.add(thread)
    db.flush()
    db.add(
        ChatTurn(
            conversation_id=thread.id,
            client_message_id=uuid4(),
            user_id=owner,
            message="Vegetarian lunch",
        )
    )
    db.commit()
    assert (
        client.get("/api/chat", headers=headers).json()[0]["title"]
        == "Vegetarian lunch"
    )
    assert client.get("/api/chat", headers=other).json() == []
