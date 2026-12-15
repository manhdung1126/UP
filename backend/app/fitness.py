from copy import deepcopy
from datetime import datetime, time, timedelta
from decimal import Decimal
from itertools import groupby
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Path, Query, Request, Response
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import aliased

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
    page_slice,
    touch,
)
from .identity import Current
from .models import Exercise, ResourceChange, User, WorkoutSession, WorkoutSet, now
from .scheduling import ScheduleBlock

router = APIRouter(tags=["fitness"])
RUN_ID = UUID("87949f8f-2fdb-4f9e-85b7-2b919d3494a1")


def ongoing_boundary(db, user_id):
    """Project an open session through today without closing or recording it."""
    zone = ZoneInfo(db.get(User, user_id).timezone)
    tomorrow = now().astimezone(zone).date() + timedelta(days=1)
    return aware(datetime.combine(tomorrow, time.min, zone))


def schedule_blocks(db, user_id, start, end, limit):
    """Use the same open-session projection as weekly planning."""
    boundary = ongoing_boundary(db, user_id)
    sessions = db.execute(
        select(
            WorkoutSession.id,
            WorkoutSession.title,
            WorkoutSession.status,
            WorkoutSession.scheduled_at,
            WorkoutSession.started_at,
            WorkoutSession.estimated_duration_minutes,
        )
        .where(
            WorkoutSession.user_id == user_id,
            (
                (WorkoutSession.status == "planned")
                & (WorkoutSession.scheduled_at < end)
                & (
                    WorkoutSession.scheduled_at
                    + WorkoutSession.estimated_duration_minutes * timedelta(minutes=1)
                    > start
                )
            )
            | (
                (WorkoutSession.status == "in_progress")
                & (WorkoutSession.started_at < end)
                & (
                    (
                        WorkoutSession.started_at
                        + func.coalesce(WorkoutSession.estimated_duration_minutes, 60)
                        * timedelta(minutes=1)
                        > start
                    )
                    | (start < boundary)
                )
            ),
        )
        .order_by(WorkoutSession.id)
        .limit(limit)
    )
    blocks = []
    for session in sessions:
        ongoing = session.status == "in_progress"
        at = aware(session.started_at if ongoing else session.scheduled_at)
        until = (
            min(
                end,
                max(
                    boundary,
                    at + timedelta(minutes=session.estimated_duration_minutes or 60),
                ),
            )
            if ongoing
            else at + timedelta(minutes=session.estimated_duration_minutes)
        )
        blocks.append(
            ScheduleBlock(
                "workout",
                session.id,
                session.title,
                at,
                until,
                "fixed" if ongoing else "requires-confirmation",
                ongoing,
            )
        )
    return blocks


def exercise_catalog(db):
    return [
        {
            "exerciseId": str(e.id),
            "name": e.name,
            "equipment": e.equipment,
            "muscles": e.primary_muscles,
        }
        for e in db.scalars(select(Exercise).order_by(Exercise.id))
    ]


def validate_plan_workout(db, item):
    if len(item.title) > 120:
        raise Problem(422, "Tên buổi tập tối đa 120 ký tự.")
    if item.end_at - item.start_at != timedelta(
        minutes=item.payload.estimated_duration_minutes
    ):
        raise Problem(422, "Thời lượng buổi tập phải khớp startAt/endAt.")
    ids = {e.exercise_id for e in item.payload.exercises}
    found = set(db.scalars(select(Exercise.id).where(Exercise.id.in_(ids))))
    if ids != found:
        raise Problem(422, "exerciseId không tồn tại trong thư viện.")


def planning_windows(db, user_id, start, end):
    boundary = ongoing_boundary(db, user_id)
    sessions = db.scalars(
        select(WorkoutSession).where(
            WorkoutSession.user_id == user_id,
            WorkoutSession.status.in_(["planned", "in_progress"]),
            func.coalesce(WorkoutSession.started_at, WorkoutSession.scheduled_at) < end,
        )
    ).all()
    windows = []
    for session in sessions:
        at = (
            session.started_at
            if session.status == "in_progress"
            else session.scheduled_at
        )
        if session.status == "in_progress":
            until = min(
                end,
                max(
                    boundary,
                    aware(at)
                    + timedelta(minutes=session.estimated_duration_minutes or 60),
                ),
            )
        elif at and session.estimated_duration_minutes:
            until = at + timedelta(minutes=session.estimated_duration_minutes)
        else:
            continue
        if at and until > start:
            windows.append(
                {"startAt": aware(at).isoformat(), "endAt": aware(until).isoformat()}
            )
    return windows


