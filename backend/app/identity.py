import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, Depends, Request
from pydantic import Field, field_validator
from sqlalchemy import select, update

from .common import DB, APIModel, Problem, problem_response
from .models import PlanningContext, RefreshToken, User, now

router = APIRouter(tags=["auth"])


class RegisterRequest(APIModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=72)
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if (
            value.count("@") != 1
            or "." not in value.split("@")[1]
            or any(c.isspace() for c in value)
        ):
            raise ValueError("Email không hợp lệ.")
        return value

    @field_validator("display_name")
    @classmethod
    def valid_name(cls, value):
        if not value.strip():
            raise ValueError("Tên không được trống.")
        return value.strip()


class LoginRequest(APIModel):
    email: str
    password: str


class RefreshRequest(APIModel):
    refresh_token: str = Field(min_length=1, max_length=200)


class UserResponse(APIModel):
    id: UUID
    email: str
    display_name: str
    timezone: str
    created_at: datetime


class TokenPair(APIModel):
    access_token: str
    refresh_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int = 900


def password_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return salt.hex() + ":" + digest.hex()


def verify_password(password, encoded):
    salt, expected = encoded.split(":")
    actual = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    )
    return hmac.compare_digest(actual.hex(), expected)


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue_tokens(db, user, secret, family=None):
    family = family or uuid4()
    refresh = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family,
            token_hash=token_hash(refresh),
            expires_at=now() + timedelta(days=7),
        )
    )
    issued = now()
    access = jwt.encode(
        {
            "sub": str(user.id),
            "fid": str(family),
            "iat": issued,
            "exp": issued + timedelta(minutes=15),
            "jti": str(uuid4()),
            "iss": "up-core",
            "aud": "up-core",
        },
        secret,
        algorithm="HS256",
    )
    db.flush()
    return TokenPair(access_token=access, refresh_token=refresh)


def current_user(request: Request, db: DB):
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Problem(401, "Cần đăng nhập để sử dụng API.")
    try:
        claims = jwt.decode(
            token,
            request.app.state.jwt_secret,
            algorithms=["HS256"],
            audience="up-core",
            issuer="up-core",
            options={"require": ["sub", "fid", "exp", "iat", "jti"]},
        )
        user_id, family = UUID(claims["sub"]), UUID(claims["fid"])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise Problem(401, "Access token không hợp lệ hoặc đã hết hạn.")
    user = db.get(User, user_id)
    revoked = db.scalar(
        select(RefreshToken.id)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == family,
            RefreshToken.revoked_at.is_not(None),
        )
        .limit(1)
    )
    if user is None or revoked:
        raise Problem(401, "Phiên đăng nhập đã bị thu hồi.")
    return user


Current = Annotated[User, Depends(current_user)]


@router.post("/auth/register", response_model=UserResponse, status_code=201)
def register(body: RegisterRequest, db: DB):
    # A unique constraint also handles concurrent registrations of the same email.
    if db.scalar(select(User.id).where(User.email == body.email)):
        raise Problem(409, "Email đã được đăng ký.")
    user = User(
        email=body.email,
        display_name=body.display_name,
        password_hash=password_hash(body.password),
    )
    db.add(user)
    db.flush()
    db.add(PlanningContext(user_id=user.id, revision=0))
    db.flush()
    return user


@router.post("/auth/login", response_model=TokenPair)
def login(body: LoginRequest, request: Request, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    encoded = user.password_hash if user else request.app.state.dummy_password
    valid = verify_password(body.password, encoded)
    if not user or not valid:
        raise Problem(401, "Email hoặc mật khẩu không đúng.")
    return issue_tokens(db, user, request.app.state.jwt_secret)


@router.post("/auth/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, request: Request, db: DB):
    record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash(body.refresh_token)
        )
    )
    if record is None:
        raise Problem(401, "Refresh token không hợp lệ.")
    # Lock the user first to serialize every rotation/revocation of their token families.
    user = db.scalar(select(User).where(User.id == record.user_id).with_for_update())
    record = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.id == record.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if record.used_at is not None or record.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == record.family_id)
            .values(revoked_at=now())
        )
        # Returning the error commits the family revocation through the shared unit of work.
        return problem_response(
            401, "Refresh token đã được sử dụng. Phiên đã bị thu hồi.", request.url.path
        )
    if record.expires_at <= now():
        raise Problem(401, "Refresh token đã hết hạn.")
    record.used_at = now()
    return issue_tokens(db, user, request.app.state.jwt_secret, record.family_id)


@router.get("/users/me", response_model=UserResponse, tags=["users"])
def me(user: Current):
    return user
