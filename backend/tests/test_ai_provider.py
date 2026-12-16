import json
import logging
from pathlib import Path
from threading import Event
from uuid import UUID, uuid4

import httpx
import pytest
from app.llm_provider import APIKeyProvider
from app.main import create_app
from app.models import PlanningContext, Task, WeekPlan
from fastapi.testclient import TestClient
from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4
from sqlalchemy import func, select, text, update

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_ORIGIN = "https://up.example.com"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
SECRET_KEY = "test-secret-key"

VALID_PLAN_PAYLOAD = {
    "rationale": "Kế hoạch ôn tập gọn trong sáng thứ Hai.",
    "items": [
        {
            "kind": "task",
            "title": "Ôn tập trọng tâm",
            "dayDate": "2026-12-14",
            "startAt": "2026-12-14T02:00:00Z",
            "endAt": "2026-12-14T03:00:00Z",
            "summary": "Tập trung 60 phút buổi sáng.",
            "payload": {"priority": "high", "estimateMinutes": 60},
        }
    ],
}

PLAN_REQUEST = {
    "plan": {
        "weekStart": "2026-12-14",
        "goals": {
            "focus": "PRIVATE_API_FOCUS",
            "notes": "PRIVATE_API_NOTES",
            "workoutDaysPerWeek": 3,
        },
    },
    "requestText": "Dành một giờ ôn bài vào sáng thứ Hai.",
    "model": "gemini-2.5-flash",
    "shareContext": True,
    "provider": "api-key",
}


def _normalize(value):
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {k: _normalize(v) for k, v in value.items() if k != "nullable"}
    if value.get("nullable"):
        return {"anyOf": [result, {"type": "null"}]}
    return result


def _validate_contract(path, method, status_code, body):
    contract = _normalize(json.loads((ROOT / "api/openapi.bundle.json").read_text()))
    registry = Registry().with_resource(
        "urn:up", Resource.from_contents(contract, default_specification=DRAFT4)
    )
    schema = contract["paths"][path][method]["responses"][str(status_code)]["content"][
        "application/json"
    ]["schema"]
    Draft4Validator(
        schema,
        registry=registry,
        format_checker=FormatChecker(),
        _resolver=registry.resolver("urn:up"),
    ).validate(body)


def _make_remote_env(engine, monkeypatch, handler):
    monkeypatch.setenv("UP_AI_LOCAL", "0")
    app = create_app(engine.url.render_as_string(hide_password=False), "a" * 40)
    transport = httpx.MockTransport(handler)
    app.state.llm_provider = APIKeyProvider(
        api_key=SECRET_KEY,
        base_url=GEMINI_URL,
        models="gemini-2.5-flash,gemini-2.5-flash-lite",
        transport=transport,
    )
    return app


def _register_and_login(client, origin):
    credentials = {
        "email": f"{uuid4()}@example.test",
        "password": "Ai-provider-password-2026",
        "displayName": "Remote AI User",
    }
    user = client.post("/api/v1/auth/register", json=credentials).json()
    pair = client.post(
        "/api/v1/auth/login",
        json={k: credentials[k] for k in ["email", "password"]},
    ).json()
    headers = {"Authorization": "Bearer " + pair["accessToken"], "Origin": origin}
    return headers, UUID(user["id"])


