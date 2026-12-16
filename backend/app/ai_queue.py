"""Durable, bounded AI retries. Workers create drafts only."""

import logging
import math
import time
from datetime import datetime, timedelta
from threading import Event, Thread
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from sqlalchemy import and_, or_, select
from starlette.requests import Request as WorkerRequest

from .ai import AIPlanInput, AIPlanOut, check_family, generate_plan
from .common import DB, APIModel, Problem, lock_context, owned
from .identity import Current
from .models import AIPlanRequest, User, now

router = APIRouter(tags=["ai"])
MAX_ATTEMPTS = 6
logger = logging.getLogger("up.ai.queue")


class RequestOut(APIModel):
    id: UUID
    status: Literal["queued", "running", "ready", "failed", "cancelled"]
    attempts: int
    next_attempt_at: datetime
    request: AIPlanInput
    result: AIPlanOut | None = None
    error: str | None = None


class RequestsOut(APIModel):
    items: list[RequestOut]


def output(row):
    return RequestOut(
        id=row.id,
        status=row.status,
        attempts=row.attempts,
        next_attempt_at=row.next_attempt_at,
        request=row.request_body,
        result=row.result,
        error=row.error,
    )


@router.post("/ai/week-plan-requests", response_model=RequestOut, status_code=202)
def enqueue(
    body: AIPlanInput, request: Request, response: Response, db: DB, user: Current
):
    if body.provider != "automatic":
        raise Problem(422, "Hàng chờ hỗ trợ chế độ AI tự động.")
    if not any(
        getattr(request.app.state, name).enabled
        for name in ("llm_provider", "groq_provider", "openrouter_provider")
    ):
        raise Problem(503, "Chưa cấu hình dịch vụ AI trên máy chủ.")
    lock_context(db, user.id)
    data = body.model_dump(mode="json", by_alias=True)
    active = db.scalar(
        select(AIPlanRequest).where(
            AIPlanRequest.user_id == user.id,
            AIPlanRequest.status.in_(["queued", "running"]),
            AIPlanRequest.dismissed.is_(False),
        )
    )
    if active:
        if active.request_body != data:
            raise Problem(
                409,
                "Bạn có yêu cầu đang chờ. Hủy yêu cầu đó trước khi gửi yêu cầu mới.",
            )
        row = active
    else:
        row = AIPlanRequest(
            user_id=user.id,
            family_id=request.state.up_family,
            request_body=data,
            next_attempt_at=now(),
            attempts=0,
            status="queued",
            dismissed=False,
        )
        db.add(row)
        db.flush()
    response.headers["Location"] = "/api/v1/ai/week-plan-requests/" + str(row.id)
    return output(row)


@router.get("/ai/week-plan-requests", response_model=RequestsOut)
def pending(db: DB, user: Current):
    rows = db.scalars(
        select(AIPlanRequest)
        .where(AIPlanRequest.user_id == user.id, AIPlanRequest.dismissed.is_(False))
        .order_by(AIPlanRequest.created_at.desc())
        .limit(10)
    )
    return RequestsOut(items=[output(row) for row in rows])


@router.get("/ai/week-plan-requests/{id}", response_model=RequestOut)
def read_request(id: UUID, db: DB, user: Current):
    return output(owned(db, AIPlanRequest, id, user.id))


@router.delete("/ai/week-plan-requests/{id}", status_code=204)
def cancel_request(id: UUID, db: DB, user: Current):
    lock_context(db, user.id)
    row = owned(db, AIPlanRequest, id, user.id, lock=True)
    row.dismissed = True
    if row.status in {"queued", "running"}:
        row.status = "cancelled"
        row.lease_id = None
    row.updated_at = now()
    return Response(status_code=204)


def chain_lease_seconds(app):
    """Cover all model calls plus one repair, network phases and commit time."""
    budgets = [
        2 * p.timeout_seconds + min(5, p.timeout_seconds)
        for name in ("llm_provider", "groq_provider", "openrouter_provider")
        if (p := getattr(app.state, name)).enabled
        for _ in p.models
    ]
    return max(240, math.ceil(sum(budgets) + max(budgets, default=0) + 60))


def process_one(app):
    """Claim one due request. No locks or DB transaction span network I/O."""
    with app.state.sessions.begin() as db:
        row = db.scalar(
            select(AIPlanRequest)
            .where(
                AIPlanRequest.dismissed.is_(False),
                or_(
                    and_(
                        AIPlanRequest.status == "queued",
                        AIPlanRequest.next_attempt_at <= now(),
                    ),
                    and_(
                        AIPlanRequest.status == "running",
                        AIPlanRequest.lease_until <= now(),
                    ),
                ),
            )
            .order_by(AIPlanRequest.next_attempt_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if row is None:
            return False
        row.status, row.lease_id = "running", uuid4()
        row.lease_until = now() + timedelta(seconds=chain_lease_seconds(app))
        row.attempts += 1
        row.updated_at = now()
        job_id, user_id, family_id, lease, data = (
            row.id,
            row.user_id,
            row.family_id,
            row.lease_id,
            row.request_body,
        )
    request = WorkerRequest(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/ai/week-plans",
            "headers": [],
            "scheme": "https",
            "server": ("localhost", 443),
            "app": app,
            "state": {"up_family": family_id, "ai_job_id": job_id, "ai_lease": lease},
        }
    )
    try:
        check_family(request, user_id, family_id)
        with app.state.sessions() as db:
            user = db.get(User, user_id)
        generate_plan(AIPlanInput.model_validate(data), request, Response(), user)
    except Exception as error:  # noqa: BLE001 - Persist failures and keep the worker alive.
        status = error.status if isinstance(error, Problem) else 500
        if not isinstance(error, Problem):
            logger.error("AI queue failure %s", type(error).__name__)
        with app.state.sessions.begin() as db:
            lock_context(db, user_id)
            row = db.scalar(
                select(AIPlanRequest)
                .where(AIPlanRequest.id == job_id)
                .with_for_update()
            )
            if row is None or row.status != "running" or row.lease_id != lease:
                return True
            row.updated_at = now()
            if status in {429, 503, 500} and row.attempts < MAX_ATTEMPTS:
                row.status = "queued"
                providers = [
                    getattr(app.state, name)
                    for name in ("llm_provider", "groq_provider", "openrouter_provider")
                ]
                available_in = min(
                    (
                        max(0, p.cooldown_until - time.monotonic())
                        for p in providers
                        if p.enabled
                    ),
                    default=0,
                )
                delay = max(
                    min(300, 30 * 2 ** (row.attempts - 1)), math.ceil(available_in)
                )
                row.next_attempt_at = now() + timedelta(seconds=delay)
                row.error = "AI đang bận. UP đã giữ yêu cầu và sẽ tự thử lại."
            else:
                row.status = "failed"
                row.error = (
                    error.detail
                    if isinstance(error, Problem) and status not in {429, 503}
                    else "AI vẫn chưa sẵn sàng sau 6 lần thử. Yêu cầu còn được giữ để bạn gửi lại."
                )
            row.lease_id = None
            row.lease_until = None
    return True


def start_worker(app):
    stop = Event()

    def work():
        while not stop.is_set():
            try:
                process_one(app)
            except Exception as error:  # noqa: BLE001 - Persist failures and keep the worker alive.
                logger.error("AI queue worker failure %s", type(error).__name__)
            stop.wait(3)

    thread = Thread(target=work, name="up-ai-queue", daemon=True)
    thread.start()
    return stop, thread
