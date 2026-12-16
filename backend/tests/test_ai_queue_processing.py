import json
import secrets
import time

import httpx
import pytest
from app.ai_queue import process_one, start_worker
from app.llm_provider import APIKeyProvider
from app.main import create_app
from app.models import AIPlanRequest, WeekPlan
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_core import credentials

BODY = {
    "provider": "automatic",
    "model": "automatic",
    "shareContext": True,
    "requestText": "Ôn bài sáng thứ Hai",
    "plan": {
        "weekStart": "2026-12-21",
        "goals": {"focus": "Ôn bài", "workoutDaysPerWeek": 3},
    },
}
OUTPUT = {
    "items": [
        {
            "kind": "task",
            "title": "Ôn bài",
            "dayDate": "2026-12-21",
            "startAt": "2026-12-21T02:00:00Z",
            "endAt": "2026-12-21T03:00:00Z",
            "payload": {"priority": "medium", "estimateMinutes": 60},
        }
    ]
}


@pytest.fixture
def queue_client(engine):
    app = create_app(
        str(engine.url.render_as_string(hide_password=False)), secrets.token_hex(32)
    )
    app.state.ai_queue_enabled = False
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host != "openrouter.ai":
            return httpx.Response(503)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(OUTPUT)}}]}
        )

    for field, base in [
        ("llm_provider", "https://generativelanguage.googleapis.com/v1beta/openai"),
        ("groq_provider", "https://api.groq.com/openai/v1"),
        ("openrouter_provider", "https://openrouter.ai/api/v1"),
    ]:
        setattr(
            app.state,
            field,
            APIKeyProvider(
                api_key="synthetic",
                base_url=base,
                models="test-model",
                transport=httpx.MockTransport(handler),
            ),
        )
    with TestClient(app) as client:
        _, pair = credentials(client)
        yield client, {"Authorization": "Bearer " + pair["accessToken"]}, calls
    app.state.engine.dispose()


def test_real_worker_creates_one_ai_draft_without_actuals(queue_client):
    client, auth, calls = queue_client
    response = client.post("/api/v1/ai/week-plan-requests", headers=auth, json=BODY)
    assert response.status_code == 202, response.text
    stop, thread = start_worker(client.app)
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = client.get(response.headers["location"], headers=auth)
            if status.json()["status"] == "ready":
                break
            time.sleep(0.05)
        assert status.json()["status"] == "ready", status.text
        assert status.json()["result"]["provider"] == "openrouter"
        assert calls == [
            "generativelanguage.googleapis.com",
            "api.groq.com",
            "openrouter.ai",
        ]
        assert client.get("/api/v1/tasks", headers=auth).json()["total"] == 0
        with client.app.state.sessions() as db:
            assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
    finally:
        stop.set()
        thread.join(timeout=2)


def test_request_owner_and_cancel_are_enforced(queue_client):
    client, auth, calls = queue_client
    response = client.post("/api/v1/ai/week-plan-requests", headers=auth, json=BODY)
    _, other = credentials(client)
    other_auth = {"Authorization": "Bearer " + other["accessToken"]}
    assert (
        client.get(response.headers["location"], headers=other_auth).status_code == 404
    )
    assert (
        client.delete(response.headers["location"], headers=other_auth).status_code
        == 404
    )
    assert client.delete(response.headers["location"], headers=auth).status_code == 204
    assert not process_one(client.app)
    assert not calls
    with client.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0
        assert db.scalar(select(AIPlanRequest)).status == "cancelled"