class ExerciseOut(APIModel):
    id: UUID
    source_id: str
    name: str
    primary_muscles: list[str]
    equipment: str | None
    instructions: list[str]
    source: str


class ExerciseList(APIModel):
    items: list[ExerciseOut]
    page: int
    size: int
    total: int


class SetCreate(APIModel):
    exercise_id: UUID
    reps: int = Field(ge=1, strict=True)
    weight_kg: Decimal = Field(ge=0)
    rpe: Decimal | None = Field(default=None, ge=1, le=10)


class SetPatch(APIModel):
    exercise_id: UUID | None = None
    reps: int | None = Field(default=None, ge=1, strict=True)
    weight_kg: Decimal | None = Field(default=None, ge=0)
    rpe: Decimal | None = Field(default=None, ge=1, le=10)

    @model_validator(mode="after")
    def fields_valid(self):
        if not self.model_fields_set or any(
            getattr(self, f) is None
            for f in self.model_fields_set & {"exercise_id", "reps", "weight_kg"}
        ):
            raise ValueError("Cần trường cập nhật; chỉ rpe nhận null.")
        return self


class SetOut(APIModel):
    id: UUID
    session_id: UUID
    exercise_id: UUID
    set_number: int
    reps: int
    weight_kg: float
    rpe: float | None
    created_at: datetime


class SessionCreate(APIModel):
    title: str = Field(min_length=1, max_length=120)
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def time_range(self):
        if self.ended_at and self.ended_at < self.started_at:
            raise ValueError("endedAt phải sau hoặc bằng startedAt.")
        return self


