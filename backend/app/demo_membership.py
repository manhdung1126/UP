"""A manual Free/Premium switch for the course demo, without payment processing."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import StrictBool
from sqlalchemy import func, select

from .common import APIModel, DB, Problem
from .identity import Current
from .models import DemoMembership, User, now

# These presentation-only routes are separate from the reviewed Course Core API.
router = APIRouter(prefix="/demo", include_in_schema=False)


class MembershipOut(APIModel):
    user_id: UUID
    is_premium: bool
    is_admin: bool


class AccountOut(APIModel):
    id: UUID
    display_name: str
    email: str
    is_premium: bool
    is_admin: bool
    created_at: datetime


class AccountList(APIModel):
    items: list[AccountOut]
    total: int
    page: int
    size: int


class PremiumInput(APIModel):
    is_premium: StrictBool


def is_admin(request, user):
    return user.email.lower() in request.app.state.demo_admin_emails


def require_admin(request, user):
    if not is_admin(request, user):
        raise Problem(403, "Chỉ quản trị viên được thay đổi gói tài khoản.")


@router.get("/membership", response_model=MembershipOut)
def membership(request: Request, db: DB, user: Current):
    row = db.get(DemoMembership, user.id)
    return MembershipOut(
        user_id=user.id,
        is_premium=bool(row and row.is_premium),
        is_admin=is_admin(request, user),
    )


@router.get("/accounts", response_model=AccountList)
def accounts(
    request: Request,
    db: DB,
    user: Current,
    q: str = Query(default="", max_length=254),
    page: int = Query(default=1, ge=1),
):
    require_admin(request, user)
    filters = []
    if q.strip():
        term = q.strip().lower()
        filters.append(
            func.lower(User.email).contains(term, autoescape=True)
            | func.lower(User.display_name).contains(term, autoescape=True)
        )
    total = db.scalar(select(func.count()).select_from(User).where(*filters))
    rows = db.execute(
        select(User, DemoMembership.is_premium)
        .outerjoin(DemoMembership, DemoMembership.user_id == User.id)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id)
        .offset((page - 1) * 20)
        .limit(20)
    )
    return AccountList(
        items=[
            AccountOut(
                id=account.id,
                display_name=account.display_name,
                email=account.email,
                is_premium=bool(premium),
                is_admin=is_admin(request, account),
                created_at=account.created_at,
            )
            for account, premium in rows
        ],
        total=total,
        page=page,
        size=20,
    )


@router.put("/accounts/{id}/premium", response_model=MembershipOut)
def set_premium(id: UUID, body: PremiumInput, request: Request, db: DB, user: Current):
    require_admin(request, user)
    # Serialize changes to the same account, including its first membership row.
    account = db.scalar(select(User).where(User.id == id).with_for_update())
    if account is None:
        raise Problem(404, "Không tìm thấy tài khoản.")
    row = db.get(DemoMembership, id)
    if row is None:
        row = DemoMembership(user_id=id)
        db.add(row)
    row.is_premium = body.is_premium
    row.updated_at = now()
    db.flush()
    return MembershipOut(
        user_id=id,
        is_premium=row.is_premium,
        is_admin=is_admin(request, account),
    )