def test_replacement_ai_draft_reuses_old_times_without_deleting(engine, monkeypatch):
    from copy import deepcopy

    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(VALID_PLAN_PAYLOAD)}}]
            },
        )

    app = _make_remote_env(engine, monkeypatch, handler)
    try:
        with TestClient(app, base_url=PUBLIC_ORIGIN) as client:
            headers, _ = _register_and_login(client, PUBLIC_ORIGIN)
            event = client.post(
                "/api/v1/events",
                headers=headers,
                json={
                    "title": "Cũ",
                    "startAt": "2026-12-14T02:00:00Z",
                    "endAt": "2026-12-14T03:00:00Z",
                },
            )
            assert event.status_code == 201
            payload = deepcopy(PLAN_REQUEST)
            preview = client.get("/api/v1/week-schedules/2026-12-14", headers=headers)
            payload["plan"]["goals"]["replaceWeekRevision"] = int(
                preview.headers["etag"].strip('"')
            )
            draft = client.post("/api/v1/ai/week-plans", headers=headers, json=payload)
            assert draft.status_code == 201, draft.text
            assert (
                client.get(event.headers["location"], headers=headers).status_code
                == 200
            )
            result = client.post(
                draft.headers["location"] + ":accept",
                headers={
                    **headers,
                    "If-Match": draft.headers["etag"],
                    "Idempotency-Key": "replace",
                },
                json={"acceptAll": True, "replaceWeek": True},
            )
            assert result.status_code == 200, result.text
            assert (
                client.get(event.headers["location"], headers=headers).status_code
                == 404
            )
    finally:
        app.state.engine.dispose()


def test_provider_status_auth_and_url_validation(client, auth):
    client.app.state.llm_provider = APIKeyProvider()
    assert client.get("/api/v1/ai/provider").status_code == 401
    tool = client.post(
        "/api/v1/auth/tool-token",
        headers=auth,
        json={"scopes": ["context:read", "proposal:create"]},
    ).json()
    assert (
        client.get(
            "/api/v1/ai/provider",
            headers={"Authorization": "Bearer " + tool["accessToken"]},
        ).status_code
        == 403
    )
    response = client.get("/api/v1/ai/provider", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "enabled": False,
        "provider": "api-key",
        "label": None,
        "models": [],
    }
    _validate_contract("/ai/provider", "get", 200, body)

    for bad_url in (
        "http://example.com/v1",
        "https://u:p@example.com/v1",
        "https://example.com/v1?a=1",
        "https://example.com/v1#x",
    ):
        with pytest.raises(ValueError, match="UP_LLM_BASE_URL"):
            APIKeyProvider(api_key=SECRET_KEY, base_url=bad_url)
    loopback = APIKeyProvider(api_key=SECRET_KEY, base_url="http://127.0.0.1:11434/v1")
    assert loopback.provider_label == "Local OpenAI-compatible API"


