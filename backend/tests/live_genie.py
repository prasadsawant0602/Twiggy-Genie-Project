"""Explicit opt-in live provider check. Excluded from default pytest collection."""

import logging

from chat_helpers import Chat, setup


def test_live_gemini(live, isolated):
    logging.disable(logging.CRITICAL)
    try:
        setup(isolated)
        c = Chat(live)
        result = c.turn(
            "Order one Mysore Masala Dosa from Chaat Hub 1 under 500 rupees."
        )
        print("Outcome", result, "tools", c.names, flush=True)
        for k, d in c.events:
            if k == "model":
                print("Usage", d, flush=True)
        assert result == "preview"
        assert "place_order" not in c.names
        assert c.turn("yes") == "placed"
        print("Approved", c.outcome, c.names, flush=True)
        assert c.turn("cancel order") == "status"
        assert c.event("order")["status"] == "CANCELED"
        print("Canceled simulation", c.names, flush=True)
    finally:
        logging.disable(logging.NOTSET)
