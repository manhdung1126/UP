from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request, Response
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import func, select

from .changes import record_change, snapshot
from .common import (
    DB,
    APIModel,
    Problem,
    aware,
    bump_context,
    check_version,
    etag,
    lock_context,
    owned,
    page_query,
    touch,
)
from .identity import Current
from .models import Event, Task, now
from .scheduling import ScheduleBlock

router = APIRouter(tags=["planner"])


def schedule_blocks(db, user_id, start, end, limit):
    """Bounded read interface; caller holds the planning context lock."""
    events = db.execute(
        select(Event.id, Event.title, Event.start_at, Event.end_at)
        .where(
            Event.user_id == user_id,
            Event.deleted_at.is_(None),
            Event.start_at < end,
            Event.end_at > start,
        )
        .order_by(Event.start_at, Event.id)
        .limit(limit)
    )
    return [
        ScheduleBlock(
            "event",
            event.id,
            event.title,
            aware(event.start_at),
            aware(event.end_at),
            "fixed",
        )
        for event in events
    ]


def planning_context(db, user_id, start, end):
    """Called under the user's context lock; expose only scheduling constraints."""
    events = db.scalars(
        select(Event).where(
            Event.user_id == user_id,
            Event.deleted_at.is_(None),
            Event.start_at < end,
            Event.end_at > start,
        )
    ).all()
    tasks = db.scalars(
        select(Task)
        .where(
            Task.user_id == user_id, Task.deleted_at.is_(None), Task.status != "done"
        )
        .order_by(Task.id)
    ).all()
    return {
        "busyWindows": [
            {
                "startAt": aware(e.start_at).isoformat(),
                "endAt": aware(e.end_at).isoformat(),
            }
            for e in events
        ],
        "openTaskConstraints": [
            {
                "taskId": str(t.id),
                "estimateMinutes": t.estimate_minutes,
                "dueAt": aware(t.due_at).isoformat() if t.due_at else None,
            }
            for t in tasks
        ],
    }


def validate_plan_task(db, user_id, item):
    minutes = (item.end_at - item.start_at).total_seconds() / 60
    if item.payload.estimate_minutes > minutes:
        raise Problem(422, "Khung giờ công việc ngắn hơn estimateMinutes.")
    task_id = item.payload.task_id
    if task_id is not None:
        task = db.scalar(
            select(Task).where(
                Task.id == task_id, Task.user_id == user_id, Task.deleted_at.is_(None)
            )
        )
        if task is None or task.status == "done":
            raise Problem(422, "Task tham chiếu không khả dụng cho kế hoạch này.")
        if task.due_at and item.end_at > task.due_at:
            raise Problem(422, "Lịch công việc vượt deadline.")


def create_plan_task_event(db, user_id, item):
    """Caller owns the context lock and transaction; never commits here."""
    validate_plan_task(db, user_id, item)
    refs = []
    task_id = item.payload.task_id
    if task_id is None:
        task = Task(
            user_id=user_id,
            title=item.title,
            priority=item.payload.priority,
            estimate_minutes=item.payload.estimate_minutes,
        )
        db.add(task)
        db.flush()
        task_id = task.id
        refs.append((task.id, f"/api/v1/tasks/{task.id}"))
    event = Event(
        user_id=user_id,
        title=item.title,
        category="week-plan",
        task_id=task_id,
        start_at=item.start_at,
        end_at=item.end_at,
    )
    db.add(event)
    db.flush()
    refs.append((event.id, f"/api/v1/events/{event.id}"))
    return refs


