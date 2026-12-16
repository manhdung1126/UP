"""Offline provider and HTTP workflow checks; no paid inference or live accounts.

SQLite exercises serial transactions here. PostgreSQL concurrency remains covered
by backend/tests in CI; these checks deliberately do not claim lock parity.
"""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from app.ai_fallback import generate_with_fallback
from app.common import Problem
from app.llm_provider import APIKeyProvider
from app.main import create_app
from app.models import Base, Task, WeekPlan, WorkoutSession
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy import DateTime, create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

PLAN = {
    "plan": {
        "weekStart": "2026-12-21",
        "mode": "weekly",
        "goals": {
            "focus": "Private focus",
            "workoutDaysPerWeek": 3,
            "maxStudyHoursPerDay": 4,
        },
    },
    "requestText": "Dành một giờ ôn bài vào sáng thứ Hai.",
    "model": "automatic",
    "shareContext": True,
    "provider": "automatic",
}


def run_response(minutes=30, hour=6):
    from datetime import timedelta

    from app.fitness import RUN_ID

    items = []
    for day in (22, 25):
        start = datetime(2026, 12, day, hour, tzinfo=UTC)
        items.append(
            {
                "kind": "workout",
                "title": "Chạy bộ",
                "dayDate": f"2026-12-{day}",
                "startAt": start.isoformat(),
                "endAt": (start + timedelta(minutes=minutes)).isoformat(),
                "payload": {
                    "estimatedDurationMinutes": minutes,
                    "exercises": [{"exerciseId": str(RUN_ID), "sets": 1, "reps": 1}],
                },
            }
        )
    return json.dumps({"items": items}, ensure_ascii=False)


OUTPUT = {
    "items": [
        {
            "kind": "task",
            "title": "Ôn SOA",
            "dayDate": "2026-12-21",
            "startAt": "2026-12-21T02:00:00Z",
            "endAt": "2026-12-21T03:00:00Z",
            "payload": {"priority": "high", "estimateMinutes": 60},
        }
    ]
}


