import json
import logging
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from ai_provider_fixture import FixtureChatGPT, FixtureProvider
from app.main import create_app
from app.models import Event, PlanningContext, Task, WeekPlan
from Cryptodome.PublicKey import RSA
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import func, select, text, update

ORIGIN = "http://127.0.0.1:8000"
REQUEST = {
    "plan": {
        "weekStart": "2026-12-14",
        "goals": {
            "focus": "PRIVATE_FOCUS",
            "notes": "PRIVATE_NOTES",
            "workoutDaysPerWeek": 3,
        },
    },
    "requestText": "Dành một giờ ôn bài vào sáng thứ Hai.",
    "model": "fixture-model",
    "shareContext": True,
}


@pytest.fixture(scope="session")
def oidc_key():
    return RSA.generate(2048)


@pytest.fixture
def ai_env(engine, tmp_path, oidc_key):
    app = create_app(engine.url.render_as_string(hide_password=False), "a" * 40)
    provider = FixtureProvider(oidc_key)
    runtime = FixtureChatGPT(tmp_path / "vault", provider)
    app.state.chatgpt = runtime
    app.state.ai_origin = ORIGIN
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50001)) as client:
        credentials = {
            "email": f"{uuid4()}@example.test",
            "password": "Ai-test-password-2026",
            "displayName": "AI test",
        }
        user = client.post("/api/v1/auth/register", json=credentials).json()
        pair = client.post(
            "/api/v1/auth/login",
            json={k: credentials[k] for k in ["email", "password"]},
        ).json()
        headers = {"Authorization": "Bearer " + pair["accessToken"], "Origin": ORIGIN}
        yield client, headers, runtime, provider, UUID(user["id"])
    app.state.engine.dispose()


def sign_in(env, profile_id=None, **extra):
    client, headers, _runtime, _provider, _ = env
    connected = client.post(
        "/api/v1/ai/chatgpt/connect", headers=headers, json={"profileId": profile_id}
    )
    assert connected.status_code == 200, connected.text
    query = parse_qs(urlsplit(connected.json()["authorizationUrl"]).query)
    result = client.get(
        "/api/v1/ai/chatgpt/callback",
        params={
            "state": query["state"][0],
            "code": "FAKE_CODE",
            "client_id": "oaiapp_fixture",
            **extra,
        },
    )
    return result, query


def test_oauth_pkce_signature_scopes_vault_and_contract(ai_env):
    client, headers, runtime, _provider, _user_id = ai_env
    result, query = sign_in(ai_env)
    assert result.status_code == 200
    assert query["client_id"] == ["dynamic_agent_client"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [ORIGIN + "/api/v1/ai/chatgpt/callback"]
    assert "chatgpt.tokens.use.direct" in query["scope"][0]
    status = client.get("/api/v1/ai/chatgpt", headers=headers).json()
    assert status["profiles"][0]["canGenerate"] is True
    profile_id = status["activeProfileId"]
    assert "PRIVATE_ACCESS" not in json.dumps(status)
    assert client.get("/api/v1/ai/models", headers=headers).json()["models"] == [
        {"id": "fixture-model", "name": "Model kiểm thử"}
    ]
    for path in runtime.vault.directory.glob("*.json"):
        assert path.stat().st_mode & 0o777 == 0o600
    host = runtime.vault.host_id()
    assert sign_in(ai_env, profile_id)[1]["ext_agent_host_id"] == [host]
    assert "agent_name_hint" not in sign_in(ai_env, profile_id)[1]
    assert (
        client.get(
            "/api/v1/ai/chatgpt/callback",
            params={"state": query["state"][0], "code": "FAKE_CODE"},
        ).status_code
        == 400
    )
    assert result.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in result.headers["content-security-policy"]
    contract = json.loads(Path("api/openapi.bundle.json").read_text())
    for path, method, response in [
        ("/ai/chatgpt", "get", status),
        ("/ai/models", "get", client.get("/api/v1/ai/models", headers=headers).json()),
    ]:
        # Response models are also exercised by FastAPI; the static parity gate
        # checks all new operations. Verify the schemas are in the bundled spec.
        assert contract["paths"][path][method]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "WRONG"},
        {"aud": "another-app"},
        {"iss": "https://attacker.test"},
        {"exp": 1},
    ],
)
def test_invalid_signed_identity_never_replaces_active_connection(ai_env, claims):
    client, headers, _runtime, provider, _ = ai_env
    assert sign_in(ai_env)[0].status_code == 200
    before = client.get("/api/v1/ai/chatgpt", headers=headers).json()["activeProfileId"]
    provider.claims = claims
    assert sign_in(ai_env)[0].status_code == 403
    assert (
        client.get("/api/v1/ai/chatgpt", headers=headers).json()["activeProfileId"]
        == before
    )


