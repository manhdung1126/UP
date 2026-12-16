import logging
from uuid import uuid4

import jwt
from app.models import Task, WeekPlan
from sqlalchemy import func, select
from test_confirmation import accept, draft


def test_body_limit_covers_content_length_and_streaming_without_mutation(
    client, auth, db
):
    for content in [
        b'"' + b"x" * (256 * 1024) + b'"',
        iter([b'{"items":', b" " * (256 * 1024), b"[]}"]),
    ]:
        response = client.post(
            "/api/v1/week-plans",
            headers={**auth, "Content-Type": "application/json"},
            content=content,
        )
        assert response.status_code == 413
        assert response.headers["content-type"] == "application/problem+json"
        assert response.headers["cache-control"] == "private, no-store, no-transform"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-request-id"]
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_malformed_json_forbidden_fields_and_nonfinite_values_do_not_write(
    client, auth, db
):
    plan = draft(client, auth, mode="byoai-export")
    url = plan.headers["location"] + ":import"
    response = client.post(
        url,
        headers={**auth, "If-Match": '"1"', "Content-Type": "application/json"},
        content=b'{"items": [',
    )
    assert response.status_code == 422 and response.json()["errors"]
    from test_plans import REQUEST

    for goals in [
        {**REQUEST["goals"], "maxStudyHoursPerDay": float("inf")},
        {**REQUEST["goals"], "workoutDaysPerWeek": True},
    ]:
        import json

        result = client.post(
            "/api/v1/week-plans",
            headers={**auth, "Content-Type": "application/json"},
            content=json.dumps({**REQUEST, "goals": goals}),
        )
        assert result.status_code == 422
    result = client.post(
        "/api/v1/tasks",
        headers=auth,
        json={"title": "Try mass assignment", "userId": str(uuid4()), "version": 99},
    )
    assert result.status_code == 422
    assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_auth_claim_validation_and_no_private_cache_or_cors(client, auth):
    token = auth["Authorization"].split()[1]
    claims = jwt.decode(token, options={"verify_signature": False})
    for updates in [
        {"aud": "foreign"},
        {"iss": "foreign"},
        {"exp": 1},
        {"sub": str(uuid4())},
    ]:
        forged = jwt.encode(
            {**claims, **updates}, client.app.state.jwt_secret, algorithm="HS256"
        )
        assert (
            client.get(
                "/api/v1/users/me", headers={"Authorization": "Bearer " + forged}
            ).status_code
            == 401
        )
    response = client.get(
        "/api/v1/users/me", headers={**auth, "Origin": "https://untrusted.example"}
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store, no-transform"
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_request_logs_do_not_contain_tokens_credentials_or_prompts(
    client, auth, caplog
):
    marker = "PRIVATE_NOTE_MUST_NOT_BE_LOGGED"
    with caplog.at_level(logging.INFO, logger="up.requests"):
        from test_plans import REQUEST

        response = client.post(
            "/api/v1/week-plans",
            headers=auth,
            json={**REQUEST, "goals": {**REQUEST["goals"], "notes": marker}},
        )
        assert response.status_code == 201
        assert accept(client, auth, response).status_code == 200
    log = "\n".join(r.getMessage() for r in caplog.records if r.name == "up.requests")
    assert marker not in log and auth["Authorization"] not in log
    assert "POST /api/v1/week-plans" in log


def test_import_meal_allergy_unknown_and_dietary_restriction_fail_closed(client, auth):
    from test_confirmation import proposals

    items = proposals(draft(client, auth))
    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
        "allergies": ["peanut"],
    }
    first = client.put("/api/v1/nutrition-profile", headers=auth, json=profile)
    assert first.status_code == 200
    for restrictions in [
        profile,
        {**profile, "allergies": [], "dietaryRestrictions": ["vegan"]},
    ]:
        if restrictions != profile:
            assert (
                client.put(
                    "/api/v1/nutrition-profile",
                    headers={**auth, "If-Match": first.headers["etag"]},
                    json=restrictions,
                ).status_code
                == 200
            )
        exported = draft(client, auth, mode="byoai-export")
        response = client.post(
            exported.headers["location"] + ":import",
            headers={**auth, "If-Match": '"1"'},
            json={"items": items},
        )
        assert response.status_code == 422
