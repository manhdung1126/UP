"""Black-box deployment and restart check. State contains credentials: keep private."""

import argparse
import hashlib
import json
import os
import secrets
import time
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import httpx


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def checked(response, status=200):
    if response.status_code != status:
        # Never include login bodies, tokens or request credentials in CI output.
        raise AssertionError(
            f"{response.request.method} {response.request.url.path}: "
            f"expected {status}, got {response.status_code}"
        )
    return response


def run(args):
    with httpx.Client(base_url=args.base_url, timeout=15) as client:
        for attempt in range(60):
            try:
                if client.get("/healthz").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise AssertionError("Deployment did not become healthy within 60s")

        if args.verify_state:
            state = json.loads(args.verify_state.read_text())
        else:
            state = {
                "email": f"deployment-{uuid4()}@example.test",
                "password": secrets.token_urlsafe(24),
            }
            checked(
                client.post(
                    "/api/v1/auth/register",
                    json={**state, "displayName": "Deployment check"},
                ),
                201,
            )

        login = checked(
            client.post(
                "/api/v1/auth/login",
                json={"email": state["email"], "password": state["password"]},
            )
        ).json()
        client.headers["Authorization"] = "Bearer " + login["accessToken"]

        if not args.verify_state:
            today = date.today()
            monday = today + timedelta(days=7 - today.weekday())
            plan = checked(
                client.post(
                    "/api/v1/week-plans",
                    json={
                        "weekStart": monday.isoformat(),
                        "mode": "mock",
                        "goals": {
                            "focus": "Deployment check",
                            "workoutDaysPerWeek": 3,
                            "maxStudyHoursPerDay": 4,
                        },
                    },
                ),
                201,
            )
            path = plan.headers["location"]
            headers = {
                "If-Match": plan.headers["etag"],
                "Idempotency-Key": "deployment-" + uuid4().hex,
            }
            accepted = checked(
                client.post(path + ":accept", headers=headers, json={"acceptAll": True})
            )
            body = accepted.json()
            assert body["status"] == "accepted" and body["acceptedCount"] == 3
            assert len(body["createdResources"]) == 4
            replay = checked(
                client.post(path + ":accept", headers=headers, json={"acceptAll": True})
            )
            assert replay.json() == body
            assert replay.headers["etag"] == accepted.headers["etag"]
            state["snapshots"] = {}
            for resource in [{"resourceUri": path}, *body["createdResources"]]:
                uri = resource["resourceUri"]
                value = checked(client.get(uri)).json()
                if resource.get("kind") == "workout":
                    assert value["status"] == "planned"
                    assert value["sets"] == [] and value["startedAt"] is None
                if resource.get("kind") == "meal":
                    assert value["status"] == "planned"
                state["snapshots"][uri] = digest(value)
            # Recompute the same schedule from persisted resources after restart.
            timeline_uri = f"/api/v1/timeline?fromDate={monday}&toDate={monday + timedelta(days=1)}"
            timeline = checked(client.get(timeline_uri)).json()
            assert {b["kind"] for b in timeline["blocks"]} == {
                "event",
                "workout",
                "meal",
            }
            assert len(timeline["blocks"]) == 3 and timeline["contextRevision"] == 1
            assert {b["resourceUri"] for b in timeline["blocks"]} == {
                r["resourceUri"]
                for r in body["createdResources"]
                if "/tasks/" not in r["resourceUri"]
            }
            state["snapshots"][timeline_uri] = digest(timeline)
            # os.open sets restrictive permissions before writing credentials.
            fd = os.open(args.write_state, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump(state, handle)
        else:
            for uri, expected in state["snapshots"].items():
                assert digest(checked(client.get(uri)).json()) == expected, uri

        print(
            json.dumps(
                {
                    "phase": "after-restart" if args.verify_state else "before-restart",
                    "passed": True,
                    "persistedResources": len(state["snapshots"]),
                    "freshLogin": True,
                }
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write-state", type=Path)
    mode.add_argument("--verify-state", type=Path)
    run(parser.parse_args())