def test_declined_scope_requires_permission_no_provider_inference(ai_env):
    client, headers, _runtime, provider, _ = ai_env
    provider.scopes = "openid profile email"
    assert sign_in(ai_env)[0].status_code == 200
    status = client.get("/api/v1/ai/chatgpt", headers=headers).json()
    assert (
        status["profiles"][0]["connected"] and not status["profiles"][0]["canGenerate"]
    )
    assert (
        client.post("/api/v1/ai/week-plans", headers=headers, json=REQUEST).status_code
        == 403
    )
    assert not any(str(r.url).endswith("/responses") for r in provider.requests)


def test_bad_signature_and_revoked_up_session_cannot_complete_oauth(ai_env):
    client, headers, _runtime, provider, _user = ai_env
    provider.bad_signature = True
    assert sign_in(ai_env)[0].status_code == 403
    assert (
        client.get("/api/v1/ai/chatgpt", headers=headers).json()["activeProfileId"]
        is None
    )
    response = client.post("/api/v1/ai/chatgpt/connect", headers=headers, json={})
    state = parse_qs(urlsplit(response.json()["authorizationUrl"]).query)["state"][0]
    assert (
        client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN}).status_code
        == 204
    )
    assert (
        client.get(
            "/api/v1/ai/chatgpt/callback",
            params={"state": state, "code": "FAKE_CODE", "client_id": "oaiapp_fixture"},
        ).status_code
        == 401
    )


def test_terminal_refresh_clears_tokens_but_preserves_registration(ai_env):
    client, headers, runtime, provider, user = ai_env
    sign_in(ai_env)
    with runtime.vault.locked():
        document = runtime.vault.load(user)
        runtime.vault.profile(document)["expires_at"] = 0
        runtime.vault.save(user, document)
    provider.refresh_error = "invalid_grant"
    assert client.get("/api/v1/ai/models", headers=headers).status_code == 403
    status = client.get("/api/v1/ai/chatgpt", headers=headers).json()
    assert not status["profiles"][0]["connected"]
    with runtime.vault.locked():
        assert runtime.vault.load(user)["profiles"][0]["client_id"] == "oaiapp_fixture"


def test_refresh_rotates_once_and_disconnect_retains_registration(ai_env):
    client, headers, runtime, provider, user_id = ai_env
    sign_in(ai_env)
    with runtime.vault.locked():
        doc = runtime.vault.load(user_id)
        old = doc["profiles"][0]["refresh_token"]
        doc["profiles"][0]["expires_at"] = 0
        runtime.vault.save(user_id, doc)
    runtime.models(user_id)
    runtime.models(user_id)
    with runtime.vault.locked():
        doc = runtime.vault.load(user_id)
        profile = runtime.vault.profile(doc)
        assert profile["refresh_token"] != old
        assert provider.token_number == 2
    provider.revocation_error = True
    response = client.delete("/api/v1/ai/chatgpt/" + profile["id"], headers=headers)
    assert response.json() == {"remoteRevoked": False}
    with runtime.vault.locked():
        saved = runtime.vault.load(user_id)
        assert saved["active"] is None
        assert "access_token" not in saved["profiles"][0]
        assert saved["profiles"][0]["client_id"] == "oaiapp_fixture"


def test_generate_is_private_validated_draft_and_requires_explicit_accept(
    ai_env, db, caplog
):
    client, headers, _runtime, provider, _ = ai_env
    sign_in(ai_env)
    with caplog.at_level(logging.INFO):
        response = client.post("/api/v1/ai/week-plans", headers=headers, json=REQUEST)
    assert response.status_code == 201, response.text
    plan = response.json()["plan"]
    assert plan["status"] == "draft" and plan["source"] == "official-connector"
    assert db.scalar(select(func.count()).select_from(Task)) == 0
    assert db.scalar(select(func.count()).select_from(Event)) == 0
    request = next(r for r in provider.requests if str(r.url).endswith("/responses"))
    sent = json.loads(request.content)
    assert sent["store"] is False and sent["stream"] is True
    assert (
        not {"max_output_tokens", "temperature", "previous_response_id", "tools"}
        & sent.keys()
    )
    assert sent["text"]["format"]["strict"] is True
    Draft202012Validator.check_schema(sent["text"]["format"]["schema"])
    encoded = json.dumps(sent, ensure_ascii=False)
    assert REQUEST["requestText"] in encoded
    assert "PRIVATE_FOCUS" not in encoded and "PRIVATE_NOTES" not in encoded
    assert (
        "PRIVATE_ACCESS" not in caplog.text
        and REQUEST["requestText"] not in caplog.text
    )
    usage = next(r.up_request for r in caplog.records if r.name == "up.ai")
    assert usage == {
        "event": "ai.response.completed",
        "provider": "chatgpt",
        "model": "fixture-model",
        "input_tokens": 20,
        "output_tokens": 30,
    }
    accepted = client.post(
        response.headers["location"] + ":accept",
        headers={
            **headers,
            "If-Match": response.headers["etag"],
            "Idempotency-Key": "ai-confirm",
        },
        json={"acceptAll": True},
    )
    assert accepted.status_code == 200, accepted.text
    assert db.scalar(select(func.count()).select_from(Task)) == 1
    replay = client.post(
        response.headers["location"] + ":accept",
        headers={
            **headers,
            "If-Match": response.headers["etag"],
            "Idempotency-Key": "ai-confirm",
        },
        json={"acceptAll": True},
    )
    assert replay.json() == accepted.json()


