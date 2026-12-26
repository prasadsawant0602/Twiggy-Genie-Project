"""Opt-in Gemini check using synthetic text. Never send account or catalogue data."""

import asyncio
import logging

import pytest

from app.intent import extract


@pytest.mark.parametrize(
    "text",
    [
        "Mujhe 500 rupaye ke andar veg dosa dikhao, bina moongfali ke.",
        "मुझे 500 रुपये में शाकाहारी डोसा दिखाओ, मूंगफली के बिना।",
    ],
    ids=["hinglish", "hindi"],
)
def test_language(text):
    logging.disable(logging.CRITICAL)
    try:
        intent, _ = asyncio.run(extract(text))
        assert intent.action in {"search", "recommend"}
        assert intent.diet == "veg" and intent.max_total == 500
        assert "peanut" in intent.allergens
        assert "dosa" in (intent.dish or "").lower()
    finally:
        logging.disable(logging.NOTSET)


def test_hinglish_order(live, isolated):
    from chat_helpers import Chat, setup

    logging.disable(logging.CRITICAL)
    try:
        setup(isolated)
        c = Chat(live)
        assert (
            c.turn(
                "Chaat Hub 1 se ek Mysore Masala Dosa order karo, 500 rupaye ke andar."
            )
            == "preview"
        )
        quote = c.event("preview")["quote"]
        assert quote["items"][0]["dish_id"] == "D0001"
        assert quote["constraints"]["max_total"] == 500
        assert "place_order" not in c.names
        assert c.turn("yes") == "placed"
        assert c.turn("cancel order") == "status"
        assert c.event("order")["status"] == "CANCELED"
        c.http.close()
    finally:
        logging.disable(logging.NOTSET)
