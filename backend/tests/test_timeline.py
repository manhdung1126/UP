import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Event as ThreadEvent
from uuid import UUID, uuid4

import pytest
from app.common import lock_context
from app.models import (
    Event,
    MealLog,
    PlannedMeal,
    PlanningContext,
    WorkoutSession,
    WorkoutSet,
)
from app.scheduling import ScheduleBlock, conflict_groups
from app.timeline import local_range
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

PARAMS = {"fromDate": "2026-12-14", "toDate": "2026-12-15"}
START = datetime(2026, 12, 14, tzinfo=UTC)


def test_packaged_timezone_fallback_without_system_database():
    original_path = zoneinfo.TZPATH
    try:
        zoneinfo.reset_tzpath(())
        zoneinfo.ZoneInfo.clear_cache()
        start, end = local_range(date(2026, 12, 14), date(2026, 12, 15), "Asia/Saigon")
        assert (start, end) == local_range(
            date(2026, 12, 14), date(2026, 12, 15), "Asia/Ho_Chi_Minh"
        )
        assert start == datetime(2026, 12, 13, 17, tzinfo=UTC)
        start, end = local_range(date(2026, 3, 8), date(2026, 3, 9), "US/Eastern")
        assert end - start == timedelta(hours=23)
    finally:
        zoneinfo.reset_tzpath(original_path)
        zoneinfo.ZoneInfo.clear_cache()


def owner(client, auth):
    return UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])


def read(client, auth, **params):
    return client.get("/api/v1/timeline", headers=auth, params={**PARAMS, **params})


def block(title, hour, minutes=60, kind="event", **extra):
    return ScheduleBlock(
        kind,
        uuid4(),
        title,
        START + timedelta(hours=hour),
        START + timedelta(hours=hour, minutes=minutes),
        "fixed",
        **extra,
    )


def test_half_open_conflicts_are_connected_groups_not_quadratic_pairs():
    a, b, c, adjacent = (
        block("A", 1, 90),
        block("B", 2, 90),
        block("C", 3, 60),
        block("D", 4),
    )
    groups = conflict_groups([adjacent, c, a, b])
    assert len(groups) == 1
    assert groups[0]["blockIds"] == [a.block_id, b.block_id, c.block_id]
    assert groups[0]["startAt"] == a.start_at and groups[0]["endAt"] == c.end_at
    dense = [block(str(n), 1) for n in range(500)]
    assert len(conflict_groups(dense)) == 1
    assert len(conflict_groups(dense)[0]["blockIds"]) == 500
    assert conflict_groups([block("A", 1), block("B", 2)]) == []