@pytest.mark.parametrize(
    "failure", ["http-limit", "limit", "incomplete", "timeout", "json", "overlap"]
)
def test_provider_failures_never_create_partial_plans_or_actuals(ai_env, db, failure):
    client, headers, _runtime, provider, _ = ai_env
    sign_in(ai_env)
    if failure == "http-limit":
        provider.status = 429
    elif failure in {"limit", "incomplete", "timeout"}:
        provider.event = failure
    elif failure == "json":
        provider.text = '{"items": []}'
    elif failure == "overlap":
        client.post(
            "/api/v1/events",
            headers=headers,
            json={
                "title": "Fixed",
                "startAt": "2026-12-14T02:00:00Z",
                "endAt": "2026-12-14T03:00:00Z",
            },
        )
    response = client.post("/api/v1/ai/week-plans", headers=headers, json=REQUEST)
    assert response.status_code in {422, 429, 503}, response.text
    assert "PRIVATE_PROVIDER_DIAGNOSTIC" not in response.text
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0
    assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_context_lock_released_during_network_and_stale_result_is_not_saved(
    ai_env, engine, db
):
    client, headers, _runtime, provider, user_id = ai_env
    sign_in(ai_env)

    def changed(_):
        with engine.begin() as connection:
            connection.execute(text("SET LOCAL lock_timeout = '500ms'"))
            connection.execute(
                update(PlanningContext)
                .where(PlanningContext.user_id == user_id)
                .values(revision=PlanningContext.revision + 1)
            )

    provider.on_generate = changed
    result = client.post("/api/v1/ai/week-plans", headers=headers, json=REQUEST)
    assert result.status_code == 409, result.text
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


@pytest.mark.parametrize("consent", [False, 1, "true", None])
def test_consent_is_explicit_and_unconnected_tracking_still_works(ai_env, consent):
    client, headers, _runtime, provider, _ = ai_env
    response = client.post(
        "/api/v1/ai/week-plans",
        headers=headers,
        json={**REQUEST, "shareContext": consent},
    )
    assert response.status_code == 422
    assert not provider.requests
    assert (
        client.post(
            "/api/v1/tasks", headers=headers, json={"title": "No AI needed"}
        ).status_code
        == 201
    )


def test_local_guard_origin_and_owner_isolate_connections(ai_env):
    client, headers, runtime, _provider, _ = ai_env
    sign_in(ai_env)
    profile = client.get("/api/v1/ai/chatgpt", headers=headers).json()[
        "activeProfileId"
    ]
    from test_reusable import other_auth

    other = {**other_auth(client), "Origin": ORIGIN}
    assert client.get("/api/v1/ai/chatgpt", headers=other).json()["profiles"] == []
    assert (
        client.post(
            "/api/v1/ai/chatgpt/select", headers=other, json={"profileId": profile}
        ).status_code
        == 404
    )
    assert (
        client.delete("/api/v1/ai/chatgpt/" + profile, headers=other).status_code == 404
    )
    assert (
        client.post(
            "/api/v1/ai/chatgpt/connect",
            headers={**headers, "Origin": "https://other.test"},
            json={},
        ).status_code
        == 403
    )
    runtime.enabled = False
    assert client.get("/api/v1/ai/chatgpt", headers=headers).json()["enabled"] is False
    assert (
        client.post("/api/v1/ai/week-plans", headers=headers, json=REQUEST).status_code
        == 503
    )
    assert (
        client.post(
            "/api/v1/week-plans", headers=headers, json=REQUEST["plan"]
        ).status_code
        == 201
    )
