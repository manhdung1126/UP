from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import AwareDatetime, Field
from sqlalchemy import cast, select
from sqlalchemy.dialects.postgresql import JSONB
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
    local_day_bounds,
    lock_context,
    owned,
    page_slice,
    paginate,
    touch,
)
from .identity import Current
from .models import Food, MealLog, MealLogItem, NutritionProfile, PlannedMeal, now
from .scheduling import ScheduleBlock

router = APIRouter(tags=["nutrition"])
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
Activity = Literal["sedentary", "light", "moderate", "active", "very_active"]


def schedule_blocks(db, user_id, start, end, limit):
    meals = db.execute(
        select(
            PlannedMeal.id,
            PlannedMeal.title,
            PlannedMeal.scheduled_at,
            PlannedMeal.estimated_duration_minutes,
        )
        .where(
            PlannedMeal.user_id == user_id,
            PlannedMeal.status == "planned",
            PlannedMeal.scheduled_at < end,
            PlannedMeal.scheduled_at
            + PlannedMeal.estimated_duration_minutes * timedelta(minutes=1)
            > start,
        )
        .order_by(PlannedMeal.scheduled_at, PlannedMeal.id)
        .limit(limit)
    )
    return [
        ScheduleBlock(
            "meal",
            meal.id,
            meal.title,
            aware(meal.scheduled_at),
            aware(meal.scheduled_at)
            + timedelta(minutes=meal.estimated_duration_minutes),
            "requires-confirmation",
        )
        for meal in meals
    ]


def has_planning_profile(db, user_id):
    return (
        db.scalar(
            select(NutritionProfile.user_id).where(NutritionProfile.user_id == user_id)
        )
        is not None
    )


def planning_profile(db, user_id):
    profile = db.scalar(
        select(NutritionProfile).where(NutritionProfile.user_id == user_id)
    )
    if profile is None:
        return None
    return {
        "allergies": list(profile.allergies),
        "dietaryRestrictions": list(profile.dietary_restrictions),
        "targetCaloriesKcal": nutrition_targets(profile).target_calories_kcal,
    }


def available_foods(user_id):
    return Food.user_id.is_(None) | (Food.user_id == user_id)


def food_catalog(db, user_id=None):
    return [
        {
            "foodId": str(f.id),
            **(
                {"name": f.name, "kcalPerServing": f.calories_kcal}
                if f.user_id is None
                else {}
            ),
            "servingSize": float(f.serving_size),
            "servingUnit": f.serving_unit,
            "allergenDataKnown": f.allergen_data_known,
        }
        for f in db.scalars(
            select(Food).where(available_foods(user_id)).order_by(Food.id)
        )
    ]


def planning_windows(db, user_id, start, end):
    meals = db.scalars(
        select(PlannedMeal).where(
            PlannedMeal.user_id == user_id,
            PlannedMeal.status == "planned",
            PlannedMeal.scheduled_at < end,
        )
    ).all()
    return [
        {
            "startAt": aware(m.scheduled_at).isoformat(),
            "endAt": aware(
                m.scheduled_at + timedelta(minutes=m.estimated_duration_minutes)
            ).isoformat(),
        }
        for m in meals
        if m.scheduled_at + timedelta(minutes=m.estimated_duration_minutes) > start
    ]


def validate_plan_meal(db, user_id, portions):
    ids = {UUID(str(i.food_id)) for i in portions}
    foods = db.scalars(
        select(Food).where(Food.id.in_(ids), available_foods(user_id))
    ).all()
    if {f.id for f in foods} != ids:
        raise Problem(422, "foodId không tồn tại trong thư viện.")
    profile = planning_profile(db, user_id)
    if profile:
        allergies = {a.strip().casefold() for a in profile["allergies"] if a.strip()}
        if allergies and any(
            not f.allergen_data_known
            or allergies.intersection(a.casefold() for a in f.allergens)
            for f in foods
        ):
            raise Problem(
                422,
                "Không thể chọn món: dữ liệu dị ứng chưa đủ hoặc có chất cần tránh.",
            )
        if any(r.strip() for r in profile["dietaryRestrictions"]):
            raise Problem(
                422, "Catalog chưa có dữ liệu để kiểm chứng chế độ ăn đã khai báo."
            )