def test_api_key_provider_end_to_end_remote_draft_and_accept(
    engine, db, monkeypatch, caplog
):
    captured = []

    def handler(request):
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "```json\n"
                            + json.dumps(VALID_PLAN_PAYLOAD, ensure_ascii=False)
                            + "\n```"
                        }
                    }
                ],
                "usage": {"prompt_tokens": 111, "completion_tokens": 42},
            },
        )

    app = _make_remote_env(engine, monkeypatch, handler)
    try:
        with TestClient(
            app, base_url=PUBLIC_ORIGIN, client=("203.0.113.10", 443)
        ) as client:
            headers, _ = _register_and_login(client, PUBLIC_ORIGIN)
            status_resp = client.get("/api/v1/ai/provider", headers=headers)
            assert status_resp.status_code == 200
            status_body = status_resp.json()
            assert status_body == {
                "enabled": True,
                "provider": "api-key",
                "label": "Google Gemini",
                "models": [
                    {"id": "gemini-2.5-flash", "name": "gemini-2.5-flash"},
                    {"id": "gemini-2.5-flash-lite", "name": "gemini-2.5-flash-lite"},
                ],
            }
            assert SECRET_KEY not in status_resp.text
            assert GEMINI_URL not in status_resp.text
            _validate_contract("/ai/provider", "get", 200, status_body)

            # provider="chatgpt" (or omitted) must NEVER silently fall back to api-key.
            for chatgpt_body in [
                {k: v for k, v in PLAN_REQUEST.items() if k != "provider"},
                {**PLAN_REQUEST, "provider": "chatgpt"},
            ]:
                fallback_check = client.post(
                    "/api/v1/ai/week-plans", headers=headers, json=chatgpt_body
                )
                assert fallback_check.status_code == 503
            assert not captured

            with caplog.at_level(logging.INFO):
                created = client.post(
                    "/api/v1/ai/week-plans", headers=headers, json=PLAN_REQUEST
                )
            assert created.status_code == 201, created.text
            assert created.headers["etag"] == '"1"'
            assert created.headers["location"].startswith("/api/v1/week-plans/")
            body = created.json()
            assert body["provider"] == "api-key"
            assert body["model"] == "gemini-2.5-flash"
            assert body["usage"] == {"inputTokens": 111, "outputTokens": 42}
            assert body["plan"]["status"] == "draft"
            assert all(item["accepted"] is False for item in body["plan"]["items"])
            _validate_contract("/ai/week-plans", "post", 201, body)

            assert len(captured) == 1
            assert captured[0].headers["authorization"] == f"Bearer {SECRET_KEY}"
            assert str(captured[0].url) == f"{GEMINI_URL}/chat/completions"
            assert db.scalar(select(func.count()).select_from(Task)) == 0
            assert SECRET_KEY not in caplog.text
            assert PLAN_REQUEST["requestText"] not in caplog.text
            usage_log = next(r.up_request for r in caplog.records if r.name == "up.ai")
            assert usage_log == {
                "event": "ai.response.completed",
                "provider": "api-key",
                "model": "gemini-2.5-flash",
                "input_tokens": 111,
                "output_tokens": 42,
            }

            accepted = client.post(
                created.headers["location"] + ":accept",
                headers={
                    **headers,
                    "If-Match": created.headers["etag"],
                    "Idempotency-Key": "api-key-accept",
                },
                json={"acceptAll": True},
            )
            assert accepted.status_code == 200, accepted.text
            assert db.scalar(select(func.count()).select_from(Task)) == 1
    finally:
        app.state.engine.dispose()


def test_api_key_provider_validation_stale_revision_and_concurrency(
    engine, db, monkeypatch
):
    entered = Event()
    release = Event()

    def handler(request):
        entered.set()
        assert release.wait(timeout=5)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(VALID_PLAN_PAYLOAD)}}]
            },
        )

    app = _make_remote_env(engine, monkeypatch, handler)
    try:
        with TestClient(
            app, base_url=PUBLIC_ORIGIN, client=("203.0.113.10", 443)
        ) as client:
            headers, user_id = _register_and_login(client, PUBLIC_ORIGIN)

            assert (
                client.post(
                    "/api/v1/ai/week-plans",
                    headers=headers,
                    json={**PLAN_REQUEST, "model": "unknown-model"},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/ai/week-plans",
                    headers=headers,
                    json={**PLAN_REQUEST, "shareContext": False},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/ai/week-plans",
                    headers=headers,
                    json={**PLAN_REQUEST, "requestText": "   "},
                ).status_code
                == 422
            )

            # Concurrent in-flight request returns 409.
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(
                    client.post,
                    "/api/v1/ai/week-plans",
                    headers=headers,
                    json=PLAN_REQUEST,
                )
                assert entered.wait(timeout=5)
                second = client.post(
                    "/api/v1/ai/week-plans", headers=headers, json=PLAN_REQUEST
                )
                assert second.status_code == 409
                release.set()
                assert first.result(timeout=5).status_code == 201

            # Context revision change mid-flight returns 409 and does not save.
            entered.clear()
            release.clear()
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(
                    client.post,
                    "/api/v1/ai/week-plans",
                    headers=headers,
                    json=PLAN_REQUEST,
                )
                assert entered.wait(timeout=5)
                with engine.begin() as conn:
                    conn.execute(text("SET LOCAL lock_timeout = '500ms'"))
                    conn.execute(
                        update(PlanningContext)
                        .where(PlanningContext.user_id == user_id)
                        .values(revision=PlanningContext.revision + 1)
                    )
                release.set()
                stale = fut.result(timeout=5)
                assert stale.status_code == 409, stale.text
            assert db.scalar(select(func.count()).select_from(WeekPlan)) == 1
    finally:
        release.set()
        app.state.engine.dispose()