class SQLiteUTCDateTime(TypeDecorator):
    """Test adapter for SQLite, which otherwise drops DateTime timezone info."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.delenv("UP_LLM_API_KEY", raising=False)
    monkeypatch.delenv("UP_GROQ_API_KEY", raising=False)
    monkeypatch.delenv("UP_OPENROUTER_API_KEY", raising=False)
    app = create_app("postgresql+psycopg://up@127.0.0.1/up_unit_test", "x" * 40)
    app.state.ai_queue_enabled = False
    app.state.engine.dispose()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, DateTime):
                monkeypatch.setattr(column, "type", SQLiteUTCDateTime())
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    app.state.engine, app.state.sessions = engine, sessions
    with sessions.begin() as db:
        seed(db)
    calls = []

    def provider(label, mode):
        sequence = iter(mode) if isinstance(mode, list) else None

        def handler(request):
            calls.append((label, request))
            result = next(sequence) if sequence is not None else mode
            if result == "timeout":
                raise httpx.ReadTimeout("PRIVATE_TRANSPORT_DIAGNOSTIC")
            if isinstance(result, int):
                return httpx.Response(
                    result,
                    headers={"retry-after": "60"},
                    json={"error": "PRIVATE_PROVIDER_DIAGNOSTIC"},
                )
            content = (
                result
                if isinstance(result, str) and result != "valid"
                else json.dumps(OUTPUT)
            )
            if "87949f8f-2fdb-4f9e-85b7-2b919d3494a1" in content:
                prompt = json.loads(request.content)["messages"][1]["content"]
                context = json.loads(
                    prompt.split("\n", 1)[1].split("\nUser request", 1)[0]
                )
                code = next(
                    e["exerciseId"]
                    for e in context["exerciseCatalog"]
                    if e["name"] == "Chạy bộ"
                )
                content = content.replace("87949f8f-2fdb-4f9e-85b7-2b919d3494a1", code)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": content}}]}
            )

        return APIKeyProvider(
            api_key="private-" + label,
            models=label + "-model",
            base_url="https://openrouter.ai/api/v1"
            if label == "openrouter"
            else "https://api.groq.com/openai/v1"
            if label == "groq"
            else "https://generativelanguage.googleapis.com/v1beta/openai",
            transport=httpx.MockTransport(handler),
        )

    def configure(primary=200, backup=200, third=None):
        app.state.llm_provider = (
            provider("gemini", primary) if primary is not None else APIKeyProvider()
        )
        app.state.groq_provider = (
            provider("groq", backup) if backup is not None else APIKeyProvider()
        )

        app.state.openrouter_provider = (
            provider("openrouter", third) if third is not None else APIKeyProvider()
        )

    configure()
    with TestClient(app, base_url="https://up.example.com") as client:
        user = client.post(
            "/api/v1/auth/register",
            json={
                "email": "fallback@example.test",
                "password": "fallback-test-password",
                "displayName": "Fallback",
            },
        )
        assert user.status_code == 201, user.text
        pair = client.post(
            "/api/v1/auth/login",
            json={
                "email": "fallback@example.test",
                "password": "fallback-test-password",
            },
        )
        auth = {
            "Authorization": "Bearer " + pair.json()["accessToken"],
            "Origin": "https://up.example.com",
        }
        yield SimpleNamespace(
            app=app,
            client=client,
            auth=auth,
            sessions=sessions,
            calls=calls,
            configure=configure,
        )
    engine.dispose()


def test_provider_gets_public_catalog_and_wrong_shift_is_rejected(environment):
    env = environment
    env.configure("valid", None)
    result = env.client.post(
        "/api/v1/ai/week-plans",
        json={**PLAN, "requestText": "Sắp cho tôi Học SOA thứ 3 ca 1"},
        headers=env.auth,
    )
    assert result.status_code == 503, result.text
    prompt = json.loads(env.calls[0][1].content)["messages"][1]["content"]
    context = json.loads(prompt.split("\n", 1)[1].split("\nUser request", 1)[0])
    assert context["studyShifts"]["ca 3"] == ["13:20", "16:10"]
    assert len(context["foodCatalog"]) == 24
    assert all(f["name"] and f["kcalPerServing"] for f in context["foodCatalog"])
    assert all(e["name"] and e["muscles"] for e in context["exerciseCatalog"])


def test_template_meals_and_workouts_are_varied_and_usable(environment):
    env = environment
    result = env.client.post("/api/v1/week-plans", json=PLAN["plan"], headers=env.auth)
    assert result.status_code == 201, result.text
    items = result.json()["items"]
    assert len(items) == 31 and all("minh họa" not in i["title"] for i in items)
    assert len({i["title"] for i in items if i["kind"] == "meal"}) >= 7
    accepted = env.client.post(
        result.headers["location"] + ":accept",
        headers={
            **env.auth,
            "If-Match": result.headers["etag"],
            "Idempotency-Key": "template-rotations",
        },
        json={"acceptAll": True},
    )
    assert accepted.status_code == 200, accepted.text


def test_short_catalog_codes_resolve_by_kind_and_never_replace_titles(environment):
    env = environment
    result = json.dumps(
        {
            "items": [
                {
                    **OUTPUT["items"][0],
                    "kind": "workout",
                    "title": "E1 tập vai",
                    "payload": {
                        "estimatedDurationMinutes": 60,
                        "exercises": [
                            {"exerciseId": code, "sets": 3, "reps": 10}
                            for code in ("E1", "E2", "E3")
                        ],
                    },
                },
                {
                    **OUTPUT["items"][0],
                    "kind": "meal",
                    "title": "Bữa trưa",
                    "startAt": "2026-12-21T05:00:00Z",
                    "endAt": "2026-12-21T05:30:00Z",
                    "payload": {
                        "mealType": "lunch",
                        "items": [{"foodId": "F1", "servings": 1}],
                    },
                },
            ]
        }
    )
    env.configure(result.replace('"foodId": "F1"', '"foodId": "E1"'), result)
    response = env.client.post(
        "/api/v1/ai/week-plans",
        json={**PLAN, "requestText": "Tập vai và ăn trưa"},
        headers=env.auth,
    )
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "groq"
    workout, meal = response.json()["plan"]["items"]
    assert workout["title"] == "E1 tập vai"
    assert len(workout["payload"]["exercises"][0]["exerciseId"]) == 36
    assert len(meal["payload"]["items"][0]["foodId"]) == 36


def test_image_consent_limits_and_slot_validation(environment):
    env = environment
    path = "/api/v1/ai/schedule-image"
    body = {"jpeg": "/9j/4AAQSkZJRgD/2Q==", "shareImage": True}
    for invalid in (
        {"shareImage": False},
        {"jpeg": "file:///etc/image"},
        {"jpeg": "XXXXXXXX"},
    ):
        assert (
            env.client.post(
                path, json={**body, **invalid}, headers=env.auth
            ).status_code
            == 422
        )
    assert env.client.post(path, json=body).status_code == 401
    assert (
        env.client.post(
            path, json={**body, "jpeg": "x" * 1048576}, headers=env.auth
        ).status_code
        == 413
    )
    assert not env.calls
    for bad in (
        [],
        [{"weekday": 8, "start": "07:00", "end": "09:50"}],
        [{"weekday": 1, "start": "09:50", "end": "07:00"}],
    ):
        env.configure(json.dumps({"slots": bad, "partial": False}))
        assert env.client.post(path, json=body, headers=env.auth).status_code == 422
    env.configure(503, "valid")
    failed = env.client.post(path, json=body, headers=env.auth)
    assert failed.status_code == 503 and 0 < int(failed.headers["Retry-After"]) <= 60
    retry = env.client.post(path, json=body, headers=env.auth)
    assert retry.status_code == 429 and "Retry-After" in retry.headers
    assert all(name == "gemini" for name, _ in env.calls)
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_image_tries_next_gemini_when_first_model_is_busy(environment):
    env = environment
    output = {
        "slots": [{"weekday": 1, "start": "07:00", "end": "09:50"}],
        "partial": False,
    }
    env.configure([503, json.dumps(output)], None)
    env.app.state.llm_provider.models = ("gemini-model", "gemini-lite")
    result = env.client.post(
        "/api/v1/ai/schedule-image",
        json={"jpeg": "/9j/4AAQSkZJRgD/2Q==", "shareImage": True},
        headers=env.auth,
    )
    assert result.status_code == 200, result.text
    assert result.json()["slots"][0]["start"] == "07:00"
    assert [json.loads(r.content)["model"] for _, r in env.calls] == [
        "gemini-model",
        "gemini-lite",
    ]


@pytest.mark.parametrize(
    "label,weekday", [("Thứ 2", 1), ("T5", 4), ("Friday", 5), ("Chủ nhật", 7)]
)
def test_image_uses_visible_weekday_label_instead_of_model_number(
    environment, label, weekday
):
    env = environment
    env.configure(
        json.dumps(
            {
                "slots": [
                    {
                        "weekdayLabel": label,
                        "weekday": 2,
                        "start": "06:00",
                        "end": "11:30",
                    }
                ],
                "partial": False,
            }
        )
    )
    result = env.client.post(
        "/api/v1/ai/schedule-image",
        json={"jpeg": "/9j/4AAQSkZJRgD/2Q==", "shareImage": True},
        headers=env.auth,
    )
    assert result.status_code == 200, result.text
    assert result.json()["slots"][0]["weekday"] == weekday
    assert "weekdayLabel" not in result.json()["slots"][0]


def test_image_slots_persist_through_draft_edit_and_two_run_fallback(environment):
    from app.fitness import RUN_ID

    env = environment
    photo = "/9j/4AAQSkZJRgD/2Q=="
    slots = [
        {"weekday": 1, "start": "06:00", "end": "12:00"},
        {"weekday": 4, "start": "06:00", "end": "12:00"},
    ]
    env.configure(
        [json.dumps({"slots": slots, "partial": True}), run_response(45, hour=0)], None
    )
    result = env.client.post(
        "/api/v1/ai/schedule-image",
        json={"jpeg": photo, "shareImage": True},
        headers=env.auth,
    )
    assert result.status_code == 200 and result.json()["slots"] == slots
    request = json.loads(env.calls[0][1].content)
    parts = request["messages"][1]["content"]
    assert parts[1]["image_url"]["url"] == "data:image/jpeg;base64," + photo
    assert "Private focus" not in str(request)
    body = json.loads(json.dumps(PLAN))
    body["plan"]["goals"]["busySlots"] = slots
    body["requestText"] = "Thêm 2 buổi chạy sáng, mỗi buổi 45 phút"
    response = env.client.post("/api/v1/ai/week-plans", json=body, headers=env.auth)
    assert response.status_code == 201, response.text
    assert photo not in env.calls[1][1].content.decode()
    assert photo not in response.text
    assert "2026-12-21T05:00:00+00:00" in env.calls[1][1].content.decode()
    location = response.headers["location"]
    draft = env.client.get(location, headers=env.auth).json()
    assert [
        {k: v for k, v in slot.items() if v is not None}
        for slot in draft["goals"]["busySlots"]
    ] == slots
    runs = draft["items"]
    assert len(runs) == 2 and len({i["dayDate"] for i in runs}) == 2
    assert all(i["dayDate"] not in ("2026-12-21", "2026-12-24") for i in runs)
    for item in runs:
        assert item["kind"] == "workout" and item["title"] == "Chạy bộ"
        assert item["payload"]["exercises"][0]["exerciseId"] == str(RUN_ID)
        assert item["payload"]["estimatedDurationMinutes"] == 45
    item = runs[0]
    edit = {
        k: v for k, v in item.items() if k not in ("id", "accepted", "createdResources")
    }
    edit.update(
        dayDate="2026-12-21",
        startAt="2026-12-21T00:00:00Z",
        endAt="2026-12-21T00:45:00Z",
    )
    headers = {**env.auth, "If-Match": response.headers["etag"]}
    assert (
        env.client.patch(
            location + "/items/" + item["id"], headers=headers, json=edit
        ).status_code
        == 422
    )
    accepted = env.client.post(
        location + ":accept",
        headers={**headers, "Idempotency-Key": "two-running"},
        json={"acceptAll": True},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["acceptedCount"] == 2
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WorkoutSession)) == 2
        assert db.scalar(select(func.count()).select_from(Task)) == 0
        session_id = db.scalar(select(WorkoutSession.id))
    session_url = "/api/v1/workout-sessions/" + str(session_id)
    session = env.client.get(session_url, headers=env.auth)
    assert env.client.delete(session_url, headers=env.auth).status_code == 428
    assert (
        env.client.delete(
            session_url, headers={**env.auth, "If-Match": '"999"'}
        ).status_code
        == 412
    )
    deleted = env.client.delete(
        session_url, headers={**env.auth, "If-Match": session.headers["etag"]}
    )
    assert deleted.status_code == 204, deleted.text
    assert env.client.get(session_url, headers=env.auth).status_code == 404
    remaining = env.client.get("/api/v1/workout-sessions", headers=env.auth)
    assert remaining.status_code == 200, remaining.text
    assert remaining.json()["total"] == 1
    assert remaining.json()["items"][0]["title"] == "Chạy bộ"


@pytest.mark.parametrize(
    "text",
    [
        "thêm 2 buổi chạy",
        "Sắp cho tôi 2 buổi chạy bộ",
        "Thêm cho mình hai buổi chạy vào lịch",
        "Sắp cho tôi Để Chủ nhật nghỉ ngơi, 2 buổi chạy",
        "Chạy 2 buổi lúc 18h, nghỉ Chủ nhật",
    ],
)
def test_running_requests_never_become_gym_or_study(environment, text):
    env = environment
    env.configure(run_response(hour=11 if "18h" in text else 0), None)
    response = env.client.post(
        "/api/v1/ai/week-plans", json={**PLAN, "requestText": text}, headers=env.auth
    )
    assert response.status_code == 201, response.text
    items = response.json()["plan"]["items"]
    assert len(items) == 2 and all(item["title"] == "Chạy bộ" for item in items)
    if "18h" in text:
        assert all(item["startAt"].endswith("11:00:00Z") for item in items)


def test_primary_success_creates_only_draft_then_explicit_accept(environment):
    env = environment
    env.configure(primary="valid")
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "api-key"
    assert [name for name, _ in env.calls] == ["gemini"]
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
        assert db.scalar(select(func.count()).select_from(Task)) == 0
    accepted = env.client.post(
        response.headers["location"] + ":accept",
        headers={
            **env.auth,
            "If-Match": response.headers["etag"],
            "Idempotency-Key": "fallback-confirm",
        },
        json={"acceptAll": True},
    )
    assert accepted.status_code == 200, accepted.text
    replay = env.client.post(
        response.headers["location"] + ":accept",
        headers={
            **env.auth,
            "If-Match": response.headers["etag"],
            "Idempotency-Key": "fallback-confirm",
        },
        json={"acceptAll": True},
    )
    assert replay.json() == accepted.json()
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 1


@pytest.mark.parametrize("primary", [429, 503, "timeout", "{bad json"])
def test_primary_failure_uses_independent_groq_credentials(environment, primary):
    env = environment
    env.configure(primary=primary, backup="valid")
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "groq"
    assert response.json()["model"] == "groq-model"
    assert [name for name, _ in env.calls] == ["gemini", "groq"]
    for name, request in env.calls:
        assert request.headers["Authorization"] == "Bearer private-" + name
        assert "Private focus" not in request.content.decode()
    assert "private-" not in response.text and "DIAGNOSTIC" not in response.text


@pytest.mark.parametrize("primary,backup", [(429, 429), (None, None), (503, None)])
def test_exhausted_or_missing_providers_never_create_template(
    environment, primary, backup
):
    env = environment
    env.configure(primary, backup)
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 503, response.text
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_template_moves_around_existing_busy_time(environment):
    env = environment
    env.configure(None, None)
    busy = env.client.post(
        "/api/v1/events",
        headers=env.auth,
        json={
            "title": "Busy morning",
            "startAt": "2026-12-21T01:00:00Z",
            "endAt": "2026-12-21T05:00:00Z",
        },
    )
    assert busy.status_code == 201
    response = env.client.post(
        "/api/v1/ai/week-plans",
        json={**PLAN, "requestText": "Thêm 2 buổi chạy sáng"},
        headers=env.auth,
    )
    assert response.status_code == 503, response.text
    assert env.client.get(busy.headers["location"], headers=env.auth).status_code == 200


def test_no_consent_no_network_or_template_write(environment):
    env = environment
    response = env.client.post(
        "/api/v1/ai/week-plans", json={**PLAN, "shareContext": False}, headers=env.auth
    )
    assert response.status_code == 422
    assert env.calls == []
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


@pytest.mark.parametrize("status", [401, 409])
def test_session_or_revision_failure_does_not_trigger_more_inference(status):
    calls = []

    def generate(*_):
        calls.append("primary")
        return "{}", {}

    provider = SimpleNamespace(
        enabled=True, available=lambda *_: True, models=["test"], generate=generate
    )

    def consume(*_):
        raise Problem(status, "Changed session/context")

    with pytest.raises(Problem) as error:
        generate_with_fallback(
            provider,
            provider,
            "private context",
            consume,
            repair_prompt=lambda *_: calls.append("unexpected-repair"),
        )
    assert error.value.status == status
    assert calls == ["primary"]


def test_rate_limited_primary_is_not_hammered_again(environment):
    env = environment
    env.configure(429, "valid")
    for _ in range(2):
        response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
        # The second output conflicts with the first draft only on accept, not generation.
        assert response.status_code == 201, response.text
    assert [name for name, _ in env.calls] == ["gemini", "groq", "groq"]


def test_invalid_domain_output_rolls_back_before_using_backup(environment):
    env = environment
    invalid = json.loads(json.dumps(OUTPUT))
    invalid["items"][0]["payload"]["taskId"] = "00000000-0000-4000-8000-000000000099"
    env.configure(json.dumps(invalid), "valid")
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "groq"
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_calendar_conflict_uses_backup_with_local_calendar_gaps(environment):
    env = environment
    assert (
        env.client.post(
            "/api/v1/events",
            headers=env.auth,
            json={
                "title": "PRIVATE_BUSY_TITLE",
                "startAt": "2026-12-21T02:00:00Z",
                "endAt": "2026-12-21T03:00:00Z",
            },
        ).status_code
        == 201
    )
    valid = json.loads(json.dumps(OUTPUT))
    valid["items"][0].update(
        startAt="2026-12-22T02:00:00Z",
        endAt="2026-12-22T03:00:00Z",
        dayDate="2026-12-22",
    )
    env.configure("valid", json.dumps(valid))
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "groq"
    assert [name for name, _ in env.calls] == ["gemini", "gemini", "groq"]
    prompt = json.loads(env.calls[0][1].content)["messages"][1]["content"]
    context = json.loads(prompt.split("\n", 1)[1].split("\nUser request", 1)[0])
    assert "PRIVATE_BUSY_TITLE" not in prompt
    assert context["calendarGaps"][0]["windows"] == [
        {"startAt": "2026-12-21T00:00:00+07:00", "endAt": "2026-12-21T09:00:00+07:00"},
        {"startAt": "2026-12-21T10:00:00+07:00", "endAt": "2026-12-22T00:00:00+07:00"},
    ]


def test_conflicting_proposal_is_repaired_once_before_backup(environment):
    env = environment
    assert (
        env.client.post(
            "/api/v1/events",
            headers=env.auth,
            json={
                "title": "Busy",
                "startAt": "2026-12-21T02:00:00Z",
                "endAt": "2026-12-21T03:00:00Z",
            },
        ).status_code
        == 201
    )
    fixed = json.loads(json.dumps(OUTPUT))
    fixed["items"][0].update(
        dayDate="2026-12-22",
        startAt="2026-12-22T02:00:00Z",
        endAt="2026-12-22T03:00:00Z",
    )
    env.configure(["valid", json.dumps(fixed)], "valid")
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "api-key"
    assert [name for name, _ in env.calls] == ["gemini", "gemini"]
    retry = json.loads(env.calls[1][1].content)["messages"][1]["content"]
    assert "Validation feedback" in retry and "rejectedItems" in retry
    assert response.json()["plan"]["items"][0]["dayDate"] == "2026-12-22"
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_empty_template_has_no_partial_write(environment):
    env = environment
    env.configure(None, None)
    body = json.loads(json.dumps(PLAN))
    body["plan"]["goals"].update(workoutDaysPerWeek=0, maxStudyHoursPerDay=0)
    response = env.client.post("/api/v1/ai/week-plans", json=body, headers=env.auth)
    assert response.status_code == 503
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_explicit_provider_does_not_silently_switch_credentials(environment):
    env = environment
    env.configure(429, "valid")
    body = {**PLAN, "provider": "api-key", "model": "gemini-model"}
    response = env.client.post("/api/v1/ai/week-plans", json=body, headers=env.auth)
    assert response.status_code == 429
    assert [name for name, _ in env.calls] == ["gemini"]


def test_unrecognized_request_never_fills_week_with_unrequested_items(environment):
    env = environment
    env.configure(None, None)
    result = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert result.status_code == 503
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_named_work_and_rest_are_reviewed_then_saved_as_events(environment):
    from app.models import Event

    env = environment
    env.configure(run_response(hour=0), None)
    body = json.loads(json.dumps(PLAN))
    body["requestText"] = "Thêm 2 buổi chạy sáng"
    body["plan"]["goals"]["busySlots"] = [
        {
            "weekday": 1,
            "start": "07:00",
            "end": "18:00",
            "title": "Ca làm",
            "calendarType": "work",
        },
        {
            "weekday": 7,
            "start": "00:00",
            "end": "24:00",
            "title": "Nghỉ cả ngày",
            "calendarType": "rest",
        },
    ]
    result = env.client.post("/api/v1/ai/week-plans", json=body, headers=env.auth)
    assert result.status_code == 201, result.text
    items = result.json()["plan"]["items"]
    fixed = [i for i in items if i["kind"] == "task"]
    runs = [i for i in items if i["kind"] == "workout"]
    assert len(fixed) == 2 and len(runs) == 2
    assert {i["title"] for i in fixed} == {"Ca làm", "Nghỉ cả ngày"}
    assert all(i["dayDate"] != "2026-12-27" for i in runs)
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Event)) == 0
    accepted = env.client.post(
        result.headers["location"] + ":accept",
        json={"acceptAll": True},
        headers={
            **env.auth,
            "If-Match": result.headers["etag"],
            "Idempotency-Key": "fixed-real-schedule",
        },
    )
    assert accepted.status_code == 200, accepted.text
    with env.sessions() as db:
        events = list(db.scalars(select(Event)))
        assert {e.category for e in events} == {"work", "rest"}
        assert db.scalar(select(func.count()).select_from(Task)) == 0
