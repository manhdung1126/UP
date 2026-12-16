from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now, server_default=func.now()
    )


class OwnedRecord(Record):
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(80), default="Asia/Ho_Chi_Minh")


class DemoMembership(Base):
    __tablename__ = "demo_memberships"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, server_default=func.now()
    )


class PlanningContext(Base):
    __tablename__ = "planning_contexts"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("revision >= 0"),)


class RefreshToken(Record, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    family_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Task(OwnedRecord, Base):
    __tablename__ = "tasks"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="todo")
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimate_minutes: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        CheckConstraint("status IN ('todo','doing','done')"),
        CheckConstraint("priority IN ('low','medium','high')"),
        CheckConstraint("estimate_minutes > 0"),
    )


class Event(OwnedRecord, Base):
    __tablename__ = "events"
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(120))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    task_id: Mapped[UUID | None] = mapped_column(Uuid)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["task_id", "user_id"], ["tasks.id", "tasks.user_id"]),
        CheckConstraint("end_at > start_at"),
    )


class Exercise(Record, Base):
    __tablename__ = "exercises"
    source_id: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    equipment: Mapped[str | None] = mapped_column(String(120))
    primary_muscles: Mapped[list] = mapped_column(JSON)
    instructions: Mapped[list] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(Text)


class WorkoutSession(OwnedRecord, Base):
    __tablename__ = "workout_sessions"
    title: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="in_progress")
    source: Mapped[str] = mapped_column(String(20), default="manual")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimated_duration_minutes: Mapped[int | None] = mapped_column(Integer)
    planned_content: Mapped[dict | None] = mapped_column(JSON)
    routine_snapshot: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint("version >= 1"),
        CheckConstraint("estimated_duration_minutes > 0"),
        CheckConstraint("source IN ('manual','week-plan')"),
        CheckConstraint(
            "(status IN ('planned','skipped') AND started_at IS NULL AND ended_at IS NULL) OR (status='in_progress' AND started_at IS NOT NULL AND ended_at IS NULL) OR (status='completed' AND started_at IS NOT NULL AND ended_at IS NOT NULL AND ended_at >= started_at)"
        ),
    )


class WorkoutSet(Record, Base):
    __tablename__ = "workout_sets"
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("workout_sessions.id"), index=True
    )
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("exercises.id"))
    set_number: Mapped[int] = mapped_column(Integer)
    reps: Mapped[int] = mapped_column(Integer)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric())
    rpe: Mapped[Decimal | None] = mapped_column(Numeric())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("session_id", "set_number"),
        CheckConstraint("set_number > 0"),
        CheckConstraint("reps > 0"),
        CheckConstraint("weight_kg >= 0"),
        CheckConstraint("rpe >= 1 AND rpe <= 10"),
    )


class Food(Record, Base):
    __tablename__ = "foods"
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    serving_size: Mapped[Decimal] = mapped_column(Numeric())
    serving_unit: Mapped[str] = mapped_column(String(40))
    calories_kcal: Mapped[int] = mapped_column(Integer)
    protein_g: Mapped[Decimal] = mapped_column(Numeric())
    carbs_g: Mapped[Decimal] = mapped_column(Numeric())
    fat_g: Mapped[Decimal] = mapped_column(Numeric())
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    allergen_data_known: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint("serving_size > 0"),
        CheckConstraint(
            "calories_kcal >= 0 AND protein_g >= 0 AND carbs_g >= 0 AND fat_g >= 0"
        ),
    )


class PlannedMeal(OwnedRecord, Base):
    __tablename__ = "planned_meals"
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="planned")
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    template_snapshot: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        CheckConstraint("status IN ('planned','logged','skipped')"),
        CheckConstraint("estimated_duration_minutes > 0"),
    )


class MealLog(OwnedRecord, Base):
    __tablename__ = "meal_logs"
    meal_type: Mapped[str] = mapped_column(String(20))
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    planned_meal_id: Mapped[UUID | None] = mapped_column(Uuid)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("planned_meal_id"),
        ForeignKeyConstraint(
            ["planned_meal_id", "user_id"],
            ["planned_meals.id", "planned_meals.user_id"],
        ),
    )


