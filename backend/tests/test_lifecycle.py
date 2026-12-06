from copy import deepcopy

import pytest
from app.compatibility import event_v1_to_v2, event_v2_to_v1


def test_event_version_adapter_keeps_v1_consumer_and_rolls_back_without_db_change(
    client, auth
):
    original = {
        "title": "Compatibility event",
        "startAt": "2026-12-07T02:00:00Z",
        "endAt": "2026-12-07T03:00:00Z",
    }
    response = client.post("/api/v1/events", headers=auth, json=original)
    assert response.status_code == 201
    v1 = response.json()
    before = deepcopy(v1)
    v2 = event_v1_to_v2(v1)
    assert v2["timeRange"] == {"startAt": v1["startAt"], "endAt": v1["endAt"]}
    assert "startAt" not in v2 and v1 == before
    assert event_v2_to_v1(v2) == v1
    # A hypothetical v2 consumer can schedule through the adapter into the real v1 API.
    v2_request = {
        "title": "From v2 adapter",
        "timeRange": {
            "startAt": "2026-12-08T02:00:00Z",
            "endAt": "2026-12-08T03:00:00Z",
        },
    }
    adapted = client.post(
        "/api/v1/events", headers=auth, json=event_v2_to_v1(v2_request)
    )
    assert adapted.status_code == 201
    assert event_v1_to_v2(adapted.json())["timeRange"] == v2_request["timeRange"]
    # Rollback: switch off the boundary adapter; existing v1 data/consumer is unchanged.
    read = client.get(response.headers["location"], headers=auth)
    assert read.json() == v1 and read.headers["etag"] == response.headers["etag"]
    assert client.get("/api/v2/events", headers=auth).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"startAt": "x", "timeRange": {}},
        {"timeRange": {"startAt": "x"}},
        {"timeRange": {"startAt": "x", "endAt": "y", "zone": "z"}},
    ],
)
def test_version_adapter_rejects_ambiguous_fields(payload):
    with pytest.raises(ValueError):
        event_v2_to_v1(payload)
