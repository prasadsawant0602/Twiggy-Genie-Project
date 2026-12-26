import json
from uuid import uuid4

import httpx

from app.seed import load_catalogue, seed


def setup(isolated):
    with isolated() as db:
        seed(db.connection(), load_catalogue())
        db.commit()


class Chat:
    def __init__(self, port, budget=5000):
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=150
        )
        token = self.http.post(
            "/api/eval/token",
            json={
                "city": "Bengaluru",
                "allergens": [],
                "budget": budget,
                "diet": "veg",
            },
        ).json()["token"]
        self.http.headers["Authorization"] = "Bearer " + token
        self.cid = None

    def turn(self, message, mid=None):
        data = {
            "client_message_id": str(mid or uuid4()),
            "conversation_id": self.cid,
            "message": message,
        }
        with self.http.stream("POST", "/api/chat", json=data) as r:
            assert (
                r.status_code == 200
                and "text/event-stream" in r.headers["content-type"]
            )
            events = []
            for text in r.iter_lines():
                if text.startswith("event: "):
                    kind = text[7:]
                if text.startswith("data: "):
                    assert (
                        "confirmation_id" not in text
                        and "Demo address" not in text
                        and "Bearer " not in text
                    )
                    events.append((kind, json.loads(text[6:])))
        self.cid = events[0][1]["conversation_id"]
        assert events[-1][0] == "completion"
        names = [d["name"] for k, d in events if k == "tool-start"]
        done = [d for k, d in events if k == "tool-completed"]
        assert names == [d["name"] for d in done]
        assert len(names) == events[-1][1]["tool_count"] <= 9
        assert all(x["duration_ms"] >= 0 for x in done)
        self.events = events
        self.names = names
        self.outcome = events[-1][1]["outcome"]
        return self.outcome

    def event(self, name):
        return next(d for k, d in self.events if k == name)
