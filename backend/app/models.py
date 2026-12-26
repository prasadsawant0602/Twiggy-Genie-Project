from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint as Check
from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped
from sqlalchemy.orm import mapped_column as col


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = col(primary_key=True, default=uuid4)
    email: Mapped[str | None] = col(String(320), unique=True)
    password_hash: Mapped[str | None]
    created_at: Mapped[datetime] = col(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (Check("(email IS NULL) = (password_hash IS NULL)"),)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), primary_key=True)
    address: Mapped[str]
    city: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    diet: Mapped[str]
    allergens: Mapped[list[str]] = col(ARRAY(Text))
    budget_paise: Mapped[int]
    version: Mapped[int] = col(default=1)
    __table_args__ = (
        Check("budget_paise > 0 AND version > 0"),
        Check("diet IN ('veg','jain','eggetarian','nonveg')"),
        Check("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
    )


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    digest: Mapped[str] = col(String(64), primary_key=True)
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = col(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = col(DateTime(timezone=True))


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = col(String(4), primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = col(index=True)
    cuisine: Mapped[str] = col(index=True)
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]
    __table_args__ = (
        Check("price_band BETWEEN 1 AND 4 AND rating BETWEEN 0 AND 5"),
        Check("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
    )


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = col(String(5), primary_key=True)
    restaurant_id: Mapped[str] = col(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = col(ARRAY(Text))
    price_paise: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    __table_args__ = (
        Check(
            "veg_type IN ('veg','egg','nonveg') AND (NOT jain_friendly OR veg_type='veg')"
        ),
        Check("spice_level BETWEEN 0 AND 5 AND rating BETWEEN 0 AND 5"),
        Check("price_paise > 0 AND prep_minutes > 0"),
    )


class Cart(Base):
    __tablename__ = "carts"
    id: Mapped[UUID] = col(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), unique=True)
    version: Mapped[int] = col(default=1)
    constraints: Mapped[dict] = col(JSONB, default=dict)
    __table_args__ = (Check("version > 0"),)


class CartItem(Base):
    __tablename__ = "cart_items"
    cart_id: Mapped[UUID] = col(ForeignKey("carts.id"), primary_key=True)
    dish_id: Mapped[str] = col(ForeignKey("dishes.id"), primary_key=True, index=True)
    quantity: Mapped[int]
    __table_args__ = (Check("quantity > 0"),)


class Confirmation(Base):
    __tablename__ = "confirmations"
    digest: Mapped[str] = col(String(64), primary_key=True)
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), index=True)
    cart_id: Mapped[UUID] = col(ForeignKey("carts.id"))
    cart_version: Mapped[int]
    profile_version: Mapped[int]
    quote_digest: Mapped[str] = col(String(64))
    snapshot: Mapped[dict] = col(JSONB)
    second: Mapped[bool]
    expires_at: Mapped[datetime] = col(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = col(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = col(DateTime(timezone=True))
    __table_args__ = (Check("cart_version > 0 AND profile_version > 0"),)


STATUS_CHECK = "status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELED')"


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[UUID] = col(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), index=True)
    confirmation_digest: Mapped[str] = col(
        ForeignKey("confirmations.digest"), unique=True
    )
    snapshot: Mapped[dict] = col(JSONB)
    total_paise: Mapped[int]
    status: Mapped[str]
    placed_at: Mapped[datetime] = col(DateTime(timezone=True), index=True)
    __table_args__ = (Check(STATUS_CHECK), Check("total_paise > 0"))


class OrderItem(Base):
    __tablename__ = "order_items"
    order_id: Mapped[UUID] = col(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = col(ForeignKey("dishes.id"), primary_key=True)
    name: Mapped[str]
    quantity: Mapped[int]
    price_paise: Mapped[int]
    __table_args__ = (Check("quantity BETWEEN 1 AND 50 AND price_paise > 0"),)


class OrderEvent(Base):
    __tablename__ = "order_status_events"
    order_id: Mapped[UUID] = col(ForeignKey("orders.id"), primary_key=True)
    status: Mapped[str] = col(primary_key=True)
    at: Mapped[datetime] = col(DateTime(timezone=True))
    __table_args__ = (Check(STATUS_CHECK),)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[UUID] = col(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), index=True)
    state: Mapped[dict] = col(JSONB, default=dict)
    active: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = col(DateTime(timezone=True))


class ChatTurn(Base):
    __tablename__ = "chat_turns"
    user_id: Mapped[UUID] = col(ForeignKey("users.id"), primary_key=True)
    client_message_id: Mapped[UUID] = col(primary_key=True)
    conversation_id: Mapped[UUID] = col(ForeignKey("conversations.id"), index=True)
    message: Mapped[str]
    events: Mapped[list] = col(JSONB, default=list)
    outcome: Mapped[str] = col(default="processing")
    created_at: Mapped[datetime] = col(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
