"""Snapshot -> bounded pure repair -> immutable proposal -> atomic confirmed apply."""

import hashlib
import json
from copy import deepcopy
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, Request, Response
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import select

from . import fitness, nutrition, planner, repair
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
    touch,
)
from .identity import Current
from .models import IdempotencyRecord, MealTemplate, RescueProposal, now
from .reusable import active

router = APIRouter(tags=["rescue"])


class TimeWindow(APIModel):
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def valid(self):
        if self.end_at <= self.start_at:
            raise ValueError("endAt phải sau startAt.")
        return self


class RescueInput(APIModel):
    activity_ids: list[str] = Field(min_length=1, max_length=3)
    availability: list[TimeWindow] = Field(default_factory=list, max_length=12)
    mode: Literal["preserve_goals", "minimize_changes"] = "preserve_goals"
    allow_move_workout: bool = Field(default=False, strict=True)
    allow_move_meal: bool = Field(default=False, strict=True)
    allow_next_day: bool = Field(default=False, strict=True)
    allow_short_workout: bool = Field(default=False, strict=True)
    allow_skip_workout: bool = Field(default=False, strict=True)
    allow_replace_meal: bool = Field(default=False, strict=True)
    meal_template_ids: list[UUID] = Field(default_factory=list, max_length=2)
    max_meal_cost_vnd: Decimal | None = Field(default=None, ge=0, le=100000000)

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.activity_ids)) != len(self.activity_ids) or len(
            set(self.meal_template_ids)
        ) != len(self.meal_template_ids):
            raise ValueError("Không lặp activityIds hoặc mealTemplateIds.")
        for value in self.activity_ids:
            kind, _, id = value.partition(":")
            if kind not in {"workout", "meal"}:
                raise ValueError("Chỉ chọn workout:UUID hoặc meal:UUID.")
            UUID(id)
        if self.meal_template_ids and not self.allow_replace_meal:
            raise ValueError("Chỉ chọn mẫu thay thế sau khi cho phép thay bữa.")
        return self


class MealContent(APIModel):
    meal_type: nutrition.MealType
    items: list[nutrition.FoodPortionOut] = Field(min_length=1, max_length=30)


class ScheduledState(APIModel):
    title: str
    status: Literal["planned", "skipped"]
    start_at: datetime
    end_at: datetime
    estimated_duration_minutes: int = Field(ge=1)
    workout_content: fitness.PlannedWorkoutContent | None = None
    meal_content: MealContent | None = None
    estimated_cost_vnd: float | None = None
    total_calories_kcal: int | None = None
    total_protein_g: float | None = None
    total_carbs_g: float | None = None
    total_fat_g: float | None = None


class Change(APIModel):
    kind: Literal["workout", "meal"]
    resource_id: UUID
    resource_uri: str
    version: int
    variant: str
    template_id: UUID | None = None
    before: ScheduledState
    after: ScheduledState


class Option(APIModel):
    id: UUID
    title: str
    goal_penalty: int
    changed_blocks: int
    shift_minutes: float
    actions: list[Change] = Field(min_length=1, max_length=3)
    warnings: list[str]


class AppliedResource(APIModel):
    resource_uri: str
    version: int


class ApplyOut(APIModel):
    proposal_id: UUID
    status: Literal["applied"]
    option_id: UUID
    changed_count: int
    resources: list[AppliedResource]
    updated_at: datetime


class ProposalOut(APIModel):
    id: UUID
    status: Literal["draft", "applied", "rejected"]
    context_revision: int
    expires_at: datetime
    options: list[Option]
    result: ApplyOut | None
    version: int
    created_at: datetime
    updated_at: datetime


class RescueOut(APIModel):
    status: Literal["ready", "needs_context", "no_solution", "no_changes"]
    reason: str
    proposal: ProposalOut | None
    placements_tried: int
    missing_context: list[str]


class ApplyInput(APIModel):
    option_id: UUID