class SessionPatch(APIModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    started_at: AwareDatetime | None = None
    ended_at: AwareDatetime | None = None
    note: str | None = Field(default=None, max_length=1000)
    status: Literal["in_progress", "completed", "skipped"] | None = None

    @model_validator(mode="after")
    def required_fields(self):
        if not self.model_fields_set:
            raise ValueError("Cần ít nhất một trường cập nhật.")
        if any(
            getattr(self, f) is None
            for f in self.model_fields_set & {"title", "started_at", "status"}
        ):
            raise ValueError("Trường này không nhận null.")
        return self


class PlannedWorkoutExercise(APIModel):
    exercise_id: UUID
    sets: int = Field(ge=1, strict=True)
    reps: int = Field(ge=1, strict=True)
    weight_kg: float | None = Field(default=None, ge=0)


class PlannedWorkoutContent(APIModel):
    exercises: list[PlannedWorkoutExercise] = Field(min_length=1)


class SessionOut(APIModel):
    id: UUID
    title: str
    status: Literal["planned", "in_progress", "completed", "skipped"]
    started_at: datetime | None
    scheduled_at: datetime | None
    estimated_duration_minutes: int | None
    planned_content: PlannedWorkoutContent | None
    ended_at: datetime | None
    note: str | None
    source: Literal["manual", "week-plan"]
    sets: list[SetOut]
    total_volume_kg: float
    version: int
    created_at: datetime
    updated_at: datetime


class SessionList(APIModel):
    items: list[SessionOut]
    page: int
    size: int
    total: int


def session_sets(db, session_id):
    return db.scalars(
        select(WorkoutSet)
        .where(WorkoutSet.session_id == session_id, WorkoutSet.deleted_at.is_(None))
        .order_by(WorkoutSet.set_number)
    ).all()


def session_result(session, sets):
    result = {
        key: getattr(session, key)
        for key in SessionOut.model_fields
        if key not in {"sets", "total_volume_kg"}
    }
    result["sets"] = sets
    result["total_volume_kg"] = sum(
        (item.reps * item.weight_kg for item in sets), Decimal(0)
    )
    return result


def session_order(session, sort):
    created_at = session.created_at
    return (created_at.desc() if sort == "-createdAt" else created_at, session.id)


def read_sessions(db, parents, sort):
    # Limit the parent rows first, then load their sets in the same snapshot.
    session = aliased(WorkoutSession, parents.subquery())
    rows = db.execute(
        select(session, WorkoutSet)
        .outerjoin(
            WorkoutSet,
            (WorkoutSet.session_id == session.id) & WorkoutSet.deleted_at.is_(None),
        )
        .order_by(*session_order(session, sort), WorkoutSet.set_number)
    )
    return [
        (parent, [item for _, item in group if item is not None])
        for parent, group in groupby(rows, key=lambda row: row[0])
    ]


def create_planned_session(db, user_id, title, scheduled_at, duration, content):
    """Caller holds the user's context lock and owns the surrounding transaction."""
    if duration <= 0 or not content.get("exercises"):
        raise Problem(422, "Buổi dự kiến cần thời lượng và ít nhất một bài tập.")
    for item in content["exercises"]:
        if db.get(Exercise, UUID(str(item["exerciseId"]))) is None:
            raise Problem(422, "Bài tập dự kiến không tồn tại.")
        if item.get("sets", 0) < 1 or item.get("reps", 0) < 1:
            raise Problem(422, "Số hiệp và reps dự kiến phải dương.")
    session = WorkoutSession(
        user_id=user_id,
        title=title,
        status="planned",
        source="week-plan",
        scheduled_at=scheduled_at,
        estimated_duration_minutes=duration,
        planned_content=deepcopy(content),
        started_at=None,
        ended_at=None,
    )
    db.add(session)
    db.flush()
    return session


@router.get("/exercises", response_model=ExerciseList)
def list_exercises(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    sort: Literal["name", "-name"] = "name",
    q: str | None = Query(None, min_length=1, max_length=120),
    muscle: str | None = Query(None, min_length=1),
    equipment: str | None = Query(None, min_length=1),
):
    page, size = page_query(page, size)
    query = select(Exercise)
    if q:
        query = query.where(Exercise.name.icontains(q, autoescape=True))
    if equipment:
        query = query.where(Exercise.equipment == equipment)
    # The small read-only seed catalogue is filtered by its JSON list before pagination.
    items = db.scalars(
        query.order_by(
            Exercise.name.desc() if sort == "-name" else Exercise.name, Exercise.id
        )
    ).all()
    if muscle:
        items = [item for item in items if muscle in item.primary_muscles]
    return {
        "items": items[(page - 1) * size : page * size],
        "page": page,
        "size": size,
        "total": len(items),
    }


@router.get("/exercises/{id}", response_model=ExerciseOut)
def get_exercise(id: UUID, db: DB, user: Current):
    exercise = db.get(Exercise, id)
    if exercise is None:
        raise Problem(404, "Không tìm thấy bài tập.")
    return exercise


@router.get("/workout-sessions", response_model=SessionList)
def list_sessions(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    sort: Literal["createdAt", "-createdAt"] = "-createdAt",
    from_: AwareDatetime | None = Query(None, alias="from"),
    to: AwareDatetime | None = None,
):
    if from_ and to and from_ >= to:
        raise Problem(422, "from phải trước to.")
    query = select(WorkoutSession).where(WorkoutSession.user_id == user.id)
    timestamp = func.coalesce(WorkoutSession.started_at, WorkoutSession.scheduled_at)
    if from_:
        query = query.where(timestamp >= from_)
    if to:
        query = query.where(timestamp < to)
    parents, page, size, total = page_slice(
        db, query, page, size, session_order(WorkoutSession, sort)
    )
    return {
        "items": [
            session_result(session, sets)
            for session, sets in read_sessions(db, parents, sort)
        ],
        "page": page,
        "size": size,
        "total": total,
    }


@router.post("/workout-sessions", response_model=SessionOut, status_code=201)
def create_session(body: SessionCreate, response: Response, db: DB, user: Current):
    context = lock_context(db, user.id)
    session = WorkoutSession(
        user_id=user.id,
        status="completed" if body.ended_at else "in_progress",
        source="manual",
        **body.model_dump(),
    )
    db.add(session)
    bump_context(context)
    db.flush()
    response.headers["Location"] = f"/api/v1/workout-sessions/{session.id}"
    etag(response, session)
    return session_result(session, session_sets(db, session.id))


@router.get("/workout-sessions/{id}", response_model=SessionOut)
def get_session(id: UUID, response: Response, db: DB, user: Current):
    parents = select(WorkoutSession).where(
        WorkoutSession.id == id, WorkoutSession.user_id == user.id
    )
    sessions = read_sessions(db, parents, "createdAt")
    if not sessions:
        raise Problem(404, "Không có tài nguyên với id này.")
    session, sets = sessions[0]
    etag(response, session)
    return session_result(session, sets)


@router.patch(
    "/workout-sessions/{id}",
    response_model=SessionOut,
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
def patch_session(
    id: UUID,
    body: SessionPatch,
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context = lock_context(db, user.id)
    session = owned(db, WorkoutSession, id, user.id, True)
    check_version(session, request.headers.get("If-Match"))
    values = body.model_dump(exclude_unset=True)
    requested = values.get("status", session.status)
    if session.status in {"completed", "skipped"} and requested != session.status:
        raise Problem(409, "Buổi tập đã kết thúc hoặc bỏ qua.")
    started = values.get("started_at", session.started_at)
    ended = values.get("ended_at", session.ended_at)
    if session.status == "planned" and (ended is not None or requested == "completed"):
        raise Problem(409, "Cần bắt đầu buổi dự kiến trước khi hoàn thành.")
    if requested == "skipped":
        if session.status != "planned":
            raise Problem(409, "Chỉ được bỏ qua buổi chưa bắt đầu.")
        if started or ended:
            raise Problem(422, "Buổi bỏ qua không chứa thời gian thực tế.")
    else:
        if session.status == "skipped" and (started or ended):
            raise Problem(409, "Buổi tập đã bỏ qua.")
        if session.status == "completed" and ended is None:
            raise Problem(409, "Buổi tập đã hoàn thành.")
        if started is None:
            if ended or requested in {"in_progress", "completed"}:
                raise Problem(422, "Cần startedAt trước khi tập.")
            requested = "planned"
        elif ended is not None:
            if ended < started:
                raise Problem(422, "endedAt phải sau hoặc bằng startedAt.")
            requested = "completed"
        else:
            if values.get("status") == "completed":
                raise Problem(422, "Cần endedAt để hoàn thành buổi tập.")
            requested = "in_progress"
        if "status" in values and values["status"] != requested:
            raise Problem(422, "Trạng thái và thời gian không nhất quán.")
    for key, value in values.items():
        setattr(session, key, value)
    session.status = requested
    touch(session)
    bump_context(context)
    db.flush()
    etag(response, session)
    return session_result(session, session_sets(db, session.id))


@router.delete(
    "/workout-sessions/{id}",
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
def delete_session(
    id: UUID,
    request: Request,
    db: DB,
    user: Current,
):
    context = lock_context(db, user.id)
    session = owned(db, WorkoutSession, id, user.id, True)
    check_version(session, request.headers.get("If-Match"))
    before = snapshot(session)
    db.execute(delete(WorkoutSet).where(WorkoutSet.session_id == session.id))
    db.delete(session)
    bump_context(context)
    db.add(
        ResourceChange(
            user_id=user.id,
            resource_type="workout-session",
            resource_id=session.id,
            operation="delete",
            before=before,
            after={"deleted": True},
        )
    )
    db.flush()
    return Response(status_code=204)


@router.post(
    "/workout-sessions/{id}/sets",
    response_model=SetOut,
    status_code=201,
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
def add_set(
    id: UUID,
    body: SetCreate,
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context = lock_context(db, user.id)
    session = owned(db, WorkoutSession, id, user.id, True)
    check_version(session, request.headers.get("If-Match"))
    if session.status != "in_progress":
        raise Problem(409, "Chỉ được ghi hiệp khi buổi tập đang diễn ra.")
    if db.get(Exercise, body.exercise_id) is None:
        raise Problem(422, "Bài tập không tồn tại.")
    last = (
        db.scalar(
            select(func.max(WorkoutSet.set_number)).where(WorkoutSet.session_id == id)
        )
        or 0
    )
    workout_set = WorkoutSet(session_id=id, set_number=last + 1, **body.model_dump())
    db.add(workout_set)
    touch(session)
    bump_context(context)
    db.flush()
    etag(response, session)
    return workout_set


def correction_set(db, user, session_id, set_id, header):
    context = lock_context(db, user.id)
    session = owned(db, WorkoutSession, session_id, user.id, True)
    check_version(session, header)
    if session.status not in {"in_progress", "completed"}:
        raise Problem(409, "Chỉ sửa kết quả của buổi đã bắt đầu.")
    item = db.scalar(
        select(WorkoutSet)
        .where(
            WorkoutSet.id == set_id,
            WorkoutSet.session_id == session_id,
            WorkoutSet.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if item is None:
        raise Problem(404, "Không tìm thấy hiệp tập trong buổi này.")
    return context, session, item


@router.patch(
    "/workout-sessions/{id}/sets/{setId}",
    response_model=SetOut,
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
def patch_set(
    id: UUID,
    set_id: Annotated[UUID, Path(alias="setId")],
    body: SetPatch,
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context, session, item = correction_set(
        db, user, id, set_id, request.headers.get("If-Match")
    )
    if body.exercise_id and db.get(Exercise, body.exercise_id) is None:
        raise Problem(422, "Bài tập không tồn tại.")
    before = {"set": snapshot(item), "sessionVersion": session.version}
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    touch(session)
    bump_context(context)
    db.flush()
    record_change(
        db,
        user.id,
        "workout-set",
        item,
        before,
        {"set": snapshot(item), "sessionVersion": session.version},
    )
    db.flush()
    etag(response, session)
    return item


@router.delete(
    "/workout-sessions/{id}/sets/{setId}",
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
def delete_set(
    id: UUID,
    set_id: Annotated[UUID, Path(alias="setId")],
    request: Request,
    response: Response,
    db: DB,
    user: Current,
):
    context, session, item = correction_set(
        db, user, id, set_id, request.headers.get("If-Match")
    )
    before = {"set": snapshot(item), "sessionVersion": session.version}
    item.deleted_at = now()
    touch(session)
    bump_context(context)
    db.flush()
    record_change(
        db,
        user.id,
        "workout-set",
        item,
        before,
        {"set": snapshot(item), "sessionVersion": session.version},
    )
    etag(response, session)
    response.status_code = 204
    return response


def rescue_snapshot(db, user_id, resource_id):
    session = owned(db, WorkoutSession, resource_id, user_id)
    return {
        "id": str(session.id),
        "kind": "workout",
        "version": session.version,
        "title": session.title,
        "status": session.status,
        "startAt": aware(session.scheduled_at).isoformat()
        if session.scheduled_at
        else None,
        "estimatedDurationMinutes": session.estimated_duration_minutes,
        "content": deepcopy(session.planned_content),
        "policy": deepcopy(session.routine_snapshot),
    }


def rescue_variants(snapshot, allow_short, allow_skip):
    from .repair import Variant

    result = [
        Variant(
            "keep",
            snapshot["estimatedDurationMinutes"],
            0,
            {"content": deepcopy(snapshot["content"])},
        )
    ]
    policy = snapshot["policy"]
    if (
        allow_short
        and policy
        and policy.get("shortDurationMinutes")
        and policy["shortDurationMinutes"] < snapshot["estimatedDurationMinutes"]
    ):
        exercises = [
            {k: v for k, v in e.items() if k not in {"essential", "minimumSets"}}
            | {"sets": e["minimumSets"]}
            for e in policy["exercises"]
            if e["essential"]
        ]
        if exercises:
            result.append(
                Variant(
                    "short",
                    policy["shortDurationMinutes"],
                    1,
                    {"content": {"exercises": exercises}},
                )
            )
    if allow_skip:
        result.append(Variant("skip", 0, 3, {"content": deepcopy(snapshot["content"])}))
    return tuple(result)


def apply_rescue(db, user_id, resource_id, version, after):
    session = owned(db, WorkoutSession, resource_id, user_id, True)
    if session.version != version or session.status != "planned":
        raise Problem(409, "Buổi tập không còn ở phiên bản dự kiến.")
    before = snapshot(session)
    session.scheduled_at = after.start_at
    session.estimated_duration_minutes = after.estimated_duration_minutes
    session.planned_content = after.workout_content.model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    session.title = after.title
    session.status = after.status
    touch(session)
    db.flush()
    record_change(db, user_id, "workout-session", session, before, snapshot(session))
    return session
