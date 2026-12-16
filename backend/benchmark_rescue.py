"""Short serial benchmark: three pure baselines and ten independent HTTP cases.

This is a smoke measurement, not a capacity test or a historical reproduction.
Run with nice 10 and an otherwise idle single-worker local demo.
"""

import argparse
import json
import math
import platform
import secrets
import statistics
import time
from datetime import datetime, timedelta
from datetime import time as clock
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from app.repair import Activity, Variant, solve
from check_deployment import checked


def percentiles(values):
    return {
        "samples": len(values),
        "p50Ms": round(statistics.median(values), 3),
        "p95Ms": round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    day = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)

    def at(h, m=0):
        return datetime.combine(day, clock(h, m), ZoneInfo("Asia/Ho_Chi_Minh"))

    full = Variant("keep", 75, 0, {})
    short = Variant("short", 35, 1, {})
    meal = Variant("keep", 30, 0, {})
    quick = Variant("quick", 10, 1, {})
    a = Activity(
        "workout", "workout", at(17), at(18, 15), at(6), at(22), True, (full, short)
    )
    b = Activity("meal", "meal", at(18), at(18, 30), at(6), at(22), True, (meal, quick))
    cases = [
        ([a, b], [(at(16, 45), at(19, 15))], [(at(17), at(18, 30))]),
        ([a, b], [(at(15), at(22))], [(at(17), at(18, 30))]),
        ([a, b], [(at(16), at(16, 10))], [(at(17), at(18, 30))]),
    ]
    engine = {}
    for name, strategies in [
        ("selective", ("selective",)),
        ("full", ("full",)),
        ("hybrid", ("selective", "full")),
    ]:
        start = time.perf_counter()
        samples, found = [], [False] * len(cases)
        while time.perf_counter() - start < 5:
            for i, (activities, windows, fixed) in enumerate(cases):
                tick = time.perf_counter()
                result, _ = solve(activities, windows, fixed, strategies=strategies)
                samples.append((time.perf_counter() - tick) * 1000)
                found[i] = bool(result)
        engine[name] = {
            **percentiles(samples),
            "elapsedSeconds": round(time.perf_counter() - start, 3),
            "casesFound": found,
        }
    generate, apply = [], []
    elapsed = time.perf_counter()
    with httpx.Client(base_url=args.base_url, timeout=15) as client:
        for n in range(11):  # one unrecorded warmup, then ten independent owners
            credentials = {
                "email": f"bench-{uuid4()}@example.test",
                "password": secrets.token_urlsafe(20),
            }
            checked(
                client.post(
                    "/api/v1/auth/register",
                    json={**credentials, "displayName": "Short benchmark"},
                ),
                201,
            )
            token = checked(client.post("/api/v1/auth/login", json=credentials)).json()[
                "accessToken"
            ]
            client.headers["Authorization"] = "Bearer " + token
            checked(
                client.put(
                    "/api/v1/nutrition-profile",
                    json={
                        "age": 21,
                        "sex": "male",
                        "heightCm": 172,
                        "weightKg": 68,
                        "activityLevel": "moderate",
                        "goal": "maintain",
                    },
                )
            )
            exercise_id = checked(client.get("/api/v1/exercises")).json()["items"][0][
                "id"
            ]
            routine = checked(
                client.post(
                    "/api/v1/workout-routines",
                    json={
                        "title": "75/35 routine",
                        "estimatedDurationMinutes": 75,
                        "shortDurationMinutes": 35,
                        "exercises": [
                            {
                                "exerciseId": exercise_id,
                                "sets": 3,
                                "reps": 10,
                                "essential": True,
                                "minimumSets": 2,
                            }
                        ],
                    },
                ),
                201,
            )
            template = {
                "title": "Lunch",
                "mealType": "lunch",
                "estimatedDurationMinutes": 30,
                "estimatedCostVnd": 50000,
                "items": [
                    {"foodId": "1a2b3c4d-1111-4a2b-8c3d-000000000101", "servings": 1.5}
                ],
            }
            lunch = checked(client.post("/api/v1/meal-templates", json=template), 201)
            quick_meal = checked(
                client.post(
                    "/api/v1/meal-templates",
                    json={
                        **template,
                        "title": "Quick",
                        "estimatedDurationMinutes": 10,
                        "estimatedCostVnd": 20000,
                    },
                ),
                201,
            )
            w = checked(
                client.post(
                    routine.headers["location"] + ":schedule",
                    headers={"If-Match": '"1"'},
                    json={"scheduledAt": at(17).isoformat()},
                ),
                201,
            ).json()
            m = checked(
                client.post(
                    lunch.headers["location"] + ":schedule",
                    headers={"If-Match": '"1"'},
                    json={"scheduledAt": at(18).isoformat()},
                ),
                201,
            ).json()
            checked(
                client.post(
                    "/api/v1/events",
                    json={
                        "title": "Fixed",
                        "startAt": at(17).isoformat(),
                        "endAt": at(18, 30).isoformat(),
                    },
                ),
                201,
            )
            body = {
                "activityIds": ["workout:" + w["id"], "meal:" + m["id"]],
                "availability": [
                    {"startAt": at(16, 45).isoformat(), "endAt": at(19, 15).isoformat()}
                ],
                "allowMoveWorkout": True,
                "allowMoveMeal": True,
                "allowShortWorkout": True,
                "allowReplaceMeal": True,
                "mealTemplateIds": [quick_meal.json()["id"]],
            }
            tick = time.perf_counter()
            proposal = checked(client.post("/api/v1/rescue-proposals", json=body), 201)
            ms = (time.perf_counter() - tick) * 1000
            if n:
                generate.append(ms)
            tick = time.perf_counter()
            checked(
                client.post(
                    proposal.headers["location"] + ":apply",
                    headers={
                        "If-Match": proposal.headers["etag"],
                        "Idempotency-Key": uuid4().hex,
                    },
                    json={"optionId": proposal.json()["proposal"]["options"][0]["id"]},
                )
            )
            if n:
                apply.append((time.perf_counter() - tick) * 1000)
            time.sleep(0.2)
    result = {
        "machine": platform.platform(),
        "python": platform.python_version(),
        "clientConcurrency": 1,
        "apiWorkers": 1,
        "pureEngine": engine,
        "http": {
            "generate": percentiles(generate),
            "apply": percentiles(apply),
            "fixtureAndWarmupIncludedElapsedSeconds": round(
                time.perf_counter() - elapsed, 3
            ),
            "unexpectedErrors": 0,
        },
        "limits": "Three tiny pure fixtures, repeated for 5 seconds per baseline; ten independent HTTP samples after one warmup. No production capacity or historical 61/240-case reproduction claim.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
