"""Read-only composition of domain schedules under one consistent user lock."""

from datetime import UTC, date, datetime, time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from pydantic import Field

from . import fitness, nutrition, planner, week_schedule
from .common import DB, APIModel, Problem, lock_context
from .identity import Current
from .scheduling import conflict_groups

router = APIRouter(tags=["timeline"])
MAX_BLOCKS = 500


class TimelineBlock(APIModel):
    block_id: str
    kind: Literal["event", "workout", "meal"]
    resource_id: UUID
    resource_uri: str
    title: str
    start_at: datetime
    end_at: datetime
    flexibility: Literal["fixed", "requires-confirmation"]
    end_estimated: bool
    category: str | None = None
    replaceable: bool = False


class TimelineConflict(APIModel):
    block_ids: list[str]
    start_at: datetime
    end_at: datetime
    certainty: Literal["confirmed", "potential"]


class TimelineCoverage(APIModel):
    availability_known: bool
    nutrition_profile_known: bool
    missing_context: list[Literal["availability", "nutritionProfile", "workoutEnd"]]


class TimelineOut(APIModel):
    from_date: date
    to_date: date
    timezone: str
    start_at: datetime
    end_at: datetime
    context_revision: int = Field(ge=0)
    blocks: list[TimelineBlock] = Field(max_length=MAX_BLOCKS)
    conflicts: list[TimelineConflict]
    coverage: TimelineCoverage


def local_range(from_date, to_date, timezone):
    if not 1 <= (to_date - from_date).days <= 7:
        raise Problem(
            422, "Khoảng lịch cần từ 1 đến 7 ngày địa phương, toDate không bao gồm."
        )
    try:
        zone = ZoneInfo(timezone)
        start = datetime.combine(from_date, time.min, zone).astimezone(UTC)
        end = datetime.combine(to_date, time.min, zone).astimezone(UTC)
    except (ZoneInfoNotFoundError, ValueError, OverflowError):
        raise Problem(422, "Múi giờ IANA hoặc khoảng ngày không hợp lệ.") from None
    if start >= end:
        raise Problem(422, "Khoảng ngày không có thời gian thực trong múi giờ này.")
    return start, end


@router.get("/timeline", response_model=TimelineOut)
def get_timeline(
    db: DB,
    user: Current,
    from_date: Annotated[date, Query(alias="fromDate")],
    to_date: Annotated[date, Query(alias="toDate")],
    timezone: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
):
    timezone = timezone if timezone is not None else user.timezone
    start, end = local_range(from_date, to_date, timezone)
    context = lock_context(db, user.id)
    blocks = []
    for domain in (planner, fitness, nutrition):
        blocks.extend(
            domain.schedule_blocks(
                db, user.id, start, end, MAX_BLOCKS + 1 - len(blocks)
            )
        )
        if len(blocks) > MAX_BLOCKS:
            raise Problem(422, "Lịch vượt 500 khối. Hãy chọn khoảng ngày ngắn hơn.")
    blocks.sort(key=lambda b: (b.start_at, b.end_at, b.block_id))
    replaceable = set()
    if (
        blocks
        and timezone == user.timezone
        and from_date.weekday() == 0
        and (to_date - from_date).days == 7
    ):
        replaceable = week_schedule.replaceable_ids(db, user, from_date)
    profile_known = nutrition.has_planning_profile(db, user.id)
    missing = ["availability"]
    if not profile_known:
        missing.append("nutritionProfile")
    if any(b.end_estimated for b in blocks):
        missing.append("workoutEnd")
    return {
        "fromDate": from_date,
        "toDate": to_date,
        "timezone": timezone,
        "startAt": start,
        "endAt": end,
        "contextRevision": context.revision,
        "blocks": [
            {
                "blockId": b.block_id,
                "kind": b.kind,
                "resourceId": b.resource_id,
                "resourceUri": b.resource_uri,
                "title": b.title,
                "startAt": b.start_at,
                "endAt": b.end_at,
                "flexibility": b.flexibility,
                "endEstimated": b.end_estimated,
                "category": b.category,
                "replaceable": b.block_id in replaceable,
            }
            for b in blocks
        ],
        "conflicts": conflict_groups(blocks),
        "coverage": {
            "availabilityKnown": False,
            "nutritionProfileKnown": profile_known,
            "missingContext": missing,
        },
    }