def proposal_output(row):
    return ProposalOut.model_validate(row)


def schedules(db, user_id, start, end):
    blocks = []
    for domain in [planner, fitness, nutrition]:
        blocks.extend(
            domain.schedule_blocks(db, user_id, start, end, 501 - len(blocks))
        )
        if len(blocks) > 500:
            raise Problem(
                422, "Rescue vượt 500 khối. Hãy thu hẹp dữ liệu trong hôm nay/ngày mai."
            )
    return blocks


def state_of(data):
    at = datetime.fromisoformat(data["startAt"])
    minutes = data["estimatedDurationMinutes"]
    policy = data["policy"]
    return ScheduledState(
        title=data["title"],
        status="planned",
        start_at=at,
        end_at=at + timedelta(minutes=minutes),
        estimated_duration_minutes=minutes,
        workout_content=data["content"] if data["kind"] == "workout" else None,
        meal_content=data["content"] if data["kind"] == "meal" else None,
        **data.get("totals", {}),
        estimated_cost_vnd=float(policy["estimatedCostVnd"])
        if data["kind"] == "meal"
        and policy
        and policy.get("estimatedCostVnd") is not None
        else None,
    )


def read_snapshot(db, user, body, stamp):
    zone = ZoneInfo(user.timezone)
    end = aware(
        datetime.combine(
            stamp.astimezone(zone).date() + timedelta(days=2), time.min, zone
        )
    )
    context = lock_context(db, user.id)
    blocks = schedules(db, user.id, stamp, end)
    data = {}
    for key in body.activity_ids:
        kind, raw = key.split(":")
        domain = fitness if kind == "workout" else nutrition
        row = domain.rescue_snapshot(db, user.id, UUID(raw))
        if row["status"] != "planned":
            raise Problem(409, "Chỉ điều chỉnh hoạt động còn dự kiến.")
        if (
            row["startAt"] is None
            or not stamp < datetime.fromisoformat(row["startAt"]) < end
        ):
            raise Problem(
                409,
                "Hoạt động phải chưa bắt đầu và thuộc phần còn lại của hôm nay/ngày mai.",
            )
        if (
            datetime.fromisoformat(row["startAt"])
            + timedelta(minutes=row["estimatedDurationMinutes"])
            > end
        ):
            raise Problem(422, "Hoạt động vượt horizon Rescue.")
        data[key] = row
    templates = {
        str(id): deepcopy(active(db, MealTemplate, id, user.id).content)
        for id in body.meal_template_ids
    }
    windows = []
    for w in body.availability:
        if w.start_at >= end or w.end_at > end:
            raise Problem(
                422,
                "Giờ rảnh cần nằm trong hôm nay/ngày mai, không vượt nửa đêm kết thúc ngày mai.",
            )
        if w.end_at > stamp:
            windows.append((max(aware(w.start_at), stamp), aware(w.end_at)))
    missing = []
    if not windows:
        missing.append("availability")
    if any(b.end_estimated for b in blocks):
        missing.append("workoutEnd")
    if planner.unresolved_deadlines(db, user.id, stamp, end):
        missing.append("unscheduledDeadline")
    profile = nutrition.has_planning_profile(db, user.id)
    warnings = []
    if not profile:
        warnings.append(
            "Chưa có hồ sơ dinh dưỡng: giữ nội dung bữa cũ; không tự chọn món thay thế."
        )
    if body.max_meal_cost_vnd is None:
        warnings.append(
            "Không có giới hạn chi phí; chi phí chưa biết không được coi là bằng 0."
        )
    activities = []
    for key, row in data.items():
        at = datetime.fromisoformat(row["startAt"])
        day = at.astimezone(zone).date()
        left = max(stamp, aware(datetime.combine(day, time.min, zone)))
        right = (
            end
            if body.allow_next_day
            else aware(datetime.combine(day + timedelta(days=1), time.min, zone))
        )
        if row["kind"] == "workout":
            variants = fitness.rescue_variants(
                row, body.allow_short_workout, body.allow_skip_workout
            )
            movable = body.allow_move_workout
        else:
            variants = nutrition.rescue_variants(
                db,
                user.id,
                row,
                templates,
                body.allow_replace_meal,
                body.max_meal_cost_vnd,
            )
            movable = body.allow_move_meal
            if (
                not variants
                and body.max_meal_cost_vnd is not None
                and (not row["policy"] or row["policy"].get("estimatedCostVnd") is None)
            ):
                missing.append("mealCost")
        if not variants:
            # A fully filtered domain has no permissible candidate, never silently
            # relaxed. The caller reports no_solution unless context is missing.
            return {
                "revision": context.revision,
                "missing": missing,
                "warnings": warnings,
                "empty": True,
            }
        activities.append(
            repair.Activity(
                key,
                row["kind"],
                at,
                at + timedelta(minutes=row["estimatedDurationMinutes"]),
                left,
                right,
                movable,
                variants,
            )
        )
    fixed = [(b.start_at, b.end_at) for b in blocks if b.block_id not in data]
    return {
        "revision": context.revision,
        "missing": sorted(set(missing)),
        "warnings": warnings,
        "activities": activities,
        "fixed": fixed,
        "windows": repair.merge_windows(windows),
        "data": data,
        "templates": templates,
        "end": end,
        "empty": False,
    }


