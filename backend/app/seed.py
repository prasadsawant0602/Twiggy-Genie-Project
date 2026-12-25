"""Validate the authorized v1 catalogue before a transactional upsert."""

from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from .db import ROOT, engine
from .models import Dish, Restaurant
from .schemas import Allergen, City


class Row(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    id: str
    name: str = Field(min_length=1)
    rating: float = Field(ge=0, le=5)


class RestaurantRow(Row):
    city: City
    cuisine: str = Field(min_length=1)
    description: str = Field(exclude=True, repr=False)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishRow(Row):
    restaurant_id: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]
    price: int = Field(gt=0, le=21474836)
    prep_minutes: int = Field(gt=0)


def validate_ids(restaurants, dishes):
    expected = {f"R{i:03}" for i in range(1, 121)}
    if len(restaurants) != 120 or set(restaurants) != expected:
        raise ValueError("Invalid restaurant IDs")
    if len(dishes) != 3000 or {d[0] for d in dishes} != {
        f"D{i:04}" for i in range(1, 3001)
    }:
        raise ValueError("Invalid dish IDs")
    if Counter(d[1] for d in dishes) != dict.fromkeys(expected, 25):
        raise ValueError("Expected 25 dishes per restaurant")


def load_catalogue(folder=ROOT / "twiggy_genie_v1"):
    restaurants = TypeAdapter(list[RestaurantRow]).validate_json(
        (folder / "restaurants.json").read_bytes()
    )
    dishes = TypeAdapter(list[DishRow]).validate_json(
        (folder / "dishes.json").read_bytes()
    )
    validate_ids([r.id for r in restaurants], [(d.id, d.restaurant_id) for d in dishes])
    if any(d.jain_friendly and d.veg_type != "veg" for d in dishes):
        raise ValueError("Inconsistent Jain flag")
    return [r.model_dump() for r in restaurants], [
        dict(d.model_dump(exclude={"price"}), price_paise=d.price * 100) for d in dishes
    ]


def seed(conn, catalogue):
    for model, rows in zip((Restaurant, Dish), catalogue, strict=True):
        for start in range(0, len(rows), 500):
            stmt = insert(model).values(rows[start : start + 500])
            conn.execute(
                stmt.on_conflict_do_update(
                    index_elements=["id"],
                    set_={k: stmt.excluded[k] for k in rows[0] if k != "id"},
                )
            )
    validate_ids(
        conn.scalars(select(Restaurant.id)).all(),
        conn.execute(select(Dish.id, Dish.restaurant_id)).all(),
    )


if __name__ == "__main__":
    try:
        catalogue = load_catalogue()
        with engine.begin() as conn:
            seed(conn, catalogue)
    except (OSError, ValueError, SQLAlchemyError) as exc:
        raise SystemExit(f"Seed failed: {type(exc).__name__}") from None
    print("Verified 120 restaurants, 3000 dishes, 25 per restaurant")
