from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from app.fitness import create_planned_session
from app.models import Exercise, PlanningContext, WorkoutSession, WorkoutSet
from app.seed import EXERCISE_ID, seed
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select


def credentials(client):
    body = {
        "email": f"{uuid4()}@example.test",
        "password": "correct-password-123",
        "displayName": "Người kiểm thử",
    }
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 201, response.text
    pair = client.post(
        "/api/v1/auth/login",
        json={"email": body["email"], "password": body["password"]},
    )
    assert pair.status_code == 200, pair.text
    return body, pair.json()


def start_session(client, auth, **extra):
    response = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Tập thân trên", "startedAt": "2026-12-07T11:00:00Z", **extra},
    )
    assert response.status_code == 201, response.text
    return response


def read_while_committing(client, path, auth, parent, write):
    """Commit a competing API write after the reader's parent SELECT runs."""
    engine = client.app.state.engine
    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = None

        def after_select(conn, cursor, statement, parameters, context, many):
            nonlocal writer
            compiled = getattr(context.compiled, "statement", None)
            columns = getattr(compiled, "column_descriptions", ())
            if writer is None and any(column["type"] is parent for column in columns):
                writer = pool.submit(write)
                writer.result(timeout=10)

        event.listen(engine, "after_cursor_execute", after_select)
        try:
            response = client.get(path, headers=auth)
        finally:
            event.remove(engine, "after_cursor_execute", after_select)
        assert writer is not None, "Reader did not select the parent"
        return response, writer.result()


def test_auth_refresh_replay_revokes_whole_family(client):
    _, pair = credentials(client)
    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refreshToken": pair["refreshToken"]}
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refreshToken"] != pair["refreshToken"]
    replay = client.post(
        "/api/v1/auth/refresh", json={"refreshToken": pair["refreshToken"]}
    )
    assert replay.status_code == 401
    assert replay.headers["content-type"].startswith("application/problem+json")
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refreshToken": refreshed.json()["refreshToken"]},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/users/me",
            headers={"Authorization": "Bearer " + refreshed.json()["accessToken"]},
        ).status_code
        == 401
    )