def create_planned_meal(db, user_id, title, scheduled_at, duration, content):
    """Caller holds the context lock and owns the shared transaction."""
    portions = [MealItemInput.model_validate(p) for p in content["items"]]
    validate_plan_meal(db, user_id, portions)
    if duration < 1:
        raise Problem(422, "Bữa dự kiến cần thời lượng dương.")
    meal = PlannedMeal(
        user_id=user_id,
        title=title,
        scheduled_at=scheduled_at,
        estimated_duration_minutes=duration,
        snapshot=deepcopy(content),
        status="planned",
    )
    db.add(meal)
    db.flush()
    return meal


class FoodOut(APIModel):
    id: UUID
    name: str
    serving_size: float
    serving_unit: str
    calories_kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float
    allergens: list[str]
    allergen_data_known: bool
    source: str


class FoodList(APIModel):
    items: list[FoodOut]
    page: int
    size: int
    total: int


class MealItemInput(APIModel):
    food_id: UUID
    servings: Decimal = Field(ge=Decimal("0.1"), le=50)


class FoodPortionOut(APIModel):
    food_id: UUID
    servings: float = Field(ge=0.1, le=50)


class MealCreate(APIModel):
    meal_type: MealType
    logged_at: AwareDatetime
    note: str | None = Field(default=None, max_length=500)
    planned_meal_id: UUID | None = None
    items: list[MealItemInput] = Field(min_length=1, max_length=30)


class MealCorrectionItem(MealItemInput):
    item_id: UUID | None = None


class MealCorrection(APIModel):
    meal_type: MealType
    logged_at: AwareDatetime
    note: str | None = Field(default=None, max_length=500)
    items: list[MealCorrectionItem] = Field(min_length=1, max_length=30)


class MealItemOut(APIModel):
    id: UUID
    food_id: UUID
    food_name: str
    serving_size: float
    serving_unit: str
    servings: float
    calories_kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float


class MealOut(APIModel):
    id: UUID
    meal_type: MealType
    logged_at: datetime
    note: str | None
    planned_meal_id: UUID | None
    items: list[MealItemOut]
    total_calories_kcal: int
    total_protein_g: float
    total_carbs_g: float
    total_fat_g: float
    version: int
    created_at: datetime
    updated_at: datetime


class MealList(APIModel):
    items: list[MealOut]
    page: int
    size: int
    total: int


class ProfileInput(APIModel):
    age: int = Field(ge=18, le=100)
    sex: Literal["male", "female"]
    height_cm: Decimal = Field(ge=100, le=250)
    weight_kg: Decimal = Field(ge=30, le=300)
    activity_level: Activity
    goal: Literal["lose", "maintain", "gain"]
    allergies: list[str] = Field(default_factory=list, max_length=100)
    dietary_restrictions: list[str] = Field(default_factory=list, max_length=100)


class ProfileOut(ProfileInput):
    allergies: list[str] = Field(...)
    dietary_restrictions: list[str] = Field(...)
    height_cm: float = Field(ge=100, le=250)
    weight_kg: float = Field(ge=30, le=300)
    version: int
    updated_at: datetime


class TargetOut(APIModel):
    bmr_kcal: int
    tdee_kcal: int
    target_calories_kcal: int
    protein_g: int
    carbs_g: int
    fat_g: int
    formula: str
    disclaimer: str
    calculated_at: datetime


class PlannedMealOut(APIModel):
    id: UUID
    title: str
    meal_type: MealType
    status: Literal["planned", "logged", "skipped"]
    scheduled_at: datetime
    estimated_duration_minutes: int
    items: list[FoodPortionOut]
    version: int
    created_at: datetime
    updated_at: datetime


def round_int_half_up(value):
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def nutrition_targets(profile):
    """Exact Mifflin BMR; demo activity/goal/macro policy, not clinical advice."""
    factors = {
        "sedentary": "1.2",
        "light": "1.375",
        "moderate": "1.55",
        "active": "1.725",
        "very_active": "1.9",
    }
    bmr = 10 * profile.weight_kg + Decimal("6.25") * profile.height_cm - 5 * profile.age
    bmr += 5 if profile.sex == "male" else -161
    tdee = bmr * Decimal(factors[profile.activity_level])
    calories = max(
        Decimal(1200), tdee + {"lose": -300, "maintain": 0, "gain": 300}[profile.goal]
    )
    protein = min(2 * profile.weight_kg, calories * Decimal("0.4") / 4)
    fat = calories * Decimal("0.3") / 9
    carbs = (calories - protein * 4 - fat * 9) / 4
    return TargetOut(
        bmr_kcal=round_int_half_up(bmr),
        tdee_kcal=round_int_half_up(tdee),
        target_calories_kcal=round_int_half_up(calories),
        protein_g=round_int_half_up(protein),
        fat_g=round_int_half_up(fat),
        carbs_g=round_int_half_up(carbs),
        formula="Mifflin-St Jeor (1990)",
        disclaimer=(
            "UP ước tính nhu cầu theo mức vận động, điều chỉnh ±300 kcal theo mục tiêu "
            "cân nặng và đặt mức tối thiểu 1.200 kcal/ngày. Các mức đạm, carb và chất béo "
            "là giá trị tham khảo. Kết quả không thay thế tư vấn dinh dưỡng."
        ),
        calculated_at=now(),
    )