def build_options(snapshot, candidates):
    options = []
    for candidate in candidates:
        if not candidate["changedBlocks"]:
            continue
        actions = []
        for activity, variant, at in candidate["rows"]:
            if variant.key == "keep" and at == activity.start:
                continue
            before = state_of(snapshot["data"][activity.key])
            after = before.model_copy(deep=True)
            after.start_at = at
            after.title = variant.content.get("title", before.title)
            if variant.key == "skip":
                after.status = "skipped"
            else:
                after.estimated_duration_minutes = variant.minutes
                after.end_at = at + timedelta(minutes=variant.minutes)
                if activity.kind == "workout":
                    after.workout_content = (
                        fitness.PlannedWorkoutContent.model_validate(
                            variant.content["content"]
                        )
                    )
                else:
                    after.meal_content = MealContent.model_validate(
                        variant.content["content"]
                    )
                    for name, alias in [
                        ("total_calories_kcal", "totalCaloriesKcal"),
                        ("total_protein_g", "totalProteinG"),
                        ("total_carbs_g", "totalCarbsG"),
                        ("total_fat_g", "totalFatG"),
                    ]:
                        if alias in variant.content.get("totals", {}):
                            setattr(after, name, variant.content["totals"][alias])
                    after.estimated_cost_vnd = (
                        float(variant.content["cost"])
                        if variant.content.get("cost") is not None
                        else None
                    )
            row = snapshot["data"][activity.key]
            uri = f"/api/v1/{'workout-sessions' if activity.kind == 'workout' else 'planned-meals'}/{row['id']}"
            actions.append(
                Change(
                    kind=activity.kind,
                    resource_id=UUID(row["id"]),
                    resource_uri=uri,
                    version=row["version"],
                    variant=variant.key,
                    template_id=variant.content.get("templateId"),
                    before=before,
                    after=after,
                )
            )
        options.append(
            Option(
                id=uuid4(),
                title=f"Điều chỉnh {len(actions)} hoạt động dự kiến",
                goal_penalty=candidate["goalPenalty"],
                changed_blocks=candidate["changedBlocks"],
                shift_minutes=candidate["shiftMinutes"],
                actions=actions,
                warnings=snapshot["warnings"],
            )
        )
    return options


