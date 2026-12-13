"""Reusable user-owned inputs. Scheduling creates plans, never performed results."""

from copy import deepcopy
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, Query, Response
from pydantic import AwareDatetime, Field, field_validator, model_validator
from sqlalchemy import func, select

from . import fitness, nutrition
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
from .models import (
    Exercise,
    Food,
    MealLog,
    MealLogItem,
    MealTemplate,
    NutritionProfile,
    WorkoutRoutine,
    now,
)

router = APIRouter(tags=["library"])


class RoutineExercise(fitness.PlannedWorkoutExercise):
    essential: bool = Field(default=True, strict=True)
    minimum_sets: int = Field(default=1, ge=1, le=50, strict=True)

    @model_validator(mode="after")
    def minimum(self):
        if self.minimum_sets > self.sets:
            raise ValueError("minimumSets không vượt sets.")
        return self


class RoutineInput(APIModel):
    title: str = Field(min_length=1, max_length=120)
    estimated_duration_minutes: int = Field(ge=1, le=240, strict=True)
    short_duration_minutes: int | None = Field(default=None, ge=1, le=240, strict=True)
    exercises: list[RoutineExercise] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def policy(self):
        if self.short_duration_minutes is not None and (
            self.short_duration_minutes >= self.estimated_duration_minutes
            or not any(e.essential for e in self.exercises)
        ):
            raise ValueError(
                "Bản ngắn cần thời lượng nhỏ hơn và ít nhất một bài thiết yếu."
            )
        return self


class RoutineOut(RoutineInput):
    id: UUID
    version: int
    created_at: datetime
    updated_at: datetime


class RoutineList(APIModel):
    items: list[RoutineOut]
    page: int
    size: int
    total: int


class TemplateInput(APIModel):
    title: str = Field(min_length=1, max_length=200)
    meal_type: nutrition.MealType
    estimated_duration_minutes: int = Field(ge=1, le=180, strict=True)
    estimated_cost_vnd: Decimal | None = Field(default=None, ge=0, le=100000000)
    items: list[nutrition.MealItemInput] = Field(min_length=1, max_length=30)


class TemplateOut(TemplateInput):
    id: UUID
    version: int
    total_calories_kcal: int
    total_protein_g: float
    total_carbs_g: float
    total_fat_g: float
    created_at: datetime
    updated_at: datetime


class TemplateList(APIModel):
    items: list[TemplateOut]
    page: int
    size: int
    total: int


class ScheduleInput(APIModel):
    scheduled_at: AwareDatetime


class FoodInput(APIModel):
    name: str = Field(min_length=1, max_length=200)
    serving_size: Decimal = Field(gt=0, le=10000)
    serving_unit: str = Field(min_length=1, max_length=40)
    calories_kcal: int = Field(ge=0, le=100000, strict=True)
    protein_g: Decimal = Field(ge=0, le=10000)
    carbs_g: Decimal = Field(ge=0, le=10000)
    fat_g: Decimal = Field(ge=0, le=10000)
    allergens: list[str] = Field(default_factory=list, max_length=50)
    allergen_data_known: bool = Field(default=False, strict=True)
    source: str = Field(min_length=1, max_length=500)

    @field_validator("allergens")
    @classmethod
    def normalized_allergens(cls, values):
        if any(not v.strip() or len(v) > 100 for v in values):
            raise ValueError("Tên chất dị ứng cần 1–100 ký tự.")
        return sorted({v.strip().casefold() for v in values})


class DaySummary(APIModel):
    date: date
    timezone: str
    meal_count: int
    total_calories_kcal: int
    total_protein_g: float
    total_carbs_g: float
    total_fat_g: float
    target_calories_kcal: int | None


def active(db, model, id, user_id, lock=False):
    record = owned(db, model, id, user_id, lock)
    if record.deleted_at:
        raise Problem(404, "Không tìm thấy mẫu.")
    return record


def routine_output(r):
    return dict(
        r.content,
        id=r.id,
        version=r.version,
        createdAt=r.created_at,
        updatedAt=r.updated_at,
    )


def template_output(r):
    return dict(
        **{k: v for k, v in r.content.items() if k != "foodSnapshots"},
        id=r.id,
        version=r.version,
        createdAt=r.created_at,
        updatedAt=r.updated_at,
    )


def validate_routine(db, body):
    ids = {e.exercise_id for e in body.exercises}
    if ids != set(db.scalars(select(Exercise.id).where(Exercise.id.in_(ids)))):
        raise Problem(422, "Bài tập không tồn tại.")


