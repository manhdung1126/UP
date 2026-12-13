import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, Response
from pydantic import AwareDatetime, Field, field_validator, model_validator
from sqlalchemy import func, select

from . import fitness, nutrition, planner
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
from .models import IdempotencyRecord, WeekPlan, WeekPlanItem, now
from .nutrition import FoodPortionOut, MealType

router = APIRouter(tags=["week-plans"])
CHICKEN = UUID("1a2b3c4d-1111-4a2b-8c3d-000000000101")
RICE = UUID("1a2b3c4d-1111-4a2b-8c3d-000000000102")
EXERCISE = UUID("5af44b30-3f2e-4c55-86d1-64df1c89bc01")


class PlanGoals(APIModel):
    focus: str = Field(min_length=1, max_length=300)
    workout_days_per_week: int = Field(ge=0, le=7, strict=True)
    daily_calorie_target_kcal: int | None = Field(
        default=None, ge=1200, le=6000, strict=True
    )
    max_study_hours_per_day: float = Field(default=4, ge=0, le=14)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("focus")
    @classmethod
    def nonblank_focus(cls, value):
        if not value.strip():
            raise ValueError("Mục tiêu không được chỉ chứa khoảng trắng.")
        return value.strip()


class PlanCreate(APIModel):
    week_start: date
    mode: Literal["mock", "byoai-export"] = "mock"
    goals: PlanGoals

    @field_validator("week_start")
    @classmethod
    def monday(cls, value):
        if value.weekday() != 0:
            raise ValueError("weekStart phải là thứ Hai.")
        return value


class TaskPayload(APIModel):
    priority: Literal["low", "medium", "high"]
    estimate_minutes: int = Field(ge=1, strict=True)
    task_id: UUID | None = None


class WorkoutPayload(APIModel):
    estimated_duration_minutes: int = Field(ge=1, strict=True)
    exercises: list[fitness.PlannedWorkoutExercise] = Field(min_length=1, max_length=50)


class MealPayload(APIModel):
    meal_type: MealType
    items: list[FoodPortionOut] = Field(min_length=1, max_length=30)


class CreatedResourceRef(APIModel):
    item_id: UUID
    kind: Literal["task", "workout", "meal"]
    resource_id: UUID
    resource_uri: str


class ProposalBase(APIModel):
    day_date: date
    start_at: AwareDatetime
    end_at: AwareDatetime
    title: str = Field(min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=1000)

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value):
        if not value.strip():
            raise ValueError("Tên không được chỉ chứa khoảng trắng.")
        return value.strip()

    @model_validator(mode="after")
    def interval(self):
        if self.end_at <= self.start_at:
            raise ValueError("endAt phải sau startAt.")
        return self


class TaskProposal(ProposalBase):
    kind: Literal["task"]
    payload: TaskPayload


class WorkoutProposal(ProposalBase):
    kind: Literal["workout"]
    payload: WorkoutPayload


class MealProposal(ProposalBase):
    kind: Literal["meal"]
    payload: MealPayload


Proposal = Annotated[
    TaskProposal | WorkoutProposal | MealProposal, Field(discriminator="kind")
]


class ImportRequest(APIModel):
    rationale: str | None = Field(default=None, max_length=2000)
    items: list[Proposal] = Field(min_length=1, max_length=200)


class AcceptBase(APIModel):
    @field_validator("accept_all", mode="before", check_fields=False)
    @classmethod
    def boolean_only(cls, value):
        if type(value) is not bool:
            raise ValueError("acceptAll phải là boolean.")
        return value


class AcceptAll(AcceptBase):
    accept_all: Literal[True]


