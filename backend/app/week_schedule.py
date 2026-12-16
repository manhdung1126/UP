"""Preview and delete scheduled activities inside one account-local week."""

from datetime import date

from fastapi import APIRouter, Header, Response
from sqlalchemy import select

from .changes import record_change, snapshot
from .common import (
    DB,
    APIModel,
    Problem,
    bump_context,
    local_day_bounds,
    lock_context,
    touch,
)
from .identity import Current
from .models import Event, MealLog, PlannedMeal, Task, WorkoutSession, WorkoutSet, now

router = APIRouter(tags=["week-plans"])


class WeekScheduleOut(APIModel):
    week_start: date
    events: int
    workouts: int
    meals: int
    total: int


def entries(db, user, week_start):
    if week_start.weekday() != 0:
        raise Problem(422, "Chọn thứ Hai đầu tuần cần xóa.")
    start, end = local_day_bounds(user.timezone, week_start, days=7)
    events = list(
        db.scalars(
            select(Event).where(
                Event.user_id == user.id,
                Event.deleted_at.is_(None),
                Event.start_at >= start,
                Event.start_at < end,
            )
        )
    )
    workouts = list(
        db.scalars(
            select(WorkoutSession).where(
                WorkoutSession.user_id == user.id,
                WorkoutSession.status == "planned",
                WorkoutSession.scheduled_at >= start,
                WorkoutSession.scheduled_at < end,
            )
        )
    )
    # A planned meal with a linked actual log belongs to the user's history.
    meals = list(
        db.scalars(
            select(PlannedMeal).where(
                PlannedMeal.user_id == user.id,
                PlannedMeal.status == "planned",
                PlannedMeal.scheduled_at >= start,
                PlannedMeal.scheduled_at < end,
                ~select(MealLog.id)
                .where(MealLog.planned_meal_id == PlannedMeal.id)
                .exists(),
            )
        )
    )
    return events, workouts, meals


def replaceable_ids(db, user, week_start):
    return {
        f"{kind}:{entry.id}"
        for kind, group in zip(
            ("event", "workout", "meal"), entries(db, user, week_start), strict=True
        )
        for entry in group
    }


def result(week_start, groups):
    a, b, c = (len(items) for items in groups)
    return WeekScheduleOut(
        week_start=week_start, events=a, workouts=b, meals=c, total=a + b + c
    )


@router.get("/week-schedules/{week_start}", response_model=WeekScheduleOut)
def preview_week(week_start: date, db: DB, user: Current, response: Response):
    context = lock_context(db, user.id)
    response.headers["ETag"] = f'"{context.revision}"'
    return result(week_start, entries(db, user, week_start))


@router.delete("/week-schedules/{week_start}", response_model=WeekScheduleOut)
def delete_week(
    week_start: date,
    db: DB,
    user: Current,
    response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
):
    context = lock_context(db, user.id)
    if if_match is None:
        raise Problem(428, "Cần tải trước số mục sẽ xóa.")
    if if_match != f'"{context.revision}"':
        raise Problem(412, "Lịch đã thay đổi. Hãy xem lại các mục trước khi xóa.")
    groups = entries(db, user, week_start)
    output = result(week_start, groups)
    remove_entries(db, user, groups, keep_tasks=False)
    if output.total:
        bump_context(context)
    db.flush()
    response.headers["ETag"] = f'"{context.revision}"'
    return output


def remove_entries(db, user, groups, *, keep_tasks):
    """Caller holds the user context lock and commits the whole change."""
    for event in groups[0]:
        before = snapshot(event)
        event.deleted_at = now()
        touch(event)
        record_change(db, user.id, "event", event, before, snapshot(event))
    db.flush()
    for task_id in {e.task_id for e in groups[0] if e.task_id and not keep_tasks}:
        other_event = db.scalar(
            select(Event.id).where(
                Event.user_id == user.id,
                Event.task_id == task_id,
                Event.deleted_at.is_(None),
            )
        )
        task = db.get(Task, task_id)
        if (
            not other_event
            and task
            and task.user_id == user.id
            and task.status != "done"
            and not task.deleted_at
        ):
            before = snapshot(task)
            task.deleted_at = now()
            touch(task)
            record_change(db, user.id, "task", task, before, snapshot(task))
    for session in groups[1]:
        # No recorded workout data is removed by calendar cleanup.
        if db.scalar(
            select(WorkoutSet.id).where(WorkoutSet.session_id == session.id).limit(1)
        ):
            raise Problem(
                409,
                "Một buổi dự kiến có dữ liệu tập. Hãy kiểm tra buổi đó trước khi xóa tuần.",
            )
        db.delete(session)
    for meal in groups[2]:
        db.delete(meal)
    db.flush()