def meal_items(db, meal_id):
    return db.scalars(
        select(MealLogItem)
        .where(MealLogItem.meal_log_id == meal_id)
        .order_by(MealLogItem.created_at, MealLogItem.id)
    ).all()


def meal_result(meal, items):
    return MealOut(
        id=meal.id,
        meal_type=meal.meal_type,
        logged_at=meal.logged_at,
        note=meal.note,
        planned_meal_id=meal.planned_meal_id,
        version=meal.version,
        created_at=meal.created_at,
        updated_at=meal.updated_at,
        items=[
            MealItemOut(
                id=i.id,
                food_id=i.food_id,
                food_name=i.food_name,
                serving_size=i.serving_size,
                serving_unit=i.serving_unit,
                servings=i.servings,
                calories_kcal=round_int_half_up(i.calories_kcal),
                protein_g=i.protein_g,
                carbs_g=i.carbs_g,
                fat_g=i.fat_g,
            )
            for i in items
        ],
        total_calories_kcal=round_int_half_up(
            sum((i.calories_kcal for i in items), Decimal(0))
        ),
        total_protein_g=sum((i.protein_g for i in items), Decimal(0)),
        total_carbs_g=sum((i.carbs_g for i in items), Decimal(0)),
        total_fat_g=sum((i.fat_g for i in items), Decimal(0)),
    )


def meal_order(meal, sort):
    column = meal.logged_at if sort.lstrip("-") == "loggedAt" else meal.created_at
    return (column.desc() if sort.startswith("-") else column.asc(), meal.id)


def read_meals(db, parents, sort):
    # Limit the parent rows first, then load their items in the same snapshot.
    meal = aliased(MealLog, parents.subquery())
    rows = db.execute(
        select(meal, MealLogItem)
        .outerjoin(MealLogItem, MealLogItem.meal_log_id == meal.id)
        .order_by(*meal_order(meal, sort), MealLogItem.created_at, MealLogItem.id)
    )
    return [
        (parent, [item for _, item in group if item is not None])
        for parent, group in groupby(rows, key=lambda row: row[0])
    ]


@router.get("/foods", response_model=FoodList)
def list_foods(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    sort: Literal["name", "-name"] = "name",
    q: str | None = Query(None, max_length=100),
    exclude_allergen: str | None = Query(
        None, alias="excludeAllergen", min_length=1, max_length=100
    ),
):
    query = select(Food).where(available_foods(user.id))
    if q:
        query = query.where(Food.name.ilike(f"%{q}%"))
    if exclude_allergen:
        # Unknown allergen data cannot prove that an automatic selection is safe.
        query = query.where(
            Food.allergen_data_known.is_(True),
            ~cast(Food.allergens, JSONB).contains([exclude_allergen.strip().lower()]),
        )
    order = Food.name.desc() if sort.startswith("-") else Food.name.asc()
    return paginate(db, query, page, size, (order, Food.id))


@router.get("/meal-logs", response_model=MealList)
def list_meals(
    db: DB,
    user: Current,
    page: int = 1,
    size: int = 20,
    sort: Literal["loggedAt", "-loggedAt", "createdAt", "-createdAt"] = "-loggedAt",
    local_date: date | None = Query(None, alias="date"),
    meal_type: MealType | None = Query(None, alias="mealType"),
):
    query = select(MealLog).where(
        MealLog.user_id == user.id, MealLog.deleted_at.is_(None)
    )
    if local_date:
        start, end = local_day_bounds(user.timezone, local_date)
        query = query.where(MealLog.logged_at >= start, MealLog.logged_at < end)
    if meal_type:
        query = query.where(MealLog.meal_type == meal_type)
    parents, page, size, total = page_slice(
        db, query, page, size, meal_order(MealLog, sort)
    )
    return MealList(
        items=[
            meal_result(meal, items) for meal, items in read_meals(db, parents, sort)
        ],
        page=page,
        size=size,
        total=total,
    )


