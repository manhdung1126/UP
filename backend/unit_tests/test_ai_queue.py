from datetime import timedelta
from uuid import uuid4

import pytest
from app import ai
from app.ai_queue import process_one
from app.models import AIPlanRequest, Event, Task, WeekPlan, now
from sqlalchemy import func, select
from test_ai_fallback import PLAN
from test_ai_fallback import environment as base_environment


@pytest.fixture
def queue_environment(monkeypatch):
    yield from base_environment.__wrapped__(monkeypatch)


def submit(env):
    response = env.client.post(
        "/api/v1/ai/week-plan-requests", json=PLAN, headers=env.auth
    )
    assert response.status_code == 202, response.text
    return response


def test_openrouter_is_third_ai_and_never_uses_template(queue_environment):
    env = queue_environment
    env.configure(503, 429, "valid")
    response = env.client.post("/api/v1/ai/week-plans", json=PLAN, headers=env.auth)
    assert response.status_code == 201, response.text
    assert response.json()["provider"] == "openrouter"
    assert [name for name, _ in env.calls] == ["gemini", "groq", "openrouter"]


def test_busy_queue_survives_readback_then_uses_fresh_calendar(queue_environment):
    env = queue_environment
    env.configure(503, 429, 503)
    created = submit(env)
    url = created.headers["location"]
    assert submit(env).json()["id"] == created.json()["id"]
    different = env.client.post(
        "/api/v1/ai/week-plan-requests",
        json={**PLAN, "requestText": "Khác"},
        headers=env.auth,
    )
    assert different.status_code == 409
    assert process_one(env.app)
    queued = env.client.get(url, headers=env.auth).json()
    assert queued["status"] == "queued" and queued["attempts"] == 1
    assert queued["request"]["requestText"] == PLAN["requestText"]
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0
    assert (
        env.client.get("/api/v1/ai/week-plan-requests", headers=env.auth).json()[
            "items"
        ][0]["id"]
        == queued["id"]
    )
    event = env.client.post(
        "/api/v1/events",
        headers=env.auth,
        json={
            "title": "New calendar",
            "startAt": "2026-12-22T01:00:00Z",
            "endAt": "2026-12-22T02:00:00Z",
        },
    )
    assert event.status_code == 201
    env.configure(503, 429, "valid")
    with env.sessions.begin() as db:
        row = db.scalar(select(AIPlanRequest))
        row.next_attempt_at = now() - timedelta(seconds=1)
        row.status = "running"
        row.lease_id = uuid4()
        row.lease_until = now() - timedelta(seconds=1)
    # An expired lease models a process that stopped while handling the request.
    assert process_one(env.app)
    result = env.client.get(url, headers=env.auth).json()
    assert result["status"] == "ready" and result["attempts"] == 2
    assert result["result"]["provider"] == "openrouter"
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
        assert db.scalar(select(func.count()).select_from(Task)) == 0
        assert db.scalar(select(func.count()).select_from(Event)) == 1
    assert env.client.delete(url, headers=env.auth).status_code == 204
    assert (
        env.client.get("/api/v1/ai/week-plan-requests", headers=env.auth).json()[
            "items"
        ]
        == []
    )


def test_cancel_during_inference_prevents_draft_write(queue_environment, monkeypatch):
    env = queue_environment
    env.configure("valid", None)
    created = submit(env)
    original = ai._save_draft_plan

    def cancel_then_save(*args, **kwargs):
        assert (
            env.client.delete(created.headers["location"], headers=env.auth).status_code
            == 204
        )
        return original(*args, **kwargs)

    monkeypatch.setattr(ai, "_save_draft_plan", cancel_then_save)
    assert process_one(env.app)
    assert (
        env.client.get(created.headers["location"], headers=env.auth).json()["status"]
        == "cancelled"
    )
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_queue_bounds_retries_and_preserves_failed_request(queue_environment):
    env = queue_environment
    env.configure(503, 429, 503)
    created = submit(env)
    for attempt in range(6):
        env.configure(503, 429, 503)
        with env.sessions.begin() as db:
            row = db.scalar(select(AIPlanRequest))
            row.next_attempt_at = now() - timedelta(seconds=1)
        assert process_one(env.app)
    result = env.client.get(created.headers["location"], headers=env.auth).json()
    assert result["status"] == "failed" and result["attempts"] == 6
    assert result["request"]["requestText"] == PLAN["requestText"]
    assert not process_one(env.app)
    with env.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0