def test_composes_domains_owner_boundaries_ongoing_and_no_actuals(client, auth, db):
    user_id = owner(client, auth)
    # Window is [13 Dec 17Z,14 Dec 17Z) in the default user timezone.
    shared = {"user_id": user_id}
    a = Event(
        **shared,
        title="Study",
        start_at=START,
        end_at=START + timedelta(hours=1),
        category="study",
    )
    b = WorkoutSession(
        **shared,
        title="Planned",
        status="planned",
        scheduled_at=START,
        estimated_duration_minutes=45,
        source="week-plan",
        planned_content={"exercises": []},
    )
    meal = PlannedMeal(
        **shared,
        title="Meal",
        scheduled_at=START + timedelta(minutes=30),
        estimated_duration_minutes=30,
        snapshot={},
    )
    outside = Event(
        **shared,
        title="Ends at boundary",
        start_at=START - timedelta(hours=9),
        end_at=START - timedelta(hours=7),
    )
    outside2 = Event(
        **shared,
        title="Starts at boundary",
        start_at=START + timedelta(hours=17),
        end_at=START + timedelta(hours=18),
    )
    spanning = Event(
        **shared,
        title="Cross midnight",
        start_at=START - timedelta(hours=8),
        end_at=START - timedelta(hours=6),
    )
    completed = WorkoutSession(
        **shared,
        title="Actual completed",
        status="completed",
        started_at=START,
        ended_at=START + timedelta(hours=1),
    )
    skipped = PlannedMeal(
        **shared,
        title="Skipped",
        status="skipped",
        scheduled_at=START,
        estimated_duration_minutes=30,
        snapshot={},
    )
    db.add_all([a, b, meal, outside, outside2, spanning, completed, skipped])
    db.commit()
    revision = db.get(PlanningContext, user_id).revision
    response = read(client, auth)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["timezone"] == "Asia/Ho_Chi_Minh"
    assert {b["title"] for b in body["blocks"]} == {
        "Study",
        "Planned",
        "Meal",
        "Cross midnight",
    }
    assert body["blocks"][0]["startAt"] == "2026-12-13T16:00:00Z"  # not clipped
    assert len(body["conflicts"]) == 1
    assert body["conflicts"][0]["certainty"] == "confirmed"
    assert {b["flexibility"] for b in body["blocks"]} == {
        "fixed",
        "requires-confirmation",
    }
    assert body["coverage"]["missingContext"] == ["availability", "nutritionProfile"]
    assert body["contextRevision"] == revision
    assert read(client, auth).json() == body
    db.expire_all()
    assert db.get(PlanningContext, user_id).revision == revision
    assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 0
    assert db.scalar(select(func.count()).select_from(MealLog)) == 0
    for item in body["blocks"]:
        assert item["category"] == ("study" if item["title"] == "Study" else None)
        assert item["resourceUri"].startswith("/api/v1/")
        assert not {"note", "snapshot", "plannedContent", "userId"}.intersection(item)
    # A second user's real schedule cannot leak into this response.
    credentials = {
        "email": f"{uuid4()}@example.test",
        "password": "secure-other-password",
        "displayName": "B",
    }
    client.post("/api/v1/auth/register", json=credentials)
    pair = client.post(
        "/api/v1/auth/login", json={k: credentials[k] for k in ("email", "password")}
    ).json()
    other = {"Authorization": "Bearer " + pair["accessToken"]}
    assert read(client, other).json()["blocks"] == []
    assert read(client, auth).json() == body


def test_unknown_workout_end_is_potential_and_profile_coverage_is_explicit(
    client, auth, db
):
    user_id = owner(client, auth)
    db.add(
        WorkoutSession(
            user_id=user_id, title="Ongoing", started_at=START - timedelta(days=1)
        )
    )
    db.add(
        Event(
            user_id=user_id,
            title="Evening",
            start_at=START + timedelta(hours=10),
            end_at=START + timedelta(hours=11),
        )
    )
    db.commit()
    body = read(client, auth).json()
    ongoing = next(b for b in body["blocks"] if b["kind"] == "workout")
    assert ongoing["endAt"] == body["endAt"] and ongoing["endEstimated"]
    assert body["conflicts"][0]["certainty"] == "potential"
    assert "workoutEnd" in body["coverage"]["missingContext"]
    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
    }
    assert (
        client.put("/api/v1/nutrition-profile", json=profile, headers=auth).status_code
        == 200
    )
    coverage = read(client, auth).json()["coverage"]
    assert (
        coverage["nutritionProfileKnown"]
        and "nutritionProfile" not in coverage["missingContext"]
    )