@router.post("/meal-logs", response_model=MealOut, status_code=201)
def create_meal(body: MealCreate, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    planned = None
    if body.planned_meal_id:
        planned = owned(db, PlannedMeal, body.planned_meal_id, user.id, lock=True)
        if planned.status != "planned":
            raise Problem(409, "Bữa dự kiến đã được ghi hoặc bỏ qua.")
    foods = {
        f.id: f
        for f in db.scalars(
            select(Food).where(
                Food.id.in_([i.food_id for i in body.items]), available_foods(user.id)
            )
        )
    }
    if any(i.food_id not in foods for i in body.items):
        raise Problem(422, "foodId không tồn tại trong thư viện.")
    meal = MealLog(
        user_id=user.id,
        meal_type=body.meal_type,
        logged_at=aware(body.logged_at),
        note=body.note,
        planned_meal_id=body.planned_meal_id,
    )
    db.add(meal)
    db.flush()
    for item in body.items:
        food = foods[item.food_id]
        db.add(
            MealLogItem(
                meal_log_id=meal.id,
                food_id=food.id,
                food_name=food.name,
                serving_size=food.serving_size,
                serving_unit=food.serving_unit,
                servings=item.servings,
                calories_kcal=Decimal(food.calories_kcal) * item.servings,
                protein_g=food.protein_g * item.servings,
                carbs_g=food.carbs_g * item.servings,
                fat_g=food.fat_g * item.servings,
            )
        )
    if planned:
        planned.status = "logged"
        touch(planned)
    bump_context(context)
    db.flush()
    response.headers["Location"] = f"/api/v1/meal-logs/{meal.id}"
    etag(response, meal)
    return meal_result(meal, meal_items(db, meal.id))


@router.get("/meal-logs/{id}", response_model=MealOut)
def get_meal(id: UUID, db: DB, user: Current, response: Response):
    parents = select(MealLog).where(
        MealLog.id == id, MealLog.user_id == user.id, MealLog.deleted_at.is_(None)
    )
    meals = read_meals(db, parents, "createdAt")
    if not meals:
        raise Problem(404, "Không tìm thấy nhật ký bữa ăn.")
    meal, items = meals[0]
    etag(response, meal)
    return meal_result(meal, items)


def active_meal(db, resource_id, user_id, lock=False):
    meal = owned(db, MealLog, resource_id, user_id, lock)
    if meal.deleted_at:
        raise Problem(404, "Không tìm thấy nhật ký bữa ăn.")
    return meal


def meal_snapshot(db, meal):
    items = db.scalars(
        select(MealLogItem)
        .where(MealLogItem.meal_log_id == meal.id)
        .order_by(MealLogItem.id)
    ).all()
    return {"meal": snapshot(meal), "items": [snapshot(i) for i in items]}


@router.put(
    "/meal-logs/{id}",
    response_model=MealOut,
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
def correct_meal(
    id: UUID,
    body: MealCorrection,
    db: DB,
    user: Current,
    response: Response,
    request: Request,
):
    context = lock_context(db, user.id)
    meal = active_meal(db, id, user.id, True)
    check_version(meal, request.headers.get("If-Match"))
    existing = {
        i.id: i
        for i in db.scalars(select(MealLogItem).where(MealLogItem.meal_log_id == id))
    }
    ids = [i.item_id for i in body.items if i.item_id is not None]
    if len(ids) != len(set(ids)) or any(i not in existing for i in ids):
        raise Problem(422, "itemId phải duy nhất và thuộc bữa ăn đang sửa.")
    if any(i.item_id and existing[i.item_id].food_id != i.food_id for i in body.items):
        raise Problem(422, "Đổi thực phẩm bằng cách bỏ món cũ và thêm món mới.")
    new_ids = {i.food_id for i in body.items if i.item_id is None}
    foods = {
        f.id: f
        for f in db.scalars(
            select(Food).where(Food.id.in_(new_ids), available_foods(user.id))
        )
    }
    if new_ids != set(foods):
        raise Problem(422, "foodId không tồn tại trong thư viện.")
    before = meal_snapshot(db, meal)
    for item in body.items:
        if item.item_id:
            row = existing[item.item_id]
            # Preserve the historical food snapshot when changing portions.
            for nutrient in ("calories_kcal", "protein_g", "carbs_g", "fat_g"):
                setattr(
                    row, nutrient, getattr(row, nutrient) / row.servings * item.servings
                )
            row.servings = item.servings
        else:
            food = foods[item.food_id]
            db.add(
                MealLogItem(
                    meal_log_id=id,
                    food_id=food.id,
                    food_name=food.name,
                    serving_size=food.serving_size,
                    serving_unit=food.serving_unit,
                    servings=item.servings,
                    calories_kcal=Decimal(food.calories_kcal) * item.servings,
                    protein_g=food.protein_g * item.servings,
                    carbs_g=food.carbs_g * item.servings,
                    fat_g=food.fat_g * item.servings,
                )
            )
    for item_id, row in existing.items():
        if item_id not in ids:
            db.delete(row)
    meal.meal_type, meal.logged_at, meal.note = (
        body.meal_type,
        aware(body.logged_at),
        body.note,
    )
    touch(meal)
    bump_context(context)
    db.flush()
    record_change(db, user.id, "meal-log", meal, before, meal_snapshot(db, meal))
    etag(response, meal)
    return meal_result(meal, meal_items(db, meal.id))


@router.delete(
    "/meal-logs/{id}",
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
def delete_meal(id: UUID, db: DB, user: Current, request: Request):
    context = lock_context(db, user.id)
    meal = active_meal(db, id, user.id, True)
    check_version(meal, request.headers.get("If-Match"))
    before = meal_snapshot(db, meal)
    if meal.planned_meal_id:
        planned = owned(db, PlannedMeal, meal.planned_meal_id, user.id, True)
        if planned.status != "logged":
            raise Problem(409, "Trạng thái bữa dự kiến không còn khớp nhật ký.")
        planned.status = "planned"
        touch(planned)
        meal.planned_meal_id = None
    meal.deleted_at = now()
    touch(meal)
    bump_context(context)
    record_change(db, user.id, "meal-log", meal, before, meal_snapshot(db, meal))
    return Response(status_code=204)


@router.get("/planned-meals/{id}", response_model=PlannedMealOut)
def get_planned_meal(id: UUID, db: DB, user: Current, response: Response):
    meal = owned(db, PlannedMeal, id, user.id)
    etag(response, meal)
    return PlannedMealOut(
        id=meal.id,
        title=meal.title,
        status=meal.status,
        scheduled_at=meal.scheduled_at,
        estimated_duration_minutes=meal.estimated_duration_minutes,
        meal_type=meal.snapshot["mealType"],
        items=meal.snapshot["items"],
        version=meal.version,
        created_at=meal.created_at,
        updated_at=meal.updated_at,
    )


@router.get("/nutrition-profile", response_model=ProfileOut)
def get_profile(db: DB, user: Current, response: Response):
    profile = db.scalar(
        select(NutritionProfile).where(NutritionProfile.user_id == user.id)
    )
    if profile is None:
        raise Problem(404, "Chưa có hồ sơ dinh dưỡng.")
    etag(response, profile)
    return profile


@router.put("/nutrition-profile", response_model=ProfileOut)
def put_profile(
    body: ProfileInput,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    profile = db.scalar(
        select(NutritionProfile)
        .where(NutritionProfile.user_id == user.id)
        .with_for_update()
    )
    if profile:
        check_version(profile, if_match)
        for key, value in body.model_dump().items():
            setattr(profile, key, value)
        touch(profile)
    else:
        if if_match is not None:
            raise Problem(412, "Hồ sơ chưa tồn tại nên không có phiên bản khớp.")
        profile = NutritionProfile(user_id=user.id, **body.model_dump())
        db.add(profile)
    bump_context(context)
    db.flush()
    etag(response, profile)
    return profile


@router.get("/nutrition-profile/targets", response_model=TargetOut)
def get_targets(db: DB, user: Current):
    profile = db.scalar(
        select(NutritionProfile).where(NutritionProfile.user_id == user.id)
    )
    if profile is None:
        raise Problem(404, "Cần tạo hồ sơ dinh dưỡng trước khi tính mục tiêu.")
    return nutrition_targets(profile)


def rescue_snapshot(db, user_id, resource_id):
    meal = owned(db, PlannedMeal, resource_id, user_id)
    policy = meal.template_snapshot
    if policy:
        totals = {
            k: policy[k]
            for k in ["totalCaloriesKcal", "totalProteinG", "totalCarbsG", "totalFatG"]
        }
    else:
        ids = {UUID(i["foodId"]) for i in meal.snapshot["items"]}
        foods = {
            f.id: f
            for f in db.scalars(
                select(Food).where(Food.id.in_(ids), available_foods(user_id))
            )
        }
        if set(foods) != ids:
            raise Problem(422, "Thiếu dữ liệu thực phẩm của bữa dự kiến.")
        raw = {
            n: sum(
                (
                    Decimal(getattr(foods[UUID(i["foodId"])], n))
                    * Decimal(str(i["servings"]))
                    for i in meal.snapshot["items"]
                ),
                Decimal(0),
            )
            for n in ["calories_kcal", "protein_g", "carbs_g", "fat_g"]
        }
        totals = {
            "totalCaloriesKcal": round_int_half_up(raw["calories_kcal"]),
            "totalProteinG": float(raw["protein_g"]),
            "totalCarbsG": float(raw["carbs_g"]),
            "totalFatG": float(raw["fat_g"]),
        }
    return {
        "totals": totals,
        "id": str(meal.id),
        "kind": "meal",
        "version": meal.version,
        "title": meal.title,
        "status": meal.status,
        "startAt": aware(meal.scheduled_at).isoformat(),
        "estimatedDurationMinutes": meal.estimated_duration_minutes,
        "content": deepcopy(meal.snapshot),
        "policy": deepcopy(meal.template_snapshot),
    }


def rescue_variants(db, user_id, snapshot, templates, allow_replace, max_cost):
    from .repair import Variant
    from .reusable import TemplateInput

    policy = snapshot["policy"]
    cost = policy.get("estimatedCostVnd") if policy else None
    result = []
    keep_valid = True
    if has_planning_profile(db, user_id):
        try:
            validate_plan_meal(
                db,
                user_id,
                [MealItemInput.model_validate(i) for i in snapshot["content"]["items"]],
            )
        except Problem:
            keep_valid = False
    if keep_valid and (
        max_cost is None or cost is not None and Decimal(str(cost)) <= max_cost
    ):
        result.append(
            Variant(
                "keep",
                snapshot["estimatedDurationMinutes"],
                0,
                {"content": deepcopy(snapshot["content"]), "cost": cost},
            )
        )
    if allow_replace and has_planning_profile(db, user_id):
        for template_id, content in templates.items():
            body = TemplateInput.model_validate(
                {
                    k: v
                    for k, v in content.items()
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
            if body.meal_type != snapshot["content"]["mealType"]:
                continue
            if max_cost is not None and (
                body.estimated_cost_vnd is None or body.estimated_cost_vnd > max_cost
            ):
                continue
            try:
                validate_plan_meal(db, user_id, body.items)
            except Problem:
                continue
            result.append(
                Variant(
                    "template:" + template_id,
                    body.estimated_duration_minutes,
                    1,
                    {
                        "content": {
                            "mealType": body.meal_type,
                            "items": [
                                {
                                    "foodId": str(i.food_id),
                                    "servings": float(i.servings),
                                }
                                for i in body.items
                            ],
                        },
                        "cost": float(body.estimated_cost_vnd)
                        if body.estimated_cost_vnd is not None
                        else None,
                        "title": body.title,
                        "templateId": template_id,
                        "totals": {
                            k: content[k]
                            for k in [
                                "totalCaloriesKcal",
                                "totalProteinG",
                                "totalCarbsG",
                                "totalFatG",
                            ]
                        },
                    },
                )
            )
            if len(result) == 3:
                break
    return tuple(result)


def apply_rescue(db, user_id, resource_id, version, after, template_snapshot=None):
    meal = owned(db, PlannedMeal, resource_id, user_id, True)
    if meal.version != version or meal.status != "planned":
        raise Problem(409, "Bữa ăn không còn ở phiên bản dự kiến.")
    before = snapshot(meal)
    if template_snapshot is not None:
        validate_plan_meal(db, user_id, after.meal_content.items)
        meal.template_snapshot = deepcopy(template_snapshot)
    meal.scheduled_at = after.start_at
    meal.estimated_duration_minutes = after.estimated_duration_minutes
    meal.title = after.title
    meal.snapshot = after.meal_content.model_dump(mode="json", by_alias=True)
    touch(meal)
    db.flush()
    record_change(db, user_id, "planned-meal", meal, before, snapshot(meal))
    return meal
