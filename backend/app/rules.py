"""Pure decisions shared across discovery and checkout."""

from math import asin, ceil, cos, radians, sin, sqrt
from typing import get_args

from .contracts import Limits
from .schemas import Allergen, canonical


class Rejected(Exception):
    def __init__(self, code, status=409):
        super().__init__(code)
        self.code = code
        self.status = status


DIETS = ("jain", "veg", "eggetarian", "nonveg")


def narrow(*diets):
    if not diets or any(d not in DIETS for d in diets):
        raise Rejected("DIET_VIOLATION")
    return min(diets, key=DIETS.index)


def exclusions(values):
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise Rejected("INVALID_ALLERGEN_METADATA")
    result = {canonical(v) for v in values}
    if result.difference(get_args(Allergen)):
        raise Rejected("INVALID_ALLERGEN_METADATA")
    return result


def eligible(kind, jain, metadata, diet, blocked):
    allowed = {
        "jain": {"veg"},
        "veg": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
    }
    if type(jain) is not bool or (jain and kind != "veg"):
        raise Rejected("DIET_VIOLATION")
    if (diet == "jain" and not jain) or kind not in allowed[narrow(diet)]:
        raise Rejected("DIET_VIOLATION")
    if exclusions(metadata) & blocked:
        raise Rejected("ALLERGEN_VIOLATION")


def merge(old: Limits, new: Limits):
    def minimum(a, b):
        return min(a, b) if a and b else a or b

    return Limits(
        diet=narrow(old.diet or "nonveg", new.diet or "nonveg"),
        allergens=sorted(exclusions(old.allergens) | exclusions(new.allergens)),
        max_total=minimum(old.max_total, new.max_total),
        max_eta_minutes=minimum(old.max_eta_minutes, new.max_eta_minutes),
    )


def eta(lat, lng, target_lat, target_lng, prep):
    a, b, c, d = map(radians, (lat, lng, target_lat, target_lng))
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    km = 12742 * asin(sqrt(min(1, h)))
    return prep + ceil(km * 60 / 25)


def budget(total, default, cap, override):
    if cap is not None and total > cap * 100:
        raise Rejected("BUDGET_EXCEEDED")
    if total > default and not override:
        raise Rejected("DEFAULT_BUDGET_OVERRIDE_REQUIRED")