class AcceptSelected(AcceptBase):
    accept_all: Literal[False]
    item_ids: list[UUID] = Field(min_length=1, max_length=200)

    @field_validator("item_ids")
    @classmethod
    def unique_ids(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("itemIds không được trùng.")
        return value


AcceptRequest = AcceptAll | AcceptSelected


class AcceptOut(APIModel):
    plan_id: UUID
    status: Literal["accepted", "partially_accepted"]
    accepted_count: int = Field(ge=1)
    created_resources: list[CreatedResourceRef]
    updated_at: datetime


class PlanItemBase(ProposalBase):
    id: UUID
    accepted: bool = False
    created_resources: list[CreatedResourceRef] = Field(default_factory=list)


class TaskItem(PlanItemBase):
    kind: Literal["task"]
    payload: TaskPayload


class WorkoutItem(PlanItemBase):
    kind: Literal["workout"]
    payload: WorkoutPayload


class MealItem(PlanItemBase):
    kind: Literal["meal"]
    payload: MealPayload


TypedItem = Annotated[TaskItem | WorkoutItem | MealItem, Field(discriminator="kind")]


class PlanOut(APIModel):
    id: UUID
    week_start: date
    status: Literal[
        "draft", "awaiting-input", "accepted", "partially_accepted", "rejected"
    ]
    source: Literal["mock", "byoai-import", "official-connector", "local-llm"]
    goals: PlanGoals
    export_prompt: str | None
    rationale: str | None
    failure_reason: str | None
    items: list[TypedItem]
    context_revision: int
    version: int
    created_at: datetime
    updated_at: datetime


class PlanSummary(APIModel):
    id: UUID
    week_start: date
    status: Literal[
        "draft", "awaiting-input", "accepted", "partially_accepted", "rejected"
    ]
    source: Literal["mock", "byoai-import", "official-connector", "local-llm"]
    focus: str
    version: int
    created_at: datetime
    updated_at: datetime


class PlanList(APIModel):
    items: list[PlanSummary]
    page: int
    size: int
    total: int


def plan_items(db, plan_id):
    return db.scalars(
        select(WeekPlanItem)
        .where(WeekPlanItem.week_plan_id == plan_id)
        .order_by(WeekPlanItem.start_at, WeekPlanItem.id)
    ).all()


def plan_output(plan, items):
    return PlanOut(
        id=plan.id,
        week_start=plan.week_start,
        status=plan.status,
        source=plan.source,
        goals=plan.goals,
        export_prompt=plan.export_prompt,
        rationale=plan.rationale,
        failure_reason=plan.failure_reason,
        context_revision=plan.context_revision,
        version=plan.version,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        items=[
            {
                "id": i.id,
                "dayDate": i.day_date,
                "startAt": i.start_at,
                "endAt": i.end_at,
                "kind": i.kind,
                "title": i.title,
                "summary": i.summary,
                "accepted": i.accepted,
                "payload": i.payload,
                "createdResources": i.created_resources,
            }
            for i in items
        ],
    )


def mock_items(db, user, body):
    zone = ZoneInfo(user.timezone)

    def clock(hour):
        return aware(datetime.combine(body.week_start, time(hour), zone))

    def item(kind, title, hour, minutes, payload):
        return {
            "id": uuid4(),
            "kind": kind,
            "title": title,
            "day_date": body.week_start,
            "start_at": clock(hour),
            "end_at": clock(hour) + timedelta(minutes=minutes),
            "summary": "Kiểm tra thời gian và nội dung trước khi thêm mục này vào lịch.",
            "accepted": False,
            "payload": payload,
        }

    items = []
    study_minutes = min(90, int(body.goals.max_study_hours_per_day * 60))
    if study_minutes > 0:
        items.append(
            TaskItem(
                **item(
                    "task",
                    "Khối học tập",
                    9,
                    study_minutes,
                    TaskPayload(priority="high", estimate_minutes=study_minutes),
                )
            )
        )
    if body.goals.workout_days_per_week > 0:
        if str(EXERCISE) not in {e["exerciseId"] for e in fitness.exercise_catalog(db)}:
            raise Problem(409, "Bài tập cần cho kế hoạch hiện không có trong thư viện.")
        items.append(
            WorkoutItem(
                **item(
                    "workout",
                    "Buổi tập",
                    18,
                    60,
                    WorkoutPayload(
                        estimated_duration_minutes=60,
                        exercises=[
                            fitness.PlannedWorkoutExercise(
                                exercise_id=EXERCISE, sets=3, reps=10
                            )
                        ],
                    ),
                )
            )
        )
    food_ids = {f["foodId"] for f in nutrition.food_catalog(db)}
    if any(str(f) not in food_ids for f in [CHICKEN, RICE]):
        raise Problem(409, "Thực phẩm cần cho kế hoạch hiện không có trong thư viện.")
    nutrition.validate_plan_meal(
        db, user.id, [FoodPortionOut(food_id=f, servings=1) for f in [CHICKEN, RICE]]
    )
    items.append(
        MealItem(
            **item(
                "meal",
                "Bữa trưa",
                12,
                30,
                MealPayload(
                    meal_type="lunch",
                    items=[
                        FoodPortionOut(food_id=CHICKEN, servings=1.5),
                        FoodPortionOut(food_id=RICE, servings=2),
                    ],
                ),
            )
        )
    )
    for i in items:
        local_day = i.start_at.astimezone(zone).date()
        if (
            local_day != i.day_date
            or not body.week_start <= local_day < body.week_start + timedelta(days=7)
        ):
            raise Problem(422, "Mục đề xuất nằm ngoài tuần/ngày địa phương yêu cầu.")
    return items


def export_context(db, user, body, revision, profile, resolved_goals):
    """Export only allowlisted numeric/time context; private free text stays in UP."""
    zone = ZoneInfo(user.timezone)
    start = aware(datetime.combine(body.week_start, time.min, zone))
    end = aware(datetime.combine(body.week_start + timedelta(days=7), time.min, zone))
    planner_context = planner.planning_context(db, user.id, start, end)
    busy = (
        planner_context["busyWindows"]
        + fitness.planning_windows(db, user.id, start, end)
        + nutrition.planning_windows(db, user.id, start, end)
    )
    context = {
        "weekStart": body.week_start.isoformat(),
        "timezone": user.timezone,
        "contextRevision": revision,
        "goals": {
            key: value
            for key, value in resolved_goals.items()
            if key not in {"focus", "notes"}
        },
        "busyWindows": busy,
        "openTaskConstraints": planner_context["openTaskConstraints"],
        "nutrition": {
            "allergyConstraintsPresent": bool(profile and profile["allergies"]),
            "dietaryConstraintsPresent": bool(
                profile and profile["dietaryRestrictions"]
            ),
            "allergenUnknownMustNotBeSelected": True,
        },
        "exerciseCatalog": fitness.exercise_catalog(db),
        "foodCatalog": nutrition.food_catalog(db),
        "outputSchema": {
            "items": [
                {
                    "kind": "task",
                    "dayDate": "YYYY-MM-DD",
                    "startAt": "ISO8601 UTC",
                    "endAt": "ISO8601 UTC",
                    "title": "...",
                    "payload": {"priority": "high", "estimateMinutes": 60},
                },
                {
                    "kind": "workout",
                    "dayDate": "YYYY-MM-DD",
                    "startAt": "ISO8601 UTC",
                    "endAt": "ISO8601 UTC",
                    "title": "...",
                    "payload": {
                        "estimatedDurationMinutes": 60,
                        "exercises": [
                            {"exerciseId": "catalog UUID", "sets": 3, "reps": 10}
                        ],
                    },
                },
                {
                    "kind": "meal",
                    "dayDate": "YYYY-MM-DD",
                    "startAt": "ISO8601 UTC",
                    "endAt": "ISO8601 UTC",
                    "title": "...",
                    "payload": {
                        "mealType": "lunch",
                        "items": [{"foodId": "catalog UUID", "servings": 1}],
                    },
                },
            ]
        },
    }
    return (
        "[BYOAI] Đề xuất JSON theo outputSchema, dùng đúng UUID catalog và múi giờ. "
        "Chỉ trả object gồm items và rationale tùy chọn. Không thêm id/accepted/createdResources. Không tự tạo actuals. Nhập JSON để xem trước rồi xác nhận trong UP. "
        "Focus, notes và nội dung riêng tư không được xuất; hãy bổ sung thủ công nếu muốn. "
        "Nếu có allergy/dietary constraints, cần người dùng cung cấp thêm trước khi chọn món.\n"
        + json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    )


@router.post("/week-plans", response_model=PlanOut, status_code=201)
def create_plan(body: PlanCreate, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    profile = nutrition.planning_profile(db, user.id)
    goals = body.goals.model_dump(mode="json", by_alias=True)
    if goals["dailyCalorieTargetKcal"] is None and profile:
        target = profile["targetCaloriesKcal"]
        if target > 6000:
            raise Problem(
                422,
                "Mục tiêu tính từ profile vượt 6000 kcal của WeekPlan. Hãy xem lại profile hoặc chỉ định mục tiêu trong khoảng hợp lệ.",
            )
        goals["dailyCalorieTargetKcal"] = target
    if body.mode == "mock":
        items = mock_items(db, user, body)
        export_prompt = None
        rationale = (
            "Kế hoạch có sẵn gồm các mục cho thứ Hai, chưa tối ưu cho cả tuần. "
            "Các mục được thêm vào lịch dự kiến sau khi bạn xác nhận. "
            "Chi phí và dữ liệu dị ứng có thể chưa rõ."
        )
    else:
        items = []
        export_prompt = export_context(db, user, body, context.revision, profile, goals)
        rationale = "Dán JSON từ trợ lý AI để xem trước và chọn các mục phù hợp."
    plan = WeekPlan(
        user_id=user.id,
        week_start=body.week_start,
        status="draft" if body.mode == "mock" else "awaiting-input",
        source="mock" if body.mode == "mock" else "byoai-import",
        goals=goals,
        context_revision=context.revision,
        export_prompt=export_prompt,
        rationale=rationale,
    )
    db.add(plan)
    db.flush()
    for item in items:
        db.add(
            WeekPlanItem(
                id=item.id,
                week_plan_id=plan.id,
                day_date=item.day_date,
                start_at=item.start_at,
                end_at=item.end_at,
                kind=item.kind,
                title=item.title,
                summary=item.summary,
                accepted=False,
                payload=item.payload.model_dump(
                    mode="json", by_alias=True, exclude_none=True
                ),
            )
        )
    db.flush()
    response.headers["Location"] = f"/api/v1/week-plans/{plan.id}"
    etag(response, plan)
    return plan_output(plan, plan_items(db, plan.id))


@router.get("/week-plans", response_model=PlanList)
def list_plans(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    status: Literal[
        "draft", "awaiting-input", "accepted", "partially_accepted", "rejected"
    ]
    | None = None,
):
    page, size = page_query(page, size)
    query = select(WeekPlan).where(WeekPlan.user_id == user.id)
    if status:
        query = query.where(WeekPlan.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(WeekPlan.updated_at.desc(), WeekPlan.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return {
        "items": [
            {
                "id": p.id,
                "weekStart": p.week_start,
                "status": p.status,
                "source": p.source,
                "focus": p.goals["focus"],
                "version": p.version,
                "createdAt": p.created_at,
                "updatedAt": p.updated_at,
            }
            for p in rows
        ],
        "page": page,
        "size": size,
        "total": total,
    }


@router.get("/week-plans/{id}", response_model=PlanOut)
def get_plan(id: UUID, db: DB, user: Current, response: Response):
    rows = db.execute(
        select(WeekPlan, WeekPlanItem)
        .outerjoin(WeekPlanItem, WeekPlanItem.week_plan_id == WeekPlan.id)
        .where(WeekPlan.id == id, WeekPlan.user_id == user.id)
        .order_by(WeekPlanItem.start_at, WeekPlanItem.id)
    ).all()
    if not rows:
        raise Problem(404, "Không có tài nguyên với id này.")
    plan = rows[0][0]
    etag(response, plan)
    return plan_output(plan, [item for _, item in rows if item is not None])


def validate_study_limit(items, zone, max_hours):
    limit = timedelta(hours=max_hours)
    daily = defaultdict(timedelta)
    for item in items:
        if item.kind != "task":
            continue
        cursor, end = aware(item.start_at), aware(item.end_at)
        day = cursor.astimezone(zone).date()
        while cursor < end:
            next_day = day + timedelta(days=1)
            # Split at local midnight, but subtract UTC instants for elapsed time.
            boundary = aware(datetime.combine(next_day, time.min, zone))
            stop = min(end, boundary)
            if stop > cursor:
                daily[day] += stop - cursor
                if daily[day] > limit:
                    raise Problem(422, "Tổng thời gian công việc vượt giới hạn ngày.")
                cursor = stop
            day = next_day


def validate_items(db, user, plan, items, *, accepted=()):
    """Validate a whole selection before any domain write, under context lock."""
    zone = ZoneInfo(user.timezone)
    start = aware(datetime.combine(plan.week_start, time.min, zone))
    end = aware(datetime.combine(plan.week_start + timedelta(days=7), time.min, zone))
    windows = planner.planning_context(db, user.id, start, end)["busyWindows"]
    windows += fitness.planning_windows(db, user.id, start, end)
    windows += nutrition.planning_windows(db, user.id, start, end)
    intervals = [
        (datetime.fromisoformat(w["startAt"]), datetime.fromisoformat(w["endAt"]))
        for w in windows
    ]
    for item in sorted(items, key=lambda i: (i.start_at, i.end_at)):
        if (
            not (start <= item.start_at < item.end_at <= end)
            or item.start_at.astimezone(zone).date() != item.day_date
        ):
            raise Problem(
                422, "Mục đề xuất phải nằm trong tuần và đúng dayDate địa phương."
            )
        if any(item.start_at < stop and item.end_at > at for at, stop in intervals):
            raise Problem(
                422, "Khung giờ đề xuất trùng lịch hoặc trùng mục khác được chọn."
            )
        intervals.append((item.start_at, item.end_at))
        if item.kind == "task":
            planner.validate_plan_task(db, user.id, item)
        elif item.kind == "workout":
            fitness.validate_plan_workout(db, item)
        else:
            seconds = (item.end_at - item.start_at).total_seconds()
            if seconds < 60 or seconds % 60:
                raise Problem(
                    422, "Thời lượng bữa dự kiến phải là số phút nguyên dương."
                )
            nutrition.validate_plan_meal(db, user.id, item.payload.items)
    validate_study_limit(
        (*accepted, *items), zone, plan.goals.get("maxStudyHoursPerDay", 4)
    )


def check_context(plan, context):
    if plan.context_revision != context.revision:
        raise Problem(
            409, "Ngữ cảnh đã thay đổi. Hãy tạo bản nháp mới từ lịch hiện tại."
        )


@router.post("/week-plans/{id}:import", response_model=PlanOut)
def import_plan(
    id: UUID,
    body: ImportRequest,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    plan = owned(db, WeekPlan, id, user.id, lock=True)
    check_version(plan, if_match)
    if plan.status != "awaiting-input":
        raise Problem(409, "Chỉ nhập JSON vào kế hoạch đang chờ nhập.")
    check_context(plan, context)
    validate_items(db, user, plan, body.items)
    for item in body.items:
        db.add(
            WeekPlanItem(
                week_plan_id=plan.id,
                day_date=item.day_date,
                start_at=aware(item.start_at),
                end_at=aware(item.end_at),
                kind=item.kind,
                title=item.title,
                summary=item.summary,
                accepted=False,
                payload=item.payload.model_dump(
                    mode="json", by_alias=True, exclude_none=True
                ),
            )
        )
    plan.status = "draft"
    plan.rationale = body.rationale
    touch(plan)
    db.flush()
    etag(response, plan)
    return plan_output(plan, plan_items(db, plan.id))


@router.post("/week-plans/{id}:accept", response_model=AcceptOut)
def accept_plan(
    id: UUID,
    body: AcceptRequest,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
):
    if (
        not idempotency_key
        or len(idempotency_key) > 128
        or any(ord(c) < 33 or ord(c) > 126 for c in idempotency_key)
    ):
        raise Problem(
            400, "Cần Idempotency-Key dài 1–128 ký tự ASCII không có khoảng trắng."
        )
    if if_match is None:
        raise Problem(428, "Cần gửi header If-Match.")
    scope = f"POST /api/v1/week-plans/{id}:accept"
    fingerprint = hashlib.sha256(
        json.dumps(
            {"body": body.model_dump(mode="json", by_alias=True), "ifMatch": if_match},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    context = lock_context(db, user.id)
    replay = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user.id,
            IdempotencyRecord.scope == scope,
            IdempotencyRecord.key == idempotency_key,
        )
    )
    plan = owned(db, WeekPlan, id, user.id, lock=True)
    if replay:
        if replay.fingerprint != fingerprint:
            raise Problem(422, "Idempotency-Key đã dùng với body hoặc If-Match khác.")
        response.headers["ETag"] = replay.response_etag
        return AcceptOut.model_validate(replay.response_body)
    check_version(plan, if_match)
    if plan.status not in {"draft", "partially_accepted"}:
        raise Problem(409, "Kế hoạch không còn ở trạng thái có thể nhận.")
    check_context(plan, context)
    output = plan_output(plan, plan_items(db, plan.id))
    if body.accept_all:
        selected = [i for i in output.items if not i.accepted]
    else:
        ids = set(body.item_ids)
        selected = [i for i in output.items if i.id in ids and not i.accepted]
        if len(selected) != len(ids):
            raise Problem(422, "itemIds phải thuộc kế hoạch này và chưa được nhận.")
    if not selected:
        raise Problem(409, "Không còn mục chưa nhận.")
    accepted = [i for i in output.items if i.accepted]
    validate_items(db, user, plan, selected, accepted=accepted)
    selected_ids = {i.id for i in selected}
    workout_days = {i.day_date for i in (*accepted, *selected) if i.kind == "workout"}
    if len(workout_days) > plan.goals["workoutDaysPerWeek"]:
        raise Problem(422, "Số ngày tập được chọn vượt mục tiêu tuần.")
    resources = []
    for item in selected:
        if item.kind == "task":
            created = planner.create_plan_task_event(db, user.id, item)
        elif item.kind == "workout":
            session = fitness.create_planned_session(
                db,
                user.id,
                item.title,
                aware(item.start_at),
                item.payload.estimated_duration_minutes,
                {
                    "exercises": [
                        e.model_dump(mode="json", by_alias=True, exclude_none=True)
                        for e in item.payload.exercises
                    ]
                },
            )
            created = [(session.id, f"/api/v1/workout-sessions/{session.id}")]
        else:
            meal = nutrition.create_planned_meal(
                db,
                user.id,
                item.title,
                aware(item.start_at),
                int((item.end_at - item.start_at).total_seconds() / 60),
                item.payload.model_dump(mode="json", by_alias=True),
            )
            created = [(meal.id, f"/api/v1/planned-meals/{meal.id}")]
        refs = [
            CreatedResourceRef(
                item_id=item.id, kind=item.kind, resource_id=rid, resource_uri=uri
            )
            for rid, uri in created
        ]
        record = db.get(WeekPlanItem, item.id)
        record.accepted = True
        record.created_resources = [
            r.model_dump(mode="json", by_alias=True) for r in refs
        ]
        resources.extend(refs)
    plan.status = (
        "accepted"
        if all(i.accepted or i.id in selected_ids for i in output.items)
        else "partially_accepted"
    )
    bump_context(context)
    plan.context_revision = context.revision
    touch(plan)
    db.flush()
    result = AcceptOut(
        plan_id=plan.id,
        status=plan.status,
        accepted_count=len(selected),
        created_resources=resources,
        updated_at=plan.updated_at,
    )
    tag = f'"{plan.version}"'
    db.add(
        IdempotencyRecord(
            user_id=user.id,
            scope=scope,
            key=idempotency_key,
            fingerprint=fingerprint,
            response_body=result.model_dump(mode="json", by_alias=True),
            response_etag=tag,
            expires_at=now() + timedelta(hours=24),
        )
    )
    db.flush()
    response.headers["ETag"] = tag
    return result


@router.post("/week-plans/{id}:reject", response_model=PlanOut)
def reject_plan(
    id: UUID,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    lock_context(db, user.id)
    plan = owned(db, WeekPlan, id, user.id, lock=True)
    check_version(plan, if_match)
    if plan.status not in {"awaiting-input", "draft", "partially_accepted"}:
        raise Problem(409, "Kế hoạch đã nhận hết hoặc đã từ chối.")
    plan.status = "rejected"
    touch(plan)
    db.flush()
    etag(response, plan)
    return plan_output(plan, plan_items(db, plan.id))
