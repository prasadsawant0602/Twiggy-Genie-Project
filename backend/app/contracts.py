from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from .schemas import Allergens, Budget, City, Diet, Request

Qty = Annotated[int, Field(strict=True, ge=1, le=50)]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELED"
]


class Limits(Request):
    diet: Diet | None = None
    allergens: Allergens = Field(default_factory=list)
    max_total: Budget | None = None
    max_eta_minutes: int | None = Field(None, strict=True, gt=0)


class Page(Request):
    offset: int = Field(0, ge=0, le=100000)
    limit: int = Field(25, ge=1, le=100)


class Search(Page, Limits):
    query: str = Field("", max_length=120)
    city: City | None = None
    cuisine: str | None = None
    restaurant_name: str = ""
    dish_name: str = ""
    quantity: Qty = 1
    min_price: Budget | None = None
    max_price: Budget | None = None
    min_rating: float = Field(0, ge=0, le=5)
    min_dish_rating: float = Field(0, ge=0, le=5)
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)


class Match(Request):
    restaurant_id: str
    restaurant_name: str
    city: City
    cuisine: str
    rating: float
    dish_id: str
    dish_name: str
    dish_rating: float
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: Allergens
    spice_level: int
    price: float
    eta_minutes: int


class Results(Request):
    matches: list[Match]
    count: int


class Line(Request):
    dish_id: DishID
    quantity: Qty = 1


class Version(Request):
    expected_version: int | None = Field(None, strict=True, gt=0)


class Edit(Version):
    constraints: Limits = Field(default_factory=Limits)
    override_default_budget: StrictBool = False


class Mutation(Edit, Line):
    operation: Literal["add", "set", "remove"] = "add"


class Replacement(Edit):
    items: list[Line] = Field(max_length=25)
    expected_version: int = Field(strict=True, gt=0)

    @model_validator(mode="after")
    def unique(self):
        if len({i.dish_id for i in self.items}) != len(self.items):
            raise ValueError("Duplicate dish")
        return self


class Item(Line):
    name: str
    price: float


class CartRevision(Replacement):
    approved_previous_max_total: Budget | None = Field(
        None,
        description="Only after explicit user approval to replace this exact hard cap with constraints.max_total.",
    )


class BlockedCart(Request):
    code: str
    cart_version: int
    profile_version: int
    items: list[Line]
    constraints: Limits


class Basket(Request):
    cart_version: int
    profile_version: int
    restaurant_id: str | None
    restaurant_name: str | None
    address: str
    city: City
    items: list[Item]
    total: float
    eta_minutes: int
    constraints: Limits
    default_budget_overridden: bool
    simulated: Literal[True] = True


class Challenge(Request):
    quote: Basket
    confirmation_id: str
    expires_at: datetime
    code: Literal["CONFIRMATION_REQUIRED", "HIGH_VALUE_CONFIRMATION_REQUIRED"]


class Place(Request):
    confirmation_id: str = Field(min_length=1, max_length=128)


class Event(Request):
    status: Status
    at: datetime


class Receipt(Request):
    order_id: UUID
    status: Status
    quote: Basket
    history: list[Event]
