from uuid import uuid4

from app.models import RefreshToken
from sqlalchemy import select


def sign_in(client):
    credentials = {
        "email": str(uuid4()) + "@example.test",
        "password": "browser-session-test-123",
        "displayName": "Browser",
    }
    assert client.post("/api/v1/auth/register", json=credentials).status_code == 201
    return client.post(
        "/api/v1/auth/login", json={k: credentials[k] for k in ["email", "password"]}
    )


def test_browser_session_rotates_httponly_cookie_and_logout_revokes_access(client):
    first = sign_in(client)
    cookie = first.headers["set-cookie"]
    assert (
        "HttpOnly" in cookie
        and "SameSite=strict" in cookie
        and "Path=/api/v1/auth" in cookie
    )
    original = client.cookies.get("up_refresh")
    renewed = client.post(
        "/api/v1/auth/session", headers={"Origin": "http://testserver"}
    )
    assert renewed.status_code == 200
    assert set(renewed.json()) == {"accessToken", "tokenType", "expiresIn"}
    assert original != client.cookies.get("up_refresh")
    auth = {"Authorization": "Bearer " + renewed.json()["accessToken"]}
    assert client.get("/api/v1/users/me", headers=auth).status_code == 200
    logout = client.post("/api/v1/auth/logout", headers={"Origin": "http://testserver"})
    assert logout.status_code == 204 and client.cookies.get("up_refresh") is None
    assert client.get("/api/v1/users/me", headers=auth).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/session", headers={"Origin": "http://testserver"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/logout", headers={"Origin": "http://testserver"}
        ).status_code
        == 204
    )


def test_cookie_endpoints_require_same_origin_without_consuming_cookie(client, db):
    sign_in(client)
    original = client.cookies.get("up_refresh")
    for path in ["/api/v1/auth/session", "/api/v1/auth/logout"]:
        for headers in [{}, {"Origin": "https://attacker.example"}, {"Origin": "null"}]:
            assert client.post(path, headers=headers).status_code == 403
    assert client.cookies.get("up_refresh") == original
    assert all(
        r.used_at is None and r.revoked_at is None
        for r in db.scalars(select(RefreshToken))
    )
    assert (
        client.post(
            "/api/v1/auth/session", headers={"Origin": "http://testserver"}
        ).status_code
        == 200
    )


def test_replayed_browser_cookie_revokes_family_and_clears_cookie(client):
    sign_in(client)
    original = client.cookies.get("up_refresh")
    renewed = client.post(
        "/api/v1/auth/session", headers={"Origin": "http://testserver"}
    )
    client.cookies.set(
        "up_refresh", original, domain="testserver.local", path="/api/v1/auth"
    )
    replay = client.post(
        "/api/v1/auth/session", headers={"Origin": "http://testserver"}
    )
    assert replay.status_code == 401 and client.cookies.get("up_refresh") is None
    assert (
        client.get(
            "/api/v1/users/me",
            headers={"Authorization": "Bearer " + renewed.json()["accessToken"]},
        ).status_code
        == 401
    )
