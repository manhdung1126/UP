from datetime import UTC, datetime
from uuid import UUID

from app.models import Event, PlannedMeal, Task, WorkoutSession
from test_reusable import other_auth


def test_delete_week_is_scoped_versioned_and_preserves_history(client, auth, db):
    uid = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    task = Task(user_id=uid, title="Việc tuần này", estimate_minutes=60)
    db.add(task)
    db.flush()
    at = datetime(2026, 12, 21, 0, tzinfo=UTC)
    end = datetime(2026, 12, 21, 1, tzinfo=UTC)
    event = Event(
        user_id=uid, title="Học sáng", start_at=at, end_at=end, task_id=task.id
    )
    outside = Event(
        user_id=uid,
        title="Tuần sau",
        start_at=datetime(2026, 12, 28, tzinfo=UTC),
        end_at=datetime(2026, 12, 28, 1, tzinfo=UTC),
    )
    completed = WorkoutSession(
        user_id=uid, title="Đã chạy", status="completed", started_at=at, ended_at=end
    )
    planned = WorkoutSession(
        user_id=uid,
        title="Chạy tiếp",
        status="planned",
        scheduled_at=at,
        estimated_duration_minutes=30,
    )
    meal = PlannedMeal(
        user_id=uid,
        title="Bữa cũ từ mẫu",
        scheduled_at=at,
        estimated_duration_minutes=30,
        snapshot={},
    )
    db.add_all([event, outside, completed, planned, meal])
    db.commit()
    planned_id, meal_id = planned.id, meal.id
    url = "/api/v1/week-schedules/2026-12-21"
    preview = client.get(url, headers=auth)
    assert preview.status_code == 200
    assert preview.json() == {
        "weekStart": "2026-12-21",
        "events": 1,
        "workouts": 1,
        "meals": 1,
        "total": 3,
    }
    assert client.delete(url, headers=auth).status_code == 428
    assert client.delete(url, headers={**auth, "If-Match": '"999"'}).status_code == 412
    other = other_auth(client)
    assert client.get(url, headers=other).json()["total"] == 0
    deleted = client.delete(url, headers={**auth, "If-Match": preview.headers["etag"]})
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["total"] == 3
    db.expire_all()
    assert db.get(Event, event.id).deleted_at
    assert db.get(Task, task.id).deleted_at
    assert db.get(Event, outside.id).deleted_at is None
    assert db.get(WorkoutSession, completed.id).status == "completed"
    assert db.get(WorkoutSession, planned_id) is None
    assert db.get(PlannedMeal, meal_id) is None
    assert client.get(url, headers=auth).json()["total"] == 0
    assert (
        client.delete(
            url, headers={**auth, "If-Match": preview.headers["etag"]}
        ).status_code
        == 412
    )


def test_delete_week_rejects_non_monday_and_revokes_stale_preview(client, auth):
    assert (
        client.get("/api/v1/week-schedules/2026-12-22", headers=auth).status_code == 422
    )
    url = "/api/v1/week-schedules/2026-12-21"
    before = client.get(url, headers=auth)
    event = client.post(
        "/api/v1/events",
        headers=auth,
        json={
            "title": "Mới thêm",
            "startAt": "2026-12-21T01:00:00Z",
            "endAt": "2026-12-21T02:00:00Z",
        },
    )
    assert event.status_code == 201
    assert (
        client.delete(
            url, headers={**auth, "If-Match": before.headers["etag"]}
        ).status_code
        == 412
    )
    assert client.get(event.headers["location"], headers=auth).status_code == 200
