"""Rank two distinct menu items from one restaurant. Prices compared in paise."""

import re
from collections import Counter, defaultdict
from itertools import combinations

from sqlalchemy import select

from .models import Order, Restaurant


def preferences(db, owner):
    rows = db.scalars(
        select(Order.snapshot)
        .where(Order.user_id == owner, Order.status == "DELIVERED")
        .order_by(Order.placed_at.desc(), Order.id)
        .limit(20)
    ).all()
    if not rows:
        return {}
    restaurants = Counter(row["restaurant_id"] for row in rows)
    cuisines = dict(
        db.execute(
            select(Restaurant.id, Restaurant.cuisine).where(
                Restaurant.id.in_(list(restaurants))
            )
        ).all()
    )
    return {
        "restaurants": dict(restaurants),
        "cuisines": dict(
            Counter(
                cuisines[r["restaurant_id"]]
                for r in rows
                if r["restaurant_id"] in cuisines
            )
        ),
        "dishes": dict(Counter(i["dish_id"] for row in rows for i in row["items"])),
    }


def base(row):
    return re.sub(r"\s*\((large|regular|small)\)$", "", row["dish_name"].casefold())


def family(row):
    name = base(row)
    if name in {
        "gulab jamun",
        "rasmalai",
        "peanut chikki",
        "fruit custard",
        "chocolate brownie",
    }:
        return "sweet"
    return name.split()[-1]


def optimize(rows, quantity, cap, eta_limit, history):
    menus = defaultdict(dict)
    for row in rows:
        menus[row["restaurant_id"]][row["dish_id"]] = row
    options = []
    for restaurant, menu in menus.items():
        for a, b in combinations(sorted(menu.values(), key=lambda d: d["dish_id"]), 2):
            if base(a) == base(b):
                continue
            pair = (a, b)
            price = sum(round(d["price"] * 100) for d in pair) * quantity
            eta = max(d["eta_minutes"] for d in pair)
            if price > cap * 100 or (eta_limit and eta > eta_limit):
                continue
            repeated = [
                d["dish_name"]
                for d in pair
                if d["dish_id"] in history.get("dishes", {})
            ]
            visits = history.get("restaurants", {}).get(restaurant, 0)
            cuisine = history.get("cuisines", {}).get(a["cuisine"], 0)
            rating = round(sum(d["dish_rating"] for d in pair) / 2, 2)
            score = (
                rating
                + 0.25 * a["rating"]
                + 0.04 * min(3, visits)
                + 0.02 * min(3, cuisine)
                + 0.05 * len(repeated)
            )
            option = {
                "items": list(pair),
                "quantity": quantity,
                "total": price / 100,
                "eta_minutes": eta,
                "rating": rating,
                "repeated": repeated,
                "visits": visits,
                "cuisine_orders": cuisine,
            }
            options.append(
                (
                    (
                        -round(score - (1.0 if family(a) == family(b) else 0), 5),
                        price,
                        eta,
                        restaurant,
                        a["dish_id"],
                        b["dish_id"],
                    ),
                    option,
                )
            )
    if not options:
        return []
    # Give distinct comparisons even when the best-rated pair also wins on cost.
    winners = []
    for label, key in [
        ("Best match", lambda k: k),
        ("Lowest price", lambda k: (k[1], k)),
        ("Fastest", lambda k: (k[2], k)),
    ]:
        _, option = min(options, key=lambda item: key(item[0]))
        if "label" in option:
            option["label"] += " · " + label
        else:
            option["label"] = label
            winners.append(option)
    repeats = [entry for entry in options if entry[1]["repeated"]]
    if repeats and not any(o["repeated"] for o in winners):
        _, again = min(repeats, key=lambda entry: entry[0])
        again["label"] = "Past pick"
        winners.append(again)
    return winners
