import json
import logging
from uuid import uuid4

from app.observability import RequestJsonFormatter


def test_request_records_use_route_templates_and_omit_query_and_body(
    client, auth, caplog
):
    marker = "PRIVATE_VALUE_MUST_NOT_APPEAR"
    identifier = str(uuid4())
    with caplog.at_level(logging.INFO, logger="up.requests"):
        response = client.get(
            f"/api/v1/meal-logs/{identifier}?secret={marker}", headers=auth
        )
        assert response.status_code == 404
        unknown = client.get("/" + marker)
        assert unknown.status_code == 404
    records = [r for r in caplog.records if r.name == "up.requests"]
    assert records
    rendered = "\n".join(RequestJsonFormatter().format(r) for r in records)
    assert marker not in rendered and identifier not in rendered
    assert auth["Authorization"] not in rendered
    rows = [json.loads(line) for line in rendered.splitlines()]
    assert rows[0]["route"] == "/api/v1/meal-logs/{id}"
    assert rows[0]["requestId"] == response.headers["x-request-id"]
    assert rows[0]["durationMs"] >= 0
    assert rows[1]["route"] == "unmatched"
    assert all(
        set(r)
        == {
            "timestamp",
            "event",
            "method",
            "route",
            "status",
            "durationMs",
            "requestId",
        }
        for r in rows
    )
