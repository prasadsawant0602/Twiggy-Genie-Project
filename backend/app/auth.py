import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import session
from .models import AuthToken, Cart, Profile, User
from .schemas import (
    CENTRES,
    Changes,
    Credentials,
    Evaluation,
    ProfileView,
    Signup,
    Token,
)

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(session)]
hasher = PasswordHasher(type=Type.ID)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def unauthorized():
    return HTTPException(
        401, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"}
    )


def authenticate(
    db: DB,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    if not credentials:
        raise unauthorized()
    token = db.scalar(
        select(AuthToken).where(
            AuthToken.digest == digest(credentials.credentials),
            AuthToken.revoked_at.is_(None),
            AuthToken.expires_at > func.now(),
        )
    )
    if not token:
        raise unauthorized()
    return token


Current = Annotated[AuthToken, Depends(authenticate)]


def issue(db: Session, user: User) -> Token:
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            digest=digest(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    db.commit()
    return Token(token=raw)


def register(db: Session, user: User, data: Evaluation, address: str):
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Email already registered") from None
        raise
    lat, lng = CENTRES[data.city]
    db.add_all(
        [
            Cart(user_id=user.id),
            Profile(
                user_id=user.id,
                address=address,
                city=data.city,
                lat=lat,
                lng=lng,
                diet=data.diet,
                allergens=data.allergens,
                budget_paise=data.budget * 100,
            ),
        ]
    )
    return issue(db, user)


@router.post("/auth/signup", status_code=201)
def signup(data: Signup, db: DB) -> Token:
    user = User(
        email=data.email.lower(),
        password_hash=hasher.hash(data.password.get_secret_value()),
    )
    return register(db, user, data, data.address)


@router.post("/eval/token")
def evaluate(data: Evaluation, db: DB) -> Token:
    return register(db, User(), data, f"Demo address, {data.city}")


@router.post("/auth/login")
def login(data: Credentials, db: DB) -> Token:
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    try:
        hasher.verify(
            user.password_hash if user else dummy_hash, data.password.get_secret_value()
        )
    except VerifyMismatchError:
        raise unauthorized() from None
    if not user:
        raise unauthorized()
    return issue(db, user)


@router.post("/auth/logout", status_code=204)
def logout(db: DB, current: Current):
    from .events import changed

    owner = current.user_id
    current.revoked_at = datetime.now(UTC)
    db.commit()
    changed(owner)


def view(row: Profile) -> ProfileView:
    return ProfileView(
        address=row.address,
        city=row.city,
        diet=row.diet,
        allergens=row.allergens,
        budget=row.budget_paise // 100,
        version=row.version,
    )


@router.get("/profile")
def profile(db: DB, current: Current) -> ProfileView:
    return view(db.get(Profile, current.user_id))


@router.patch("/profile")
def update(data: Changes, db: DB, current: Current) -> ProfileView:
    row = db.get(Profile, current.user_id, with_for_update=True)
    if data.city is not None:
        row.city = data.city
        row.lat, row.lng = CENTRES[data.city]
    if data.budget is not None:
        row.budget_paise = data.budget * 100
    if data.address is not None:
        row.address = data.address
    if data.diet is not None:
        row.diet = data.diet
    if data.allergens is not None:
        row.allergens = data.allergens
    row.version += 1
    from .events import changed

    owner = current.user_id
    result = view(row)
    db.commit()
    changed(owner)
    return result