class TaskCreate(APIModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    status: Literal["todo", "doing", "done"] = "todo"
    priority: Literal["low", "medium", "high"] = "medium"
    due_at: AwareDatetime | None = None
    estimate_minutes: int | None = Field(default=None, ge=1)


class TaskPatch(APIModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: Literal["todo", "doing", "done"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    due_at: AwareDatetime | None = None
    estimate_minutes: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set:
            raise ValueError("Cần ít nhất một trường cập nhật.")
        if any(
            getattr(self, n) is None
            for n in self.model_fields_set & {"title", "status", "priority"}
        ):
            raise ValueError("title, status và priority không nhận null.")
        return self


class TaskOut(TaskCreate):
    id: UUID
    version: int
    created_at: datetime
    updated_at: datetime


class TaskList(APIModel):
    items: list[TaskOut]
    page: int
    size: int
    total: int


class EventCreate(APIModel):
    title: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=120)
    start_at: AwareDatetime
    end_at: AwareDatetime
    task_id: UUID | None = None

    @model_validator(mode="after")
    def interval(self):
        if self.end_at <= self.start_at:
            raise ValueError("endAt phải sau startAt.")
        return self


class EventOut(EventCreate):
    id: UUID
    version: int
    created_at: datetime
    updated_at: datetime


class EventPatch(APIModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=120)
    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None
    task_id: UUID | None = None

    @model_validator(mode="after")
    def fields_valid(self):
        if not self.model_fields_set or any(
            getattr(self, f) is None
            for f in self.model_fields_set & {"title", "start_at", "end_at"}
        ):
            raise ValueError(
                "Cần trường cập nhật; title/startAt/endAt không nhận null."
            )
        return self


class EventList(APIModel):
    items: list[EventOut]
    page: int
    size: int
    total: int


@router.get("/tasks", response_model=TaskList)
def list_tasks(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    sort: Literal[
        "createdAt", "-createdAt", "dueAt", "-dueAt", "title", "-title"
    ] = "-createdAt",
    status: Literal["todo", "doing", "done"] | None = None,
    due_from: AwareDatetime | None = Query(None, alias="dueFrom"),
    due_to: AwareDatetime | None = Query(None, alias="dueTo"),
):
    page, size = page_query(page, size)
    if due_from and due_to and due_from > due_to:
        raise Problem(422, "dueFrom phải trước hoặc bằng dueTo.")
    query = select(Task).where(Task.user_id == user.id, Task.deleted_at.is_(None))
    if status:
        query = query.where(Task.status == status)
    if due_from:
        query = query.where(Task.due_at >= due_from)
    if due_to:
        query = query.where(Task.due_at <= due_to)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    column = {"createdAt": Task.created_at, "dueAt": Task.due_at, "title": Task.title}[
        sort.lstrip("-")
    ]
    query = query.order_by(
        column.desc() if sort.startswith("-") else column.asc(), Task.id
    )
    return {
        "items": db.scalars(query.offset((page - 1) * size).limit(size)).all(),
        "page": page,
        "size": size,
        "total": total,
    }


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, response: Response, db: DB, user: Current):
    context = lock_context(db, user.id)
    task = Task(user_id=user.id, **body.model_dump())
    db.add(task)
    bump_context(context)
    db.flush()
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    etag(response, task)
    return task


def active_task(db, resource_id, user_id, lock=False):
    task = owned(db, Task, resource_id, user_id, lock)
    if task.deleted_at:
        raise Problem(404, "Không tìm thấy công việc.")
    return task


@router.get("/tasks/{id}", response_model=TaskOut)
def get_task(id: UUID, response: Response, db: DB, user: Current):
    task = active_task(db, id, user.id)
    etag(response, task)
    return task


@router.patch(
    "/tasks/{id}",
    response_model=TaskOut,
    openapi_extra={
        "parameters": [
            {
                "name": "If-Match",
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        ]
    },
)
def patch_task(
    id: UUID,
    body: TaskPatch,
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context = lock_context(db, user.id)
    task = active_task(db, id, user.id, True)
    check_version(task, request.headers.get("If-Match"))
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(task, key, value)
    touch(task)
    bump_context(context)
    db.flush()
    etag(response, task)
    return task


@router.delete(
    "/tasks/{id}",
    status_code=204,
    openapi_extra={
        "parameters": [
            {
                "name": "If-Match",
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        ]
    },
)
def delete_task(id: UUID, request: Request, db: DB, user: Current):
    context = lock_context(db, user.id)
    task = active_task(db, id, user.id, True)
    check_version(task, request.headers.get("If-Match"))
    events = db.scalars(
        select(Event)
        .where(
            Event.task_id == id, Event.user_id == user.id, Event.deleted_at.is_(None)
        )
        .with_for_update()
    ).all()
    for event in events:
        event.task_id = None
        touch(event)
    task.deleted_at = now()
    touch(task)
    bump_context(context)
    db.flush()
    return Response(status_code=204)


@router.get("/events", response_model=EventList)
def list_events(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    from_: AwareDatetime | None = Query(None, alias="from"),
    to: AwareDatetime | None = None,
    local_date: date | None = Query(None, alias="date"),
    sort: Literal[
        "startAt", "-startAt", "createdAt", "-createdAt", "title", "-title"
    ] = "startAt",
):
    page, size = page_query(page, size)
    if from_ and to and from_ >= to:
        raise Problem(422, "from phải trước to.")
    query = select(Event).where(Event.user_id == user.id, Event.deleted_at.is_(None))
    if local_date:
        zone = ZoneInfo(user.timezone)
        day_start = datetime.combine(local_date, time.min, zone).astimezone(UTC)
        day_end = datetime.combine(
            local_date + timedelta(days=1), time.min, zone
        ).astimezone(UTC)
        query = query.where(Event.end_at > day_start, Event.start_at < day_end)
    if from_:
        query = query.where(Event.end_at > from_)
    if to:
        query = query.where(Event.start_at < to)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    column = {
        "startAt": Event.start_at,
        "createdAt": Event.created_at,
        "title": Event.title,
    }[sort.lstrip("-")]
    items = db.scalars(
        query.order_by(column.desc() if sort.startswith("-") else column, Event.id)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return {"items": items, "page": page, "size": size, "total": total}


@router.post("/events", response_model=EventOut, status_code=201)
def create_event(body: EventCreate, response: Response, db: DB, user: Current):
    context = lock_context(db, user.id)
    if body.task_id:
        active_task(db, body.task_id, user.id)
    event = Event(user_id=user.id, **body.model_dump())
    db.add(event)
    bump_context(context)
    db.flush()
    response.headers["Location"] = f"/api/v1/events/{event.id}"
    etag(response, event)
    return event


@router.get("/events/{id}", response_model=EventOut)
def get_event(id: UUID, response: Response, db: DB, user: Current):
    event = active_event(db, id, user.id)
    etag(response, event)
    return event


def active_event(db, id, user_id, lock=False):
    event = owned(db, Event, id, user_id, lock)
    if event.deleted_at:
        raise Problem(404, "Không tìm thấy lịch.")
    return event


@router.patch(
    "/events/{id}",
    response_model=EventOut,
    openapi_extra={
        "parameters": [
            {
                "name": "If-Match",
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        ]
    },
)
def patch_event(
    id: UUID,
    body: EventPatch,
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context = lock_context(db, user.id)
    event = active_event(db, id, user.id, True)
    check_version(event, request.headers.get("If-Match"))
    values = {k: getattr(event, k) for k in EventCreate.model_fields}
    values.update(body.model_dump(exclude_unset=True))
    if values["end_at"] <= values["start_at"]:
        raise Problem(422, "Giờ kết thúc phải sau giờ bắt đầu.")
    valid = EventCreate.model_validate(values)
    if valid.task_id:
        active_task(db, valid.task_id, user.id)
    before = snapshot(event)
    for key, value in valid.model_dump().items():
        setattr(event, key, value)
    touch(event)
    bump_context(context)
    record_change(db, user.id, "event", event, before, snapshot(event))
    db.flush()
    etag(response, event)
    return event


@router.delete(
    "/events/{id}",
    status_code=204,
    openapi_extra={
        "parameters": [
            {
                "name": "If-Match",
                "in": "header",
                "required": True,
                "schema": {"type": "string"},
            }
        ]
    },
)
def delete_event(id: UUID, request: Request, db: DB, user: Current):
    context = lock_context(db, user.id)
    event = active_event(db, id, user.id, True)
    check_version(event, request.headers.get("If-Match"))
    before = snapshot(event)
    event.deleted_at = now()
    touch(event)
    bump_context(context)
    record_change(db, user.id, "event", event, before, snapshot(event))
    return Response(status_code=204)


def unresolved_deadlines(db, user_id, start, end):
    from sqlalchemy import or_

    reserved_minutes = (
        select(
            func.coalesce(
                func.sum(func.extract("epoch", Event.end_at - Event.start_at) / 60), 0
            )
        )
        .where(
            Event.task_id == Task.id,
            Event.user_id == user_id,
            Event.deleted_at.is_(None),
            Event.start_at >= start,
            Event.end_at <= Task.due_at,
        )
        .correlate(Task)
        .scalar_subquery()
    )
    return (
        db.scalar(
            select(Task.id)
            .where(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.status != "done",
                Task.due_at.is_not(None),
                Task.due_at < end,
                or_(
                    Task.estimate_minutes.is_(None),
                    reserved_minutes < Task.estimate_minutes,
                ),
            )
            .limit(1)
        )
        is not None
    )