@router.post(
    "/rescue-proposals",
    response_model=RescueOut,
    status_code=201,
    responses={200: {"model": RescueOut}},
)
def create_rescue(
    body: RescueInput, request: Request, response: Response, user: Current
):
    stamp = now()
    # Auth's DB dependency remains a plain read. This separate transaction owns
    # the context lock and releases it before the bounded pure algorithm runs.
    with request.app.state.sessions.begin() as db:
        snapshot = read_snapshot(db, user, body, stamp)

    def neutral(status, reason, attempts=0):
        response.status_code = 200
        return RescueOut(
            status=status,
            reason=reason,
            proposal=None,
            placements_tried=attempts,
            missing_context=snapshot["missing"],
        )

    if snapshot["missing"]:
        return neutral(
            "needs_context",
            "Cần bổ sung giờ rảnh, giờ kết thúc buổi đang tập hoặc xếp công việc có deadline trước khi Rescue.",
        )
    if snapshot["empty"]:
        return neutral(
            "no_solution",
            "Không còn biến thể đáp ứng các giới hạn đã cho; không tự nới điều kiện.",
        )
    candidates, attempts = repair.solve(
        snapshot["activities"], snapshot["windows"], snapshot["fixed"], body.mode
    )
    if not candidates:
        return neutral(
            "no_solution",
            "Chưa tìm được phương án trong tập biến thể và tối đa 54 lượt xếp. Không chứng minh vô nghiệm.",
            attempts,
        )
    if candidates[0]["changedBlocks"] == 0:
        return neutral(
            "no_changes",
            "Các mục đã nằm trong giờ rảnh và không trùng lịch; không cần thay đổi.",
            attempts,
        )
    options = build_options(snapshot, candidates)
    with request.app.state.sessions.begin() as db:
        context = lock_context(db, user.id)
        if context.revision != snapshot["revision"]:
            raise Problem(409, "Ngữ cảnh đã đổi trong lúc tìm phương án. Hãy tạo lại.")
        expiry = min(
            stamp + timedelta(minutes=15), *(a.start for a in snapshot["activities"])
        )
        row = RescueProposal(
            user_id=user.id,
            status="draft",
            context_revision=context.revision,
            expires_at=expiry,
            request_body=body.model_dump(mode="json", by_alias=True),
            context_snapshot={
                "startAt": stamp.isoformat(),
                "endAt": snapshot["end"].isoformat(),
                "templates": snapshot["templates"],
            },
            options=[o.model_dump(mode="json", by_alias=True) for o in options],
            result=None,
        )
        db.add(row)
        db.flush()
        result = proposal_output(row)
        etag(response, row)
        response.headers["Location"] = f"/api/v1/rescue-proposals/{row.id}"
    return RescueOut(
        status="ready",
        reason="Xem đánh đổi và chọn một phương án. Chưa có lịch hay kết quả thực tế nào bị đổi.",
        proposal=result,
        placements_tried=attempts,
        missing_context=[],
    )


@router.get("/rescue-proposals/{id}", response_model=ProposalOut)
def get_rescue(id: UUID, db: DB, user: Current, response: Response):
    row = owned(db, RescueProposal, id, user.id)
    etag(response, row)
    return proposal_output(row)


