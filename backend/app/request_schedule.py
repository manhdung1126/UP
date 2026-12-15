"""Recognize only complete, unambiguous requests for the local scheduler."""

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from . import plans
from .common import Problem, aware
from .fitness import RUN_ID
from .scheduling import calendar_gaps
from .weekly_defaults import STUDY_SHIFTS


@dataclass
class Schedule:
    classes: list[plans.TaskProposal]
    count: int = 0
    preferred_time: time | None = None
    rest_sunday: bool = False
    run_minutes: int | None = None
    period: tuple[int, int] = (6, 21)

    def verify(self, items, zone):
        classes = [(i.start_at, i.end_at) for i in items if i.kind == "task"]
        workouts = [i for i in items if i.kind == "workout"]
        if (
            len(items) != len(self.classes) + self.count
            or sorted(classes) != sorted((i.start_at, i.end_at) for i in self.classes)
            or len(workouts) != self.count
            or len({i.day_date for i in workouts}) != self.count
            or any(
                (
                    self.preferred_time is not None
                    and i.start_at.astimezone(zone).time() != self.preferred_time
                )
                or (self.rest_sunday and i.day_date.weekday() == 6)
                for i in workouts
            )
        ):
            raise Problem(422, "Hãy giữ đúng ngày, ca học, giờ tập và số buổi yêu cầu.")
        if self.run_minutes:
            for i in workouts:
                local = i.start_at.astimezone(zone)
                if (
                    i.payload.estimated_duration_minutes != self.run_minutes
                    or [e.exercise_id for e in i.payload.exercises] != [RUN_ID]
                    or (
                        not self.preferred_time
                        and (
                            local.hour < self.period[0]
                            or i.end_at
                            > datetime.combine(local.date(), time(self.period[1]), zone)
                        )
                    )
                ):
                    raise Problem(
                        422, "Giữ đúng giờ và thời lượng chạy bộ. Không thêm bài gym."
                    )

    def runs(self, db, user, body):
        zone = ZoneInfo(user.timezone)
        busy = plans.busy_windows(db, user, body.week_start, body.goals.busy_slots)
        busy.extend(
            {"startAt": i.start_at.isoformat(), "endAt": i.end_at.isoformat()}
            for i in self.classes
        )
        gaps = calendar_gaps(busy, body.week_start, user.timezone)
        duration = timedelta(minutes=self.run_minutes)
        slots = {}
        for offset, entry in enumerate(gaps):
            if self.rest_sunday and offset == 6:
                continue
            day = body.week_start + timedelta(days=offset)

            def at(t, day=day):
                return aware(datetime.combine(day, t, zone))

            options = []
            for window in entry["windows"]:
                left, right = (
                    datetime.fromisoformat(window[k]) for k in ("startAt", "endAt")
                )
                if self.preferred_time:
                    start = at(self.preferred_time)
                    if left <= start and start + duration <= right:
                        options.append((0, start))
                else:
                    left = max(left, at(time(self.period[0])))
                    right = min(right, at(time(self.period[1])))
                    for preferred in (time(6, 30), time(17, 30)):
                        start = min(max(left, at(preferred)), right - duration)
                        if start >= left:
                            options.append((abs(start - at(preferred)), start))
            if options:
                slots[offset] = min(options)[1]
        if len(slots) < self.count:
            raise Problem(
                422,
                f"Chỉ tìm được {len(slots)}/{self.count} ngày trống để chạy. Hãy đổi giờ hoặc chọn tuần khác.",
            )
        selected = []
        for index in range(self.count):
            target = index * (6 if self.rest_sunday else 7) // self.count
            offset = min(slots, key=lambda d: (abs(d - target), d))
            start = slots.pop(offset)
            selected.append(
                plans.WorkoutProposal(
                    kind="workout",
                    title="Chạy bộ",
                    day_date=body.week_start + timedelta(days=offset),
                    start_at=start,
                    end_at=start + duration,
                    payload=plans.WorkoutPayload(
                        estimated_duration_minutes=self.run_minutes,
                        exercises=[{"exerciseId": RUN_ID, "sets": 1, "reps": 1}],
                    ),
                )
            )
        return [*self.classes, *selected]

    def build(self, db, user, body, candidate):
        items = list(self.classes)
        plans.validate_items(db, user, candidate, items)
        if not self.count:
            return items
        if self.run_minutes:
            return self.runs(db, user, body)
        # Space sessions across the week first, then try other days at the same time.
        weekdays = 6 if self.rest_sunday else 7
        preferred = [i * weekdays // self.count for i in range(self.count)]
        for offset in dict.fromkeys([*preferred, *range(weekdays)]):
            day = body.week_start + timedelta(days=offset)
            at = aware(
                datetime.combine(day, self.preferred_time, ZoneInfo(user.timezone))
            )
            title, payload = plans.weekly_workout(
                db, user, body, len(items) - len(self.classes)
            )
            workout = plans.WorkoutProposal(
                kind="workout",
                day_date=day,
                title=title,
                payload=payload,
                start_at=at,
                end_at=at + timedelta(minutes=payload.estimated_duration_minutes),
            )
            try:
                plans.validate_items(db, user, candidate, [*items, workout])
            except Problem as error:
                if error.status != 422:
                    raise
                continue
            items.append(workout)
            if len(items) == len(self.classes) + self.count:
                return items
        raise Problem(
            422, "Không đủ ngày trống vào giờ tập này. Hãy đổi giờ hoặc giảm số buổi."
        )


def parse_schedule(text, body, zone):
    text = re.sub(
        r"^(?:(?:sắp(?: xếp)?|thêm|xếp|lên lịch|cho tôi|giúp tôi|cho mình|giúp mình)\s+)+",
        "",
        text.strip().rstrip(".!?"),
        flags=re.IGNORECASE,
    )
    schedule = Schedule([])
    for clause in re.split(
        r"[\n;.]+|,\s*(?=học |tập |gym |để |nghỉ |chạy |(?:[1-7]|hai) buổi )",
        text,
        flags=re.IGNORECASE,
    ):
        clause = clause.strip()
        if re.fullmatch(
            r"(?:để chủ nhật nghỉ ngơi|nghỉ chủ nhật)", clause, re.IGNORECASE
        ):
            schedule.rest_sunday = True
            continue
        run = re.fullmatch(
            r"(?:(?P<a>[1-7]|hai) buổi (?:tập )?chạy(?: bộ)?|chạy(?: bộ)? (?P<b>[1-7]|hai) buổi)"
            r"(?: (?:vào )?(?:buổi )?(?P<period>sáng|chiều|tối))?"
            r"(?: (?:lúc )?(?P<hour>[01]?\d|2[0-3])(?:h|:)(?P<minute>[0-5]\d)?)?"
            r"(?:,? (?:mỗi buổi )?(?P<duration>\d{1,3}) phút)?(?: vào lịch)?(?: (?:trong |vào )?tuần (?:này|sau))?",
            clause.casefold(),
        )
        if run and not schedule.count:
            count = run["a"] or run["b"]
            schedule.count = 2 if count == "hai" else int(count)
            schedule.run_minutes = int(run["duration"] or 30)
            if not 1 <= schedule.run_minutes <= 240:
                raise Problem(422, "Chọn thời lượng chạy từ 1 đến 240 phút.")
            if run["hour"]:
                schedule.preferred_time = time(
                    int(run["hour"]), int(run["minute"] or 0)
                )
            if run["period"]:
                schedule.period = {"sáng": (6, 12), "chiều": (13, 18), "tối": (18, 21)}[
                    run["period"]
                ]
            continue
        gym = re.fullmatch(
            r"(?:tập )?gym ([1-7]) buổi (?:lúc )?([01]?\d|2[0-3])(?:h|:)([0-5]\d)?",
            clause,
            re.IGNORECASE,
        )
        if gym and not schedule.count:
            schedule.count = int(gym[1])
            schedule.preferred_time = time(int(gym[2]), int(gym[3] or 0))
            continue
        lesson = re.fullmatch(
            r"học ([^,]{1,100}?) (?:thứ |t)([2-7]) ca ?([1-4])(?:,? phòng ([\w-]{1,30}))?",
            clause,
            re.IGNORECASE,
        )
        if not lesson:
            return None
        day = body.week_start + timedelta(days=int(lesson[2]) - 2)
        start, end = [
            aware(datetime.combine(day, time.fromisoformat(t), zone))
            for t in STUDY_SHIFTS["ca " + lesson[3]]
        ]
        title = "Học " + lesson[1] + (" · Phòng " + lesson[4] if lesson[4] else "")
        schedule.classes.append(
            plans.TaskProposal(
                kind="task",
                day_date=day,
                title=title,
                start_at=start,
                end_at=end,
                payload=plans.TaskPayload(
                    priority="high",
                    estimate_minutes=int((end - start).total_seconds() / 60),
                ),
            )
        )
    if schedule.count > body.goals.workout_days_per_week:
        raise Problem(422, "Tăng số buổi tập trong Thiết lập tuần để khớp với yêu cầu.")
    return schedule if schedule.classes or schedule.count else None