class MealLogItem(Record, Base):
    __tablename__ = "meal_log_items"
    meal_log_id: Mapped[UUID] = mapped_column(ForeignKey("meal_logs.id"), index=True)
    food_id: Mapped[UUID] = mapped_column(ForeignKey("foods.id"))
    food_name: Mapped[str] = mapped_column(String(200))
    serving_size: Mapped[Decimal] = mapped_column(Numeric())
    serving_unit: Mapped[str] = mapped_column(String(40))
    servings: Mapped[Decimal] = mapped_column(Numeric())
    calories_kcal: Mapped[Decimal] = mapped_column(Numeric())
    protein_g: Mapped[Decimal] = mapped_column(Numeric())
    carbs_g: Mapped[Decimal] = mapped_column(Numeric())
    fat_g: Mapped[Decimal] = mapped_column(Numeric())
    __table_args__ = (CheckConstraint("servings >= 0.1 AND servings <= 50"),)


class NutritionProfile(OwnedRecord, Base):
    __tablename__ = "nutrition_profiles"
    age: Mapped[int] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(10))
    height_cm: Mapped[Decimal] = mapped_column(Numeric())
    weight_kg: Mapped[Decimal] = mapped_column(Numeric())
    activity_level: Mapped[str] = mapped_column(String(20))
    goal: Mapped[str] = mapped_column(String(20))
    allergies: Mapped[list] = mapped_column(JSON, default=list)
    dietary_restrictions: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (UniqueConstraint("user_id"),)


class WeekPlan(OwnedRecord, Base):
    __tablename__ = "week_plans"
    week_start: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(30), default="mock")
    goals: Mapped[dict] = mapped_column(JSON)
    context_revision: Mapped[int] = mapped_column(Integer)
    export_prompt: Mapped[str | None] = mapped_column(Text)
    rationale: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)


class AIPlanRequest(Record, Base):
    __tablename__ = "ai_plan_requests"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    family_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    request_body: Mapped[dict] = mapped_column(JSON)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lease_id: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)


class WeekPlanItem(Record, Base):
    __tablename__ = "week_plan_items"
    week_plan_id: Mapped[UUID] = mapped_column(ForeignKey("week_plans.id"), index=True)
    day_date: Mapped[date] = mapped_column(Date)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    payload: Mapped[dict] = mapped_column(JSON)
    created_resources: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (
        CheckConstraint("kind IN ('task','workout','meal')"),
        CheckConstraint("end_at > start_at"),
    )


class IdempotencyRecord(Record, Base):
    __tablename__ = "idempotency_records"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    scope: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    response_body: Mapped[dict] = mapped_column(JSON)
    response_etag: Mapped[str] = mapped_column(String(40))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (UniqueConstraint("user_id", "scope", "key"),)


class ResourceChange(Record, Base):
    __tablename__ = "resource_changes"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    operation: Mapped[str] = mapped_column(String(20))
    before: Mapped[dict] = mapped_column(JSON)
    after: Mapped[dict] = mapped_column(JSON)


class WorkoutRoutine(OwnedRecord, Base):
    __tablename__ = "workout_routines"
    title: Mapped[str] = mapped_column(String(120))
    content: Mapped[dict] = mapped_column(JSON)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MealTemplate(OwnedRecord, Base):
    __tablename__ = "meal_templates"
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[dict] = mapped_column(JSON)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RescueProposal(OwnedRecord, Base):
    __tablename__ = "rescue_proposals"
    status: Mapped[str] = mapped_column(String(20), default="draft")
    context_revision: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_body: Mapped[dict] = mapped_column(JSON)
    context_snapshot: Mapped[dict] = mapped_column(JSON)
    options: Mapped[list] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (CheckConstraint("status IN ('draft','applied','rejected')"),)
