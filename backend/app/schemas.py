from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

CENTRES = {
    "Bengaluru": (12.96194, 77.59591),
    "Mumbai": (19.05270, 72.87125),
    "Delhi": (28.62273, 77.21590),
    "Hyderabad": (17.38175, 78.45808),
    "Chennai": (13.06303, 80.26685),
    "Pune": (18.51207, 73.86963),
}
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Allergen = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]
Budget = Annotated[int, Field(strict=True, ge=1, le=21474836)]
Address = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=300, pattern=r"^[^\x00]+$"
    ),
]


def canonical(value):
    if not isinstance(value, str):
        return value  # The Literal validator rejects non-string inputs.
    key = "_".join(value.lower().replace("-", " ").split())
    return {
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "peanuts": "peanut",
        "milk": "dairy",
        "eggs": "egg",
        "tree_nuts": "tree_nut",
        "treenut": "tree_nut",
        "soya": "soy",
        "soybean": "soy",
        "shell_fish": "shellfish",
        "wheat": "gluten",
    }.get(key, key)


Allergens = Annotated[
    list[Annotated[Allergen, BeforeValidator(canonical)]], Field(max_length=7)
]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Credentials(Request):
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class Evaluation(Request):
    diet: Diet
    allergens: Allergens
    city: City
    budget: Budget = 500


class Signup(Credentials, Evaluation):
    address: Address


class Changes(Request):
    address: Address | None = None
    diet: Diet | None = None
    allergens: Allergens | None = None
    city: City | None = None
    budget: Budget | None = None

    @model_validator(mode="after")
    def require_values(self):
        if (
            not self.model_fields_set
            or None in self.model_dump(exclude_unset=True).values()
        ):
            raise ValueError("Supply at least one field and omit nulls")
        return self


class ProfileView(Evaluation):
    address: Address
    version: int


class Token(BaseModel):
    token: str