@pytest.mark.parametrize(
    ("mode", "expected_status"),
    [
        ("429", 429),
        ("401", 503),
        ("400", 422),
        ("malformed_json", 422),
        ("network", 503),
    ],
)
def test_api_key_provider_error_mapping_never_leaks_secrets(
    engine, db, monkeypatch, mode, expected_status
):
    upstream_secret_marker = f"UPSTREAM_RAW_{SECRET_KEY}_DETAIL"

    def handler(request):
        if mode == "network":
            raise httpx.ConnectError(f"failed with {SECRET_KEY}")
        if mode == "malformed_json":
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "{not-valid-json"}}]}
            )
        return httpx.Response(
            int(mode), json={"error": {"message": upstream_secret_marker}}
        )

    app = _make_remote_env(engine, monkeypatch, handler)
    try:
        with TestClient(
            app, base_url=PUBLIC_ORIGIN, client=("203.0.113.10", 443)
        ) as client:
            headers, _ = _register_and_login(client, PUBLIC_ORIGIN)
            response = client.post(
                "/api/v1/ai/week-plans", headers=headers, json=PLAN_REQUEST
            )
            assert response.status_code == expected_status, response.text
            assert SECRET_KEY not in response.text
            assert upstream_secret_marker not in response.text
            assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0
    finally:
        app.state.engine.dispose()


def test_api_key_provider_proxy_origin_tool_token_list_parts_usage_and_byte_limit(
    engine, db, monkeypatch
):
    def list_parts_handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": [
                                {"type": "text", "text": "```json\n"},
                                {
                                    "type": "text",
                                    "text": json.dumps(
                                        VALID_PLAN_PAYLOAD, ensure_ascii=False
                                    ),
                                },
                                {"type": "text", "text": "\n```"},
                            ]
                        }
                    }
                ],
                "usage": {"prompt_tokens": True, "completion_tokens": -5},
            },
        )

    app = _make_remote_env(engine, monkeypatch, list_parts_handler)
    try:
        # Simulate TLS-terminating reverse proxy: internal HTTP base_url + HTTPS Origin.
        with TestClient(
            app, base_url="http://127.0.0.1:8000", client=("203.0.113.10", 443)
        ) as client:
            headers, _ = _register_and_login(client, PUBLIC_ORIGIN)
            bearer_only = {"Authorization": headers["Authorization"]}

            tool = client.post(
                "/api/v1/auth/tool-token",
                headers=bearer_only,
                json={"scopes": ["context:read", "proposal:create"]},
            ).json()
            assert (
                client.post(
                    "/api/v1/ai/week-plans",
                    headers={"Authorization": "Bearer " + tool["accessToken"]},
                    json=PLAN_REQUEST,
                ).status_code
                == 403
            )

            no_origin = client.post(
                "/api/v1/ai/week-plans", headers=bearer_only, json=PLAN_REQUEST
            )
            assert no_origin.status_code == 201, no_origin.text
            assert no_origin.json()["usage"] == {
                "inputTokens": None,
                "outputTokens": None,
            }

            proxy_origin = client.post(
                "/api/v1/ai/week-plans",
                headers={**bearer_only, "Origin": PUBLIC_ORIGIN},
                json=PLAN_REQUEST,
            )
            assert proxy_origin.status_code == 201, proxy_origin.text

            # Oversized upstream response (> 512 KiB) returns 503.
            def oversized_handler(request):
                return httpx.Response(200, content=b"{" + b" " * (512 * 1024) + b"}")

            app.state.llm_provider.transport = httpx.MockTransport(oversized_handler)
            oversized = client.post(
                "/api/v1/ai/week-plans", headers=bearer_only, json=PLAN_REQUEST
            )
            assert oversized.status_code == 503
    finally:
        app.state.engine.dispose()
