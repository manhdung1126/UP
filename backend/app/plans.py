import json
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response
from pydantic import AwareDatetime, Field, field_validator, model_validator
from sqlalchemy import select

from .common import APIModel, DB, Problem, aware, etag, lock_context, owned
from .identity import Current
from .models import (
    Event,
    Exercise,
    Food,
    NutritionProfile,
    PlannedMeal,
    Task,
    WeekPlan,
    WeekPlanItem,
    WorkoutSession,
)
from .nutrition import FoodPortionOut, MealType, nutrition_targets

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


class PlannedExercise(APIModel):
    exercise_id: UUID
    sets: int = Field(ge=1, strict=True)
    reps: int = Field(ge=1, strict=True)
    weight_kg: float | None = Field(default=None, ge=0)


class WorkoutPayload(APIModel):
    estimated_duration_minutes: int = Field(ge=1, strict=True)
    exercises: list[PlannedExercise] = Field(min_length=1)


class MealPayload(APIModel):
    meal_type: MealType
    items: list[FoodPortionOut] = Field(min_length=1, max_length=30)


class PlanItemBase(APIModel):
    id: UUID
    day_date: date
    start_at: AwareDatetime
    end_at: AwareDatetime
    title: str = Field(min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=1000)
    accepted: bool = False

    @model_validator(mode="after")
    def interval(self):
        if self.end_at <= self.start_at:
            raise ValueError("endAt phải sau startAt.")
        return self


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


def plan_output(db, plan):
    items = db.scalars(
        select(WeekPlanItem)
        .where(WeekPlanItem.week_plan_id == plan.id)
        .order_by(WeekPlanItem.start_at, WeekPlanItem.id)
    ).all()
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
            }
            for i in items
        ],
    )


def mock_items(db, user, body, profile):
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
            "summary": "[MOCK] Mục minh họa, cần người dùng duyệt.",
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
                    "Khối học tập minh họa",
                    9,
                    study_minutes,
                    TaskPayload(priority="high", estimate_minutes=study_minutes),
                )
            )
        )
    if body.goals.workout_days_per_week > 0:
        if db.get(Exercise, EXERCISE) is None:
            raise Problem(
                409, "Thiếu Exercise demo. Hãy chạy seed trước khi tạo draft mock."
            )
        items.append(
            WorkoutItem(
                **item(
                    "workout",
                    "Buổi tập minh họa",
                    18,
                    60,
                    WorkoutPayload(
                        estimated_duration_minutes=60,
                        exercises=[
                            PlannedExercise(exercise_id=EXERCISE, sets=3, reps=10)
                        ],
                    ),
                )
            )
        )
    foods = [db.get(Food, food_id) for food_id in [CHICKEN, RICE]]
    if any(f is None for f in foods):
        raise Problem(409, "Thiếu Food demo. Hãy chạy seed trước khi tạo draft mock.")
    if profile and profile.allergies:
        allergies = {a.strip().lower() for a in profile.allergies}
        if any(
            not f.allergen_data_known
            or allergies.intersection(a.lower() for a in f.allergens)
            for f in foods
        ):
            raise Problem(
                422,
                "Không thể tự chọn món: dữ liệu dị ứng chưa đủ hoặc có chất cần tránh.",
            )
    items.append(
        MealItem(
            **item(
                "meal",
                "Bữa trưa minh họa",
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
    events = db.scalars(
        select(Event).where(
            Event.user_id == user.id, Event.start_at < end, Event.end_at > start
        )
    ).all()
    sessions = db.scalars(
        select(WorkoutSession).where(
            WorkoutSession.user_id == user.id,
            WorkoutSession.status == "planned",
            WorkoutSession.scheduled_at >= start,
            WorkoutSession.scheduled_at < end,
        )
    ).all()
    meals = db.scalars(
        select(PlannedMeal).where(
            PlannedMeal.user_id == user.id,
            PlannedMeal.status == "planned",
            PlannedMeal.scheduled_at >= start,
            PlannedMeal.scheduled_at < end,
        )
    ).all()
    tasks = db.scalars(
        select(Task).where(
            Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "done"
        )
    ).all()
    busy = [
        {"startAt": aware(e.start_at).isoformat(), "endAt": aware(e.end_at).isoformat()}
        for e in events
    ]
    for resource in [*sessions, *meals]:
        if resource.estimated_duration_minutes:
            busy.append(
                {
                    "startAt": aware(resource.scheduled_at).isoformat(),
                    "endAt": (
                        aware(resource.scheduled_at)
                        + timedelta(minutes=resource.estimated_duration_minutes)
                    ).isoformat(),
                }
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
        "openTaskConstraints": [
            {
                "taskId": str(t.id),
                "estimateMinutes": t.estimate_minutes,
                "dueAt": aware(t.due_at).isoformat() if t.due_at else None,
            }
            for t in tasks
        ],
        "nutrition": {
            "allergyConstraintsPresent": bool(profile and profile.allergies),
            "dietaryConstraintsPresent": bool(profile and profile.dietary_restrictions),
            "allergenUnknownMustNotBeSelected": True,
        },
        "exerciseCatalog": [
            {"exerciseId": str(e.id)}
            for e in db.scalars(select(Exercise).order_by(Exercise.id))
        ],
        "foodCatalog": [
            {
                "foodId": str(f.id),
                "servingSize": float(f.serving_size),
                "servingUnit": f.serving_unit,
                "allergenDataKnown": f.allergen_data_known,
            }
            for f in db.scalars(select(Food).order_by(Food.id))
        ],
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
        "Không tự tạo actuals. Chưa hỗ trợ nhập/xác nhận ở Tuần 13. "
        "Focus, notes và nội dung riêng tư không được xuất; hãy bổ sung thủ công nếu muốn. "
        "Nếu có allergy/dietary constraints, cần người dùng cung cấp thêm trước khi chọn món.\n"
        + json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    )


@router.post("/week-plans", response_model=PlanOut, status_code=201)
def create_plan(body: PlanCreate, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    profile = db.scalar(
        select(NutritionProfile).where(NutritionProfile.user_id == user.id)
    )
    goals = body.goals.model_dump(mode="json", by_alias=True)
    if goals["dailyCalorieTargetKcal"] is None and profile:
        target = nutrition_targets(profile).target_calories_kcal
        if target > 6000:
            raise Problem(
                422,
                "Mục tiêu tính từ profile vượt 6000 kcal của WeekPlan. Hãy xem lại profile hoặc chỉ định mục tiêu trong khoảng hợp lệ.",
            )
        goals["dailyCalorieTargetKcal"] = target
    if body.mode == "mock":
        items = mock_items(db, user, body, profile)
        export_prompt = None
        rationale = "[MOCK] Lát cắt minh họa thứ Hai với UUID thật; chưa tối ưu đủ mục tiêu cả tuần. Không tạo cam kết hoặc nhật ký thực tế. Chi phí và dữ liệu dị ứng có thể chưa biết."
    else:
        items = []
        export_prompt = export_context(db, user, body, context.revision, profile, goals)
        rationale = "[BYOAI] Đang chờ nhập; Tuần 13 chỉ lưu/xem prompt. Chưa có chức năng nhập hoặc nhận kế hoạch."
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
    return plan_output(db, plan)


@router.get("/week-plans/{id}", response_model=PlanOut)
def get_plan(id: UUID, db: DB, user: Current, response: Response):
    plan = owned(db, WeekPlan, id, user.id)
    etag(response, plan)
    return plan_output(db, plan)
