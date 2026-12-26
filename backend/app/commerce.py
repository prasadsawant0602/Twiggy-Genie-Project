from sqlalchemy import delete, select

from .contracts import Basket, Limits, Match, Mutation, Replacement, Results, Search
from .models import Cart, CartItem, Dish, Profile, Restaurant
from .rules import Rejected, budget, eligible, eta, exclusions, merge, narrow


def restrictions(profile, limits):
    return narrow(profile.diet, limits.diet or "nonveg"), exclusions(
        profile.allergens
    ) | exclusions(limits.allergens)


def search(db, owner, filters: Search, restaurant_id=None):
    p = db.get(Profile, owner, populate_existing=True)
    f = filters
    if f.city and f.city != p.city:
        raise Rejected("CITY_MISMATCH")
    diet, blocked = restrictions(p, f)
    query = (
        select(Restaurant, Dish)
        .join(Dish)
        .where(
            Restaurant.city == p.city,
            Restaurant.is_open,
            Restaurant.rating >= f.min_rating,
            Dish.rating >= f.min_dish_rating,
            Dish.spice_level.between(f.min_spice, f.max_spice),
        )
    )
    if restaurant_id:
        query = query.where(Restaurant.id == restaurant_id)
    if f.cuisine:
        query = query.where(Restaurant.cuisine.icontains(f.cuisine, autoescape=True))
    if f.min_price:
        query = query.where(Dish.price_paise >= f.min_price * 100)
    if f.max_price:
        query = query.where(Dish.price_paise <= f.max_price * 100)
    if f.max_total:
        query = query.where(Dish.price_paise <= f.max_total * 100 // f.quantity)
    for column, value in (
        (Restaurant.name, f.restaurant_name),
        (Dish.name, f.dish_name),
    ):
        if value:
            query = query.where(column.icontains(value, autoescape=True))
    if f.query:
        query = query.where(
            Restaurant.name.icontains(f.query, autoescape=True)
            | Dish.name.icontains(f.query, autoescape=True)
        )
    matches = []
    count = 0
    for r, d in db.execute(
        query.order_by(Restaurant.id, Dish.id).execution_options(populate_existing=True)
    ):
        try:
            eligible(d.veg_type, d.jain_friendly, d.allergens, diet, blocked)
        except Rejected:
            continue
        minutes = eta(p.lat, p.lng, r.lat, r.lng, d.prep_minutes)
        if f.max_eta_minutes and minutes > f.max_eta_minutes:
            continue
        if f.offset <= count < f.offset + f.limit:
            matches.append(
                Match(
                    restaurant_id=r.id,
                    restaurant_name=r.name,
                    city=r.city,
                    cuisine=r.cuisine,
                    rating=r.rating,
                    dish_id=d.id,
                    dish_name=d.name,
                    dish_rating=d.rating,
                    veg_type=d.veg_type,
                    jain_friendly=d.jain_friendly,
                    allergens=sorted(exclusions(d.allergens)),
                    spice_level=d.spice_level,
                    price=d.price_paise / 100,
                    eta_minutes=minutes,
                )
            )
        count += 1
    return Results(matches=matches, count=count)


def lock_cart(db, owner, expected=None):
    p = db.get(Profile, owner, with_for_update=True, populate_existing=True)
    cart = db.scalar(
        select(Cart)
        .where(Cart.user_id == owner)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if expected is not None and cart.version != expected:
        raise Rejected("VERSION_CONFLICT")
    return p, cart


def quantities(db, cart):
    return dict(
        db.execute(
            select(CartItem.dish_id, CartItem.quantity).where(
                CartItem.cart_id == cart.id
            )
        ).all()
    )


def unpack(stored):
    data = stored.get("limits", {}).copy()
    if cap := data.pop("max_total_paise", None):
        data["max_total"] = cap // 100
    return Limits(**data)


def basket(snapshot):
    return Basket(
        **{
            key: snapshot[key]
            for key in (
                "cart_version",
                "profile_version",
                "restaurant_id",
                "restaurant_name",
                "address",
                "city",
                "eta_minutes",
            )
        },
        constraints=unpack(snapshot["constraints"]),
        default_budget_overridden=bool(snapshot["constraints"].get("approved_paise")),
        total=snapshot["total_paise"] / 100,
        items=[
            {
                "dish_id": i["dish_id"],
                "quantity": i["quantity"],
                "name": i["name"],
                "price": i["price_paise"] / 100,
            }
            for i in snapshot["items"]
        ],
    )


def quote(db, p, cart, lines, request=None, override=False, previous_cap=None):
    prior = unpack(cart.constraints)
    if previous_cap is not None:
        if previous_cap != prior.max_total or not request or not request.max_total:
            raise Rejected("VERSION_CONFLICT")
        prior.max_total = request.max_total
    limits = merge(prior, request or Limits())
    diet, blocked = restrictions(p, limits)
    snapshot = {
        "cart_version": cart.version,
        "profile_version": p.version,
        "restaurant_id": None,
        "restaurant_name": None,
        "address": p.address,
        "city": p.city,
        "items": [],
        "total_paise": 0,
        "eta_minutes": 0,
        "constraints": {},
    }
    if not lines:
        return snapshot
    if any(type(q) is not int or not 1 <= q <= 50 for q in lines.values()):
        raise Rejected("INVALID_QUANTITY", 422)
    # Shared catalogue locks in seed order. Recheck membership after locking dishes.
    restaurants = db.scalars(
        select(Restaurant)
        .where(Restaurant.id.in_(select(Dish.restaurant_id).where(Dish.id.in_(lines))))
        .order_by(Restaurant.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all()
    if len(restaurants) > 1:
        raise Rejected("MULTIPLE_RESTAURANTS")
    if not restaurants:
        raise Rejected("DISH_NOT_FOUND", 404)
    r = restaurants[0]
    if r.city != p.city:
        raise Rejected("CITY_MISMATCH")
    if not r.is_open:
        raise Rejected("RESTAURANT_CLOSED")
    dishes = db.scalars(
        select(Dish)
        .where(Dish.id.in_(lines), Dish.restaurant_id == r.id)
        .order_by(Dish.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all()
    if len(dishes) != len(lines):
        raise Rejected("DISH_NOT_FOUND", 404)
    total = 0
    for d in dishes:
        eligible(d.veg_type, d.jain_friendly, d.allergens, diet, blocked)
        total += d.price_paise * lines[d.id]
        snapshot["items"].append(
            {
                "dish_id": d.id,
                "name": d.name,
                "quantity": lines[d.id],
                "price_paise": d.price_paise,
            }
        )
    minutes = eta(p.lat, p.lng, r.lat, r.lng, max(d.prep_minutes for d in dishes))
    if limits.max_eta_minutes and minutes > limits.max_eta_minutes:
        raise Rejected("ETA_EXCEEDED")
    approved = (
        cart.constraints.get("profile_version") == p.version
        and cart.constraints.get("approved_paise", 0) >= total
    )
    budget(total, p.budget_paise, limits.max_total, override or approved)
    values = limits.model_dump(exclude={"max_total"})
    if limits.max_total:
        values["max_total_paise"] = limits.max_total * 100
    stored = {"limits": values}
    if total > p.budget_paise:
        stored.update(profile_version=p.version, approved_paise=total)
    snapshot.update(
        restaurant_id=r.id,
        restaurant_name=r.name,
        total_paise=total,
        eta_minutes=minutes,
        constraints=stored,
    )
    return snapshot


def view_cart(db, owner):
    from .contracts import BlockedCart, Line

    p, cart = lock_cart(db, owner)
    lines = quantities(db, cart)
    try:
        return basket(quote(db, p, cart, lines))
    except Rejected as error:
        # Allow explicit removal or replacement even after profile/catalogue changes.
        return BlockedCart(
            code=error.code,
            cart_version=cart.version,
            profile_version=p.version,
            constraints=unpack(cart.constraints),
            items=[Line(dish_id=k, quantity=v) for k, v in sorted(lines.items())],
        )


def write_cart(db, cart, lines, constraints):
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    db.add_all(
        [CartItem(cart_id=cart.id, dish_id=d, quantity=q) for d, q in lines.items()]
    )
    cart.constraints = constraints
    cart.version += 1


def edit_cart(db, owner, edit: Mutation | Replacement):
    p, cart = lock_cart(db, owner, edit.expected_version)
    if isinstance(edit, Replacement):
        lines = {item.dish_id: item.quantity for item in edit.items}
    else:
        lines = quantities(db, cart)
        key = edit.dish_id
        if edit.operation == "remove":
            if lines.pop(key, None) is None:
                raise Rejected("ITEM_NOT_FOUND", 404)
        elif edit.operation == "set":
            lines[key] = edit.quantity
        else:
            lines[key] = lines.get(key, 0) + edit.quantity
    snapshot = quote(
        db,
        p,
        cart,
        lines,
        edit.constraints,
        edit.override_default_budget,
        getattr(edit, "approved_previous_max_total", None),
    )
    write_cart(db, cart, lines, snapshot["constraints"])
    snapshot["cart_version"] = cart.version
    from .events import changed

    result = basket(snapshot)
    db.commit()
    changed(owner)
    return result