def template_content(db, user_id, body):
    ids = {i.food_id for i in body.items}
    foods = {
        f.id: f
        for f in db.scalars(
            select(Food).where(Food.id.in_(ids), nutrition.available_foods(user_id))
        )
    }
    if ids != set(foods):
        raise Problem(422, "Thực phẩm không tồn tại hoặc không thuộc thư viện của bạn.")
    result = body.model_dump(mode="json", by_alias=True)
    totals = {
        n: sum(
            (Decimal(getattr(foods[i.food_id], n)) * i.servings for i in body.items),
            Decimal(0),
        )
        for n in ["calories_kcal", "protein_g", "carbs_g", "fat_g"]
    }
    result.update(
        totalCaloriesKcal=nutrition.round_int_half_up(totals["calories_kcal"]),
        totalProteinG=float(totals["protein_g"]),
        totalCarbsG=float(totals["carbs_g"]),
        totalFatG=float(totals["fat_g"]),
    )
    result["foodSnapshots"] = [snapshot(foods[i.food_id]) for i in body.items]
    return result


def list_records(db, user, model, page, size, output):
    page, size = page_query(page, size)
    query = select(model).where(model.user_id == user.id, model.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(model.updated_at.desc(), model.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return {
        "items": [output(r) for r in rows],
        "page": page,
        "size": size,
        "total": total,
    }


@router.post("/foods", response_model=nutrition.FoodOut, status_code=201)
def create_food(body: FoodInput, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    food = Food(user_id=user.id, **body.model_dump())
    db.add(food)
    bump_context(context)
    db.flush()
    return food


@router.get("/nutrition-summary", response_model=DaySummary)
def daily_summary(db: DB, user: Current, local_date: date = Query(alias="date")):
    zone = ZoneInfo(user.timezone)
    start = aware(datetime.combine(local_date, time.min, zone))
    end = aware(datetime.combine(local_date + timedelta(days=1), time.min, zone))
    totals = db.execute(
        select(
            func.count(func.distinct(MealLog.id)),
            *(
                func.coalesce(func.sum(getattr(MealLogItem, n)), 0)
                for n in ["calories_kcal", "protein_g", "carbs_g", "fat_g"]
            ),
        )
        .join(MealLogItem, MealLogItem.meal_log_id == MealLog.id)
        .where(
            MealLog.user_id == user.id,
            MealLog.deleted_at.is_(None),
            MealLog.logged_at >= start,
            MealLog.logged_at < end,
        )
    ).one()
    profile = db.scalar(
        select(NutritionProfile).where(NutritionProfile.user_id == user.id)
    )
    return DaySummary(
        date=local_date,
        timezone=user.timezone,
        meal_count=totals[0],
        total_calories_kcal=nutrition.round_int_half_up(totals[1]),
        total_protein_g=totals[2],
        total_carbs_g=totals[3],
        total_fat_g=totals[4],
        target_calories_kcal=nutrition.nutrition_targets(profile).target_calories_kcal
        if profile
        else None,
    )


@router.get("/workout-routines", response_model=RoutineList)
def list_routines(db: DB, user: Current, page: int = 1, size: int = 20):
    return list_records(db, user, WorkoutRoutine, page, size, routine_output)


@router.post("/workout-routines", response_model=RoutineOut, status_code=201)
def create_routine(body: RoutineInput, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    validate_routine(db, body)
    row = WorkoutRoutine(
        user_id=user.id,
        title=body.title,
        content=body.model_dump(mode="json", by_alias=True),
    )
    db.add(row)
    bump_context(context)
    db.flush()
    etag(response, row)
    response.headers["Location"] = f"/api/v1/workout-routines/{row.id}"
    return routine_output(row)


@router.get("/workout-routines/{id}", response_model=RoutineOut)
def get_routine(id: UUID, db: DB, user: Current, response: Response):
    row = active(db, WorkoutRoutine, id, user.id)
    etag(response, row)
    return routine_output(row)


@router.put("/workout-routines/{id}", response_model=RoutineOut)
def update_routine(
    id: UUID,
    body: RoutineInput,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, WorkoutRoutine, id, user.id, True)
    check_version(row, if_match)
    validate_routine(db, body)
    before = snapshot(row)
    row.title = body.title
    row.content = body.model_dump(mode="json", by_alias=True)
    touch(row)
    bump_context(context)
    record_change(db, user.id, "routine", row, before, snapshot(row))
    db.flush()
    etag(response, row)
    return routine_output(row)


@router.delete("/workout-routines/{id}", status_code=204)
def delete_routine(
    id: UUID,
    db: DB,
    user: Current,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, WorkoutRoutine, id, user.id, True)
    check_version(row, if_match)
    before = snapshot(row)
    row.deleted_at = now()
    touch(row)
    bump_context(context)
    record_change(db, user.id, "routine", row, before, snapshot(row))
    return Response(status_code=204)


@router.post(
    "/workout-routines/{id}:schedule",
    response_model=fitness.SessionOut,
    status_code=201,
)
def schedule_routine(
    id: UUID,
    body: ScheduleInput,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, WorkoutRoutine, id, user.id, True)
    check_version(row, if_match)
    content = RoutineInput.model_validate(row.content)
    exercises = [
        {
            k: v
            for k, v in e.model_dump(
                mode="json", by_alias=True, exclude_none=True
            ).items()
            if k not in {"essential", "minimumSets"}
        }
        for e in content.exercises
    ]
    session = fitness.create_planned_session(
        db,
        user.id,
        row.title,
        body.scheduled_at,
        content.estimated_duration_minutes,
        {"exercises": exercises},
    )
    session.source = "manual"
    session.routine_snapshot = deepcopy(row.content)
    bump_context(context)
    db.flush()
    etag(response, session)
    response.headers["Location"] = f"/api/v1/workout-sessions/{session.id}"
    return fitness.session_result(session, [])


@router.get("/meal-templates", response_model=TemplateList)
def list_templates(db: DB, user: Current, page: int = 1, size: int = 20):
    return list_records(db, user, MealTemplate, page, size, template_output)


@router.post("/meal-templates", response_model=TemplateOut, status_code=201)
def create_template(body: TemplateInput, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    row = MealTemplate(
        user_id=user.id, title=body.title, content=template_content(db, user.id, body)
    )
    db.add(row)
    bump_context(context)
    db.flush()
    etag(response, row)
    response.headers["Location"] = f"/api/v1/meal-templates/{row.id}"
    return template_output(row)


@router.get("/meal-templates/{id}", response_model=TemplateOut)
def get_template(id: UUID, db: DB, user: Current, response: Response):
    row = active(db, MealTemplate, id, user.id)
    etag(response, row)
    return template_output(row)


@router.put("/meal-templates/{id}", response_model=TemplateOut)
def update_template(
    id: UUID,
    body: TemplateInput,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, MealTemplate, id, user.id, True)
    check_version(row, if_match)
    before = snapshot(row)
    row.title = body.title
    row.content = template_content(db, user.id, body)
    touch(row)
    bump_context(context)
    record_change(db, user.id, "meal-template", row, before, snapshot(row))
    db.flush()
    etag(response, row)
    return template_output(row)


@router.delete("/meal-templates/{id}", status_code=204)
def delete_template(
    id: UUID,
    db: DB,
    user: Current,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, MealTemplate, id, user.id, True)
    check_version(row, if_match)
    before = snapshot(row)
    row.deleted_at = now()
    touch(row)
    bump_context(context)
    record_change(db, user.id, "meal-template", row, before, snapshot(row))
    return Response(status_code=204)


@router.post(
    "/meal-templates/{id}:schedule",
    response_model=nutrition.PlannedMealOut,
    status_code=201,
)
def schedule_template(
    id: UUID,
    body: ScheduleInput,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    row = active(db, MealTemplate, id, user.id, True)
    check_version(row, if_match)
    content = TemplateInput.model_validate(
        {
            k: v
            for k, v in row.content.items()
            if k
            in {
                "title",
                "mealType",
                "estimatedDurationMinutes",
                "estimatedCostVnd",
                "items",
            }
        }
    )
    meal = nutrition.create_planned_meal(
        db,
        user.id,
        row.title,
        body.scheduled_at,
        content.estimated_duration_minutes,
        {
            "mealType": content.meal_type,
            "items": [i.model_dump(mode="json", by_alias=True) for i in content.items],
        },
    )
    meal.template_snapshot = deepcopy(row.content)
    bump_context(context)
    db.flush()
    etag(response, meal)
    response.headers["Location"] = f"/api/v1/planned-meals/{meal.id}"
    return nutrition.get_planned_meal(meal.id, db, user, response)


class LastSetOut(APIModel):
    item: fitness.SetOut | None


@router.get("/exercises/{id}/last-set", response_model=LastSetOut)
def last_set(id: UUID, db: DB, user: Current):
    from .models import WorkoutSession, WorkoutSet

    item = db.scalar(
        select(WorkoutSet)
        .join(WorkoutSession, WorkoutSession.id == WorkoutSet.session_id)
        .where(
            WorkoutSession.user_id == user.id,
            WorkoutSession.status.in_(["in_progress", "completed"]),
            WorkoutSet.exercise_id == id,
            WorkoutSet.deleted_at.is_(None),
        )
        .order_by(WorkoutSet.created_at.desc(), WorkoutSet.id)
        .limit(1)
    )
    if db.get(Exercise, id) is None:
        raise Problem(404, "Bài tập không tồn tại.")
    return LastSetOut(item=item)