def test_auth_validation_and_duplicate_email(client):
    body, pair = credentials(client)
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": body["email"], "password": "wrong"}
        ).status_code
        == 401
    )
    assert client.get("/api/v1/users/me").status_code == 401
    assert (
        client.get(
            "/api/v1/users/me", headers={"Authorization": "Bearer junk"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/register", json={**body, "email": "wrong"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/register", json={**body, "password": "short"}
        ).status_code
        == 422
    )
    result = client.get(
        "/api/v1/users/me", headers={"Authorization": "Bearer " + pair["accessToken"]}
    )
    assert result.status_code == 200
    assert "passwordHash" not in result.text


def test_exercise_filter_seed_and_validation(client, auth, db):
    count = db.scalar(select(func.count()).select_from(Exercise))
    seed(db)
    db.commit()
    assert db.scalar(select(func.count()).select_from(Exercise)) == count
    result = client.get("/api/v1/exercises?q=Barbell&muscle=chest&size=2", headers=auth)
    assert result.status_code == 200
    assert len(result.json()["items"]) <= 2
    assert all("chest" in item["primaryMuscles"] for item in result.json()["items"])
    detail = client.get("/api/v1/exercises/" + str(EXERCISE_ID), headers=auth)
    assert detail.status_code == 200
    assert detail.json()["sourceId"] == "Barbell_Bench_Press_-_Medium_Grip"
    for query in ["size=101", "page=0", "sort=invalid"]:
        assert client.get("/api/v1/exercises?" + query, headers=auth).status_code == 422


def test_fitness_e2e_volume_preconditions_and_completed_guard(client, auth, db):
    created = start_session(client, auth)
    session = created.json()
    location = created.headers["location"]
    assert session["sets"] == [] and session["totalVolumeKg"] == 0
    body = {"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 50, "rpe": 7}
    assert client.post(location + "/sets", headers=auth, json=body).status_code == 428
    added = client.post(
        location + "/sets", headers={**auth, "If-Match": '"1"'}, json=body
    )
    assert added.status_code == 201, added.text
    assert added.headers["etag"] == '"2"'
    assert (
        client.post(
            location + "/sets", headers={**auth, "If-Match": '"1"'}, json=body
        ).status_code
        == 412
    )
    read = client.get(location, headers=auth)
    assert read.json()["totalVolumeKg"] == 500
    assert len(read.json()["sets"]) == 1
    ended = client.patch(
        location,
        headers={**auth, "If-Match": '"2"'},
        json={"endedAt": "2026-12-07T12:00:00Z"},
    )
    assert ended.status_code == 200
    assert ended.json()["status"] == "completed"
    assert (
        client.post(
            location + "/sets", headers={**auth, "If-Match": '"3"'}, json=body
        ).status_code
        == 409
    )
    assert (
        client.patch(
            location, headers={**auth, "If-Match": '"3"'}, json={"endedAt": None}
        ).status_code
        == 409
    )
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    assert db.get(PlanningContext, user_id).revision == 3


def test_workout_set_validation_does_not_write(client, auth, db):
    created = start_session(client, auth)
    location = created.headers["location"]
    valid = {"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 50}
    for extra in [
        {"reps": 0},
        {"reps": 1.5},
        {"weightKg": -1},
        {"rpe": 11},
        {"exerciseId": str(uuid4())},
        {"userId": str(uuid4())},
    ]:
        response = client.post(
            location + "/sets",
            headers={**auth, "If-Match": '"1"'},
            json={**valid, **extra},
        )
        assert response.status_code == 422, response.text
    assert (
        client.patch(location, headers={**auth, "If-Match": '"1"'}, json={}).status_code
        == 422
    )
    assert client.get(location, headers=auth).json()["version"] == 1
    assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 0


def test_parallel_set_writes_have_one_winner(client, auth, db):
    created = start_session(client, auth)
    location = created.headers["location"]

    def write(_):
        with TestClient(client.app) as concurrent:
            return concurrent.post(
                location + "/sets",
                headers={**auth, "If-Match": '"1"'},
                json={"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 50},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(write, range(2)))
    assert sorted(statuses) == [201, 412]
    assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 1
    assert client.get(location, headers=auth).json()["totalVolumeKg"] == 500


@pytest.mark.parametrize("read_list", [False, True], ids=["detail", "list"])
def test_workout_read_keeps_version_and_sets_in_one_snapshot(client, auth, read_list):
    created = start_session(client, auth)
    location = created.headers["location"]

    def write():
        return client.post(
            location + "/sets",
            headers={**auth, "If-Match": '"1"'},
            json={"exerciseId": str(EXERCISE_ID), "reps": 3, "weightKg": "12.25"},
        )

    path = "/api/v1/workout-sessions" if read_list else location
    response, written = read_while_committing(client, path, auth, WorkoutSession, write)
    assert written.status_code == 201, written.text
    assert written.headers["etag"] == '"2"'
    assert response.status_code == 200, response.text
    if not read_list:
        assert response.headers["etag"] == '"1"'
    snapshot = response.json()["items"][0] if read_list else response.json()
    assert snapshot["version"] == 1
    assert snapshot["sets"] == []
    assert snapshot["totalVolumeKg"] == 0

    latest = client.get(path, headers=auth)
    assert latest.status_code == 200, latest.text
    if not read_list:
        assert latest.headers["etag"] == '"2"'
    snapshot = latest.json()["items"][0] if read_list else latest.json()
    assert snapshot["version"] == 2
    assert [item["id"] for item in snapshot["sets"]] == [written.json()["id"]]
    assert snapshot["totalVolumeKg"] == 36.75


def test_workout_list_paginates_sessions_before_sets(client, auth):
    first = start_session(client, auth)
    second = start_session(client, auth, startedAt="2026-12-07T23:59:00Z")
    start_session(client, auth, startedAt="2026-12-08T00:00:00Z")
    location = first.headers["location"]
    tag = first.headers["etag"]
    for reps, weight in [(3, "0.1"), (1, "0.3")]:
        added = client.post(
            location + "/sets",
            headers={**auth, "If-Match": tag},
            json={"exerciseId": str(EXERCISE_ID), "reps": reps, "weightKg": weight},
        )
        assert added.status_code == 201, added.text
        tag = added.headers["etag"]

    path = (
        "/api/v1/workout-sessions?size=1&sort=createdAt"
        "&from=2026-12-07T11:00:00Z&to=2026-12-08T00:00:00Z"
    )
    first_page = client.get(path, headers=auth).json()
    assert first_page["total"] == 2 and len(first_page["items"]) == 1
    item = first_page["items"][0]
    assert item["id"] == first.json()["id"]
    assert [s["setNumber"] for s in item["sets"]] == [1, 2]
    assert item["totalVolumeKg"] == 0.6
    second_page = client.get(path + "&page=2", headers=auth).json()
    assert [s["id"] for s in second_page["items"]] == [second.json()["id"]]
    assert second_page["items"][0]["sets"] == []
    assert client.get(path + "&page=3", headers=auth).json() == {
        "items": [],
        "page": 3,
        "size": 1,
        "total": 2,
    }


def test_planned_snapshot_and_transitions(client, auth, db):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    content = {"exercises": [{"exerciseId": str(EXERCISE_ID), "sets": 3, "reps": 10}]}
    planned = create_planned_session(
        db,
        user_id,
        "Dự kiến",
        datetime(2026, 12, 7, 11, tzinfo=UTC),
        60,
        content,
    )
    db.commit()
    location = "/api/v1/workout-sessions/" + str(planned.id)
    content["exercises"][0]["reps"] = 99
    current = client.get(location, headers=auth).json()
    assert current["plannedContent"]["exercises"][0]["reps"] == 10
    assert current["sets"] == [] and current["totalVolumeKg"] == 0
    headers = {**auth, "If-Match": '"1"'}
    assert (
        client.patch(
            location,
            headers=headers,
            json={
                "startedAt": "2026-12-07T11:00:00Z",
                "endedAt": "2026-12-07T12:00:00Z",
            },
        ).status_code
        == 409
    )
    started = client.patch(
        location, headers=headers, json={"startedAt": "2026-12-07T11:00:00Z"}
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert (
        client.patch(
            location, headers={**auth, "If-Match": '"2"'}, json={"status": "skipped"}
        ).status_code
        == 409
    )


def test_skip_planned_and_manual_completed_create(client, auth, db):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    planned = create_planned_session(
        db,
        user_id,
        "Dự kiến",
        datetime(2026, 12, 7, 11, tzinfo=UTC),
        60,
        {"exercises": [{"exerciseId": str(EXERCISE_ID), "sets": 3, "reps": 10}]},
    )
    db.commit()
    location = "/api/v1/workout-sessions/" + str(planned.id)
    response = client.patch(
        location, headers={**auth, "If-Match": '"1"'}, json={"status": "skipped"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "skipped"
    assert response.json()["sets"] == []
    assert (
        client.patch(
            location,
            headers={**auth, "If-Match": '"2"'},
            json={"startedAt": "2026-12-07T11:00:00Z"},
        ).status_code
        == 409
    )
    assert (
        start_session(client, auth, endedAt="2026-12-07T12:00:00Z").json()["status"]
        == "completed"
    )


def test_task_event_owner_and_soft_delete(client, auth, db):
    created = client.post(
        "/api/v1/tasks", headers=auth, json={"title": "Bài tập", "priority": "high"}
    )
    assert created.status_code == 201
    location = created.headers["location"]
    task = created.json()
    event = client.post(
        "/api/v1/events",
        headers=auth,
        json={
            "title": "Làm bài",
            "startAt": "2026-12-07T11:00:00Z",
            "endAt": "2026-12-07T12:00:00Z",
            "taskId": task["id"],
        },
    )
    assert event.status_code == 201
    assert (
        client.patch(location, headers=auth, json={"title": "Sửa"}).status_code == 428
    )
    assert (
        client.patch(
            location, headers={**auth, "If-Match": '"0"'}, json={"title": "Sửa"}
        ).status_code
        == 412
    )
    assert (
        client.delete(location, headers={**auth, "If-Match": '"1"'}).status_code == 204
    )
    assert client.get(location, headers=auth).status_code == 404
    assert client.get(event.headers["location"], headers=auth).json()["taskId"] is None
    assert client.get("/api/v1/tasks", headers=auth).json()["total"] == 0
    assert client.get("/api/v1/events", headers=auth).json()["total"] == 1


def test_cross_user_private_resources(client, auth):
    _, other = credentials(client)
    other_auth = {"Authorization": "Bearer " + other["accessToken"]}
    session = start_session(client, auth)
    location = session.headers["location"]
    task = client.post("/api/v1/tasks", headers=auth, json={"title": "Private"}).json()
    for method, path, body in [
        ("get", location, None),
        ("patch", location, {"note": "hack"}),
        (
            "post",
            location + "/sets",
            {"exerciseId": str(EXERCISE_ID), "reps": 1, "weightKg": 0},
        ),
        ("get", "/api/v1/tasks/" + task["id"], None),
    ]:
        response = client.request(
            method, path, headers={**other_auth, "If-Match": '"1"'}, json=body
        )
        assert response.status_code == 404, response.text
    assert (
        client.post(
            "/api/v1/events",
            headers=other_auth,
            json={
                "title": "hack",
                "taskId": task["id"],
                "startAt": "2026-12-07T11:00:00Z",
                "endAt": "2026-12-07T12:00:00Z",
            },
        ).status_code
        == 404
    )
    private = client.get("/api/v1/workout-sessions", headers=other_auth).json()
    assert private["total"] == 0 and private["items"] == []


def test_timezones_intervals_and_stable_read(client, auth):
    body = {
        "title": "Event",
        "startAt": "2026-12-07T11:00:00Z",
        "endAt": "2026-12-07T12:00:00Z",
    }
    for modified in [{"endAt": body["startAt"]}, {"startAt": "2026-12-07T11:00:00"}]:
        assert (
            client.post(
                "/api/v1/events", headers=auth, json={**body, **modified}
            ).status_code
            == 422
        )
    created = client.post("/api/v1/events", headers=auth, json=body)
    assert created.status_code == 201
    assert (
        client.get("/api/v1/events?from=2026-12-07T12:00:00Z", headers=auth).json()[
            "total"
        ]
        == 0
    )
    first = client.get(created.headers["location"], headers=auth)
    assert client.get(created.headers["location"], headers=auth).json() == first.json()
    assert client.get("/healthz").status_code == 200
    assert client.get("/ready").status_code == 200


def test_database_rolls_back_fault_after_set_insert(client, auth, db):
    created = start_session(client, auth)
    location = created.headers["location"]
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])

    def fail_after_insert(mapper, connection, target):
        raise RuntimeError("injected transaction failure")

    event.listen(WorkoutSet, "after_insert", fail_after_insert)
    try:
        with pytest.raises(RuntimeError, match="injected transaction failure"):
            client.post(
                location + "/sets",
                headers={**auth, "If-Match": '"1"'},
                json={"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 50},
            )
    finally:
        event.remove(WorkoutSet, "after_insert", fail_after_insert)
    assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 0
    assert db.get(PlanningContext, user_id).revision == 1
    read = client.get(location, headers=auth)
    assert read.json()["version"] == 1 and read.json()["totalVolumeKg"] == 0


def test_data_survives_new_application_instance(client, auth):
    from app.main import create_app

    created = start_session(client, auth)
    location = created.headers["location"]
    application = create_app(
        client.app.state.engine.url.render_as_string(hide_password=False),
        client.app.state.jwt_secret,
    )
    try:
        with TestClient(application) as restarted:
            response = restarted.get(location, headers=auth)
            assert response.status_code == 200
            assert response.json() == created.json()
    finally:
        application.state.engine.dispose()


def test_rate_limit_and_error_contract(client):
    for _ in range(30):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "unknown@example.test", "password": "invalid"},
            ).status_code
            == 401
        )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.test", "password": "invalid"},
    )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.headers["cache-control"] == "private, no-store, no-transform"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["status"] == 429
    assert response.headers["x-request-id"]
    assert (
        client.get("/does-not-exist")
        .headers["content-type"]
        .startswith("application/problem+json")
    )