def verify_option(db, user, row, option, stamp):
    body = RescueInput.model_validate(row.request_body)
    start = datetime.fromisoformat(row.context_snapshot["startAt"])
    end = datetime.fromisoformat(row.context_snapshot["endAt"])
    changed = {f"{a.kind}:{a.resource_id}" for a in option.actions}
    fixed = [
        (b.start_at, b.end_at)
        for b in schedules(db, user.id, start, end)
        if b.block_id not in changed
    ]
    windows = repair.merge_windows(
        [
            (max(stamp, aware(w.start_at)), aware(w.end_at))
            for w in body.availability
            if w.end_at > stamp
        ]
    )
    intervals = list(fixed)
    for a in option.actions:
        old = a.before
        after = a.after
        if (
            old.start_at <= stamp
            or after.status != "skipped"
            and after.start_at <= stamp
        ):
            raise Problem(409, "Khung giờ đã bắt đầu. Hãy tạo phương án mới.")
        if after.status != "skipped":
            interval = (after.start_at, after.end_at)
            if not start <= interval[0] < interval[1] <= end or not repair.inside(
                interval, windows
            ):
                raise Problem(409, "Khung giờ không còn nằm trong giới hạn xác nhận.")
            if after.end_at - after.start_at != timedelta(
                minutes=after.estimated_duration_minutes
            ):
                raise Problem(422, "Thời lượng phương án không hợp lệ.")
            if any(repair.overlaps(interval, b) for b in intervals):
                raise Problem(409, "Phương án không còn phù hợp lịch hiện tại.")
            intervals.append(interval)
    if any(repair.overlaps(a, b) for i, a in enumerate(fixed) for b in fixed[i + 1 :]):
        raise Problem(409, "Lịch cố định có xung đột. Cần xử lý thủ công.")


@router.post("/rescue-proposals/{id}:apply", response_model=ApplyOut)
def apply_rescue(
    id: UUID,
    body: ApplyInput,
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
            400, "Cần Idempotency-Key 1–128 ký tự ASCII không có khoảng trắng."
        )
    if if_match is None:
        raise Problem(428, "Cần If-Match.")
    scope = f"POST /api/v1/rescue-proposals/{id}:apply"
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
    row = owned(db, RescueProposal, id, user.id, True)
    if replay:
        if replay.fingerprint != fingerprint:
            raise Problem(422, "Key đã dùng với option hoặc If-Match khác.")
        response.headers["ETag"] = replay.response_etag
        return ApplyOut.model_validate(replay.response_body)
    check_version(row, if_match)
    if (
        row.status != "draft"
        or row.context_revision != context.revision
        or row.expires_at <= now()
    ):
        raise Problem(
            409, "Phương án đã hết hạn, được xử lý hoặc ngữ cảnh đã đổi. Hãy tạo lại."
        )
    option = next(
        (
            Option.model_validate(o)
            for o in row.options
            if o["id"] == str(body.option_id)
        ),
        None,
    )
    if option is None:
        raise Problem(422, "optionId không thuộc phương án này.")
    verify_option(db, user, row, option, now())
    resources = []
    for action in option.actions:
        if action.kind == "workout":
            resource = fitness.apply_rescue(
                db, user.id, action.resource_id, action.version, action.after
            )
        else:
            template = (
                row.context_snapshot["templates"].get(str(action.template_id))
                if action.template_id
                else None
            )
            resource = nutrition.apply_rescue(
                db, user.id, action.resource_id, action.version, action.after, template
            )
        resources.append(
            AppliedResource(resource_uri=action.resource_uri, version=resource.version)
        )
    bump_context(context)
    row.status = "applied"
    touch(row)
    result = ApplyOut(
        proposal_id=row.id,
        status="applied",
        option_id=option.id,
        changed_count=len(resources),
        resources=resources,
        updated_at=row.updated_at,
    )
    row.result = result.model_dump(mode="json", by_alias=True)
    tag = f'"{row.version}"'
    db.add(
        IdempotencyRecord(
            user_id=user.id,
            scope=scope,
            key=idempotency_key,
            fingerprint=fingerprint,
            response_body=row.result,
            response_etag=tag,
            expires_at=now() + timedelta(hours=24),
        )
    )
    db.flush()
    etag(response, row)
    return result


@router.post("/rescue-proposals/{id}:reject", response_model=ProposalOut)
def reject_rescue(
    id: UUID,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    lock_context(db, user.id)
    row = owned(db, RescueProposal, id, user.id, True)
    check_version(row, if_match)
    if row.status != "draft":
        raise Problem(409, "Phương án không còn ở bản nháp.")
    row.status = "rejected"
    touch(row)
    db.flush()
    etag(response, row)
    return proposal_output(row)
