import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from app.models import MealLog, WorkoutSet
from local_api_fixture import serve
from mcp_server import Server
from sqlalchemy import func, select
from test_rescue import golden
from test_reusable import other_auth

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "scopes",
    [["context:read"], ["proposal:create"], ["context:read", "proposal:create"]],
)
def test_scoped_token_cannot_apply_write_or_escalate(client, auth, scopes):
    response = client.post(
        "/api/v1/auth/tool-token", headers=auth, json={"scopes": scopes}
    )
    assert response.status_code == 200
    limited = {"Authorization": "Bearer " + response.json()["accessToken"]}
    assert client.get(
        "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-15", headers=limited
    ).status_code == (200 if "context:read" in scopes else 403)
    for method, path, body in [
        ("POST", "/api/v1/tasks", {"title": "Forbidden"}),
        (
            "POST",
            "/api/v1/auth/tool-token",
            {"scopes": ["context:read", "proposal:create"]},
        ),
        (
            "POST",
            f"/api/v1/rescue-proposals/{uuid4()}:apply",
            {"optionId": str(uuid4())},
        ),
        ("POST", "/api/v1/ai/chatgpt/connect", {}),
        ("GET", "/api/v1/users/me", None),
    ]:
        assert (
            client.request(method, path, headers=limited, json=body).status_code == 403
        )
    client.post("/api/v1/auth/logout", headers={"Origin": "http://testserver"})
    if "context:read" in scopes:
        assert (
            client.get(
                "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-15",
                headers=limited,
            ).status_code
            == 401
        )


def test_tool_owner_filter_and_unrecognized_scopes(client, auth):
    other = other_auth(client)
    client.post(
        "/api/v1/events",
        headers=other,
        json={
            "title": "OTHER_PRIVATE_EVENT",
            "startAt": "2026-12-14T02:00:00Z",
            "endAt": "2026-12-14T03:00:00Z",
        },
    )
    token = client.post(
        "/api/v1/auth/tool-token", headers=auth, json={"scopes": ["context:read"]}
    ).json()["accessToken"]
    result = client.get(
        "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-15",
        headers={"Authorization": "Bearer " + token},
    )
    assert result.status_code == 200 and "OTHER_PRIVATE_EVENT" not in result.text
    assert (
        client.post(
            "/api/v1/auth/tool-token", headers=auth, json={"scopes": ["proposal:apply"]}
        ).status_code
        == 422
    )


def test_stdio_mcp_client_lists_and_calls_three_tools_over_real_http(
    engine, tmp_path, db
):
    with (
        serve(engine.url.render_as_string(hide_password=False), tmp_path) as base,
        httpx.Client(base_url=base, timeout=10) as client,
    ):
        credentials = {
            "email": f"mcp-{uuid4()}@example.test",
            "password": "Mcp-test-password-2026",
            "displayName": "MCP test",
        }
        assert client.post("/api/v1/auth/register", json=credentials).status_code == 201
        login = client.post(
            "/api/v1/auth/login",
            json={k: credentials[k] for k in ["email", "password"]},
        ).json()
        auth = {"Authorization": "Bearer " + login["accessToken"]}
        body, workout, meal, _event = golden(client, auth)
        token = client.post(
            "/api/v1/auth/tool-token",
            headers=auth,
            json={"scopes": ["context:read", "proposal:create"]},
        ).json()
        path = tmp_path / "scoped-session.json"
        path.touch(mode=0o600)
        path.write_text(json.dumps({**token, "baseUrl": base}))
        day = body["availability"][0]["startAt"][:10]
        messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "up-independent-check", "version": "1"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_today_context", "arguments": {"date": day}},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "get_schedule_conflicts",
                    "arguments": {"date": day},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "create_rescue_proposal", "arguments": body},
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "apply_rescue_proposal", "arguments": {}},
            },
        ]
        child = subprocess.run(
            [sys.executable, "backend/mcp_server.py"],
            input="".join(json.dumps(r) + "\n" for r in messages),
            text=True,
            capture_output=True,
            cwd=ROOT,
            env={**os.environ, "UP_MCP_TOKEN_FILE": str(path)},
            timeout=25,
            check=True,
        )
        rows = {
            r["id"]: r for line in child.stdout.splitlines() if (r := json.loads(line))
        }
        assert rows[1]["result"]["protocolVersion"] == "2025-11-25"
        assert {t["name"] for t in rows[2]["result"]["tools"]} == {
            "get_today_context",
            "get_schedule_conflicts",
            "create_rescue_proposal",
        }
        assert not rows[3]["result"]["isError"] and not rows[4]["result"]["isError"]
        assert json.loads(rows[4]["result"]["content"][0]["text"])["conflicts"]
        assert not rows[5]["result"]["isError"]
        proposal = json.loads(rows[5]["result"]["content"][0]["text"])
        assert (
            proposal["status"] == "ready" and proposal["proposal"]["status"] == "draft"
        )
        assert rows[6]["error"]["code"] == -32602
        assert (
            client.get(workout.headers["location"], headers=auth).headers["etag"]
            == '"1"'
        )
        assert (
            client.get(meal.headers["location"], headers=auth).headers["etag"] == '"1"'
        )
        assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 0
        assert db.scalar(select(func.count()).select_from(MealLog)) == 0
        assert (
            "accessToken" not in child.stdout
            and token["accessToken"] not in child.stdout
        )


def test_mcp_requires_initialization_and_handles_core_offline(tmp_path, monkeypatch):
    server = Server()
    assert (
        server.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["error"][
            "code"
        ]
        == -32002
    )
    assert server.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "initialize",
            "params": {"protocolVersion": "2025-11-25", "clientInfo": {}},
        }
    )["result"]
    server.dispatch({"jsonrpc": "2.0", "method": "notifications/initialized"})
    path = tmp_path / "session.json"
    path.touch(mode=0o600)
    path.write_text(
        json.dumps(
            {"accessToken": "FAKE_SECRET_NEVER_LOG", "baseUrl": "http://127.0.0.1:1"}
        )
    )
    monkeypatch.setenv("UP_MCP_TOKEN_FILE", str(path))
    request = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "get_today_context", "arguments": {}},
    }
    result = server.dispatch(request)
    assert result["result"]["isError"] is True
    assert "FAKE_SECRET_NEVER_LOG" not in json.dumps(result)
    request["params"]["arguments"] = {"userId": str(uuid4())}
    assert server.dispatch(request)["result"]["isError"] is True