@pytest.mark.parametrize(
    "params",
    [
        {"fromDate": "bad"},
        {"toDate": "2026-12-14"},
        {"toDate": "2026-12-13"},
        {"toDate": "2026-12-22"},
        {"timezone": "Missing/Zone"},
        {"timezone": "../UTC"},
        {"timezone": ""},
        {"timezone": "x" * 81},
        {"fromDate": "2011-12-30", "toDate": "2011-12-31", "timezone": "Pacific/Apia"},
    ],
)
def test_invalid_range_and_timezone_use_problem_details(client, auth, params):
    response = read(client, auth, **params)
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    "start,end,hours",
    [
        ("2026-03-08", "2026-03-09", 23),
        ("2026-11-01", "2026-11-02", 25),
        ("2026-10-29", "2026-11-05", 169),
    ],
)
def test_range_means_local_days_across_dst(client, auth, start, end, hours):
    response = read(
        client, auth, fromDate=start, toDate=end, timezone="America/New_York"
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert (
        datetime.fromisoformat(data["endAt"]) - datetime.fromisoformat(data["startAt"])
    ).total_seconds() == hours * 3600


def test_authentication_and_combined_limit_no_silent_truncation(client, auth, db):
    assert read(client, {}).status_code == 401
    assert client.get("/api/v1/timeline", headers=auth).status_code == 422
    user_id = owner(client, auth)
    db.add_all(
        [
            Event(
                user_id=user_id,
                title=f"Event {i}",
                start_at=START,
                end_at=START + timedelta(hours=1),
            )
            for i in range(499)
        ]
    )
    db.add(
        PlannedMeal(
            user_id=user_id,
            title="Meal",
            scheduled_at=START,
            estimated_duration_minutes=30,
            snapshot={},
        )
    )
    db.commit()
    response = read(client, auth)
    assert response.status_code == 200, response.text
    assert len(response.json()["blocks"]) == 500
    assert len(response.json()["conflicts"]) == 1
    db.add(
        WorkoutSession(
            user_id=user_id,
            title="One too many",
            status="planned",
            scheduled_at=START,
            estimated_duration_minutes=30,
        )
    )
    db.commit()
    response = read(client, auth)
    assert response.status_code == 422 and "500" in response.json()["detail"]


def test_query_count_constant_as_schedule_grows(client, auth, db, engine):
    user_id = owner(client, auth)
    statements = []

    def count(connection, cursor, statement, parameters, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine.__class__, "before_cursor_execute", count)
    try:
        # client has its own engine; listen on the class to cover its connection.
        read(client, auth).raise_for_status()
        before = len(statements)
        db.add_all(
            [
                Event(
                    user_id=user_id,
                    title=str(i),
                    start_at=START,
                    end_at=START + timedelta(hours=1),
                )
                for i in range(30)
            ]
        )
        db.commit()
        statements.clear()
        read(client, auth).raise_for_status()
        assert (
            len(statements) == before == 7
        )  # user + token revocation, lock, three domains, profile
        for sql in statements:
            if any(
                f"FROM {table}" in sql
                for table in ["events", "workout_sessions", "planned_meals"]
            ):
                assert "LIMIT" in sql
                assert not any(
                    field in sql for field in [".planned_content", ".snapshot", ".note"]
                )
    finally:
        event.remove(engine.__class__, "before_cursor_execute", count)


def test_snapshot_waits_for_domain_writer_without_bumping_revision(
    client, auth, engine
):
    user_id = owner(client, auth)
    entered = ThreadEvent()

    def before_query(connection, cursor, statement, parameters, context, many):
        if "planning_contexts" in statement and "FOR UPDATE" in statement:
            entered.set()

    def fetch():
        return read(client, auth)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with Session(engine) as writer, writer.begin():
            context = lock_context(writer, user_id)
            writer.add(
                Event(
                    user_id=user_id,
                    title="Committed together",
                    start_at=START,
                    end_at=START + timedelta(hours=1),
                )
            )
            context.revision += 1
            event.listen(engine.__class__, "before_cursor_execute", before_query)
            try:
                future = pool.submit(fetch)
                assert entered.wait(3)
                assert (
                    not future.done()
                )  # reader is blocked by the uncommitted context writer
            finally:
                event.remove(engine.__class__, "before_cursor_execute", before_query)
            # Commit releases the context lock before the reader queries the domains.
        response = future.result(timeout=5)
    assert response.status_code == 200
    assert response.json()["contextRevision"] == 1
    assert [b["title"] for b in response.json()["blocks"]] == ["Committed together"]
