import pytest
from sqlalchemy import select

from app.db import database_url
from app.models import Dish, Restaurant
from app.seed import DishRow, load_catalogue, seed, validate_ids


def test_seed_twice(db):
    rows = load_catalogue()
    assert all("description" not in row for row in rows[0])
    for _ in range(2):
        seed(db.connection(), rows)
        assert dict(db.execute(select(Dish.id, Dish.price_paise)).all()) == {
            d["id"]: d["price_paise"] for d in rows[1]
        }
    assert set(db.scalars(select(Dish.spice_level))) == set(range(6))
    assert "description" not in Restaurant.__table__.columns


def test_invalid_catalogue():
    restaurants, dishes = load_catalogue()
    ids = [r["id"] for r in restaurants]
    pairs = [(d["id"], d["restaurant_id"]) for d in dishes]
    with pytest.raises(ValueError):
        validate_ids(ids, pairs[1:] + pairs[1:2])
    with pytest.raises(ValueError):
        validate_ids(ids, [(pairs[0][0], "R999")] + pairs[1:])
    dish = dishes[0].copy()
    dish["price"] = dish.pop("price_paise") // 100
    DishRow(**dish)
    for changes in ({"spice_level": 6}, {"allergens": ["unknown"]}, {"price": 0}):
        with pytest.raises(ValueError):
            DishRow(**(dish | changes))


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_url(scheme):
    url = database_url(f"{scheme}://example.org/db?channel_binding=require")
    assert url.drivername == "postgresql+psycopg"
    assert url.query == {"sslmode": "require", "channel_binding": "require"}
