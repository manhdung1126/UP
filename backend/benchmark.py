"""Small serial HTTP benchmark against a temporary one-worker API and *_test DB.

Example: .venv-up/bin/python backend/benchmark.py --seconds 5
At default settings: about 20 seconds including setup, 3 cases, 1 repetition.
Use --only timeline for a single 5-second case with 40 Events and a deliberately
large planned-workout snapshot. Run before/after with identical arguments.
"""

import argparse
import json
import math
import os
import platform
import secrets
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from run_tests import local_environment

ROOT = Path(__file__).resolve().parents[1]


def percentile(values, fraction):
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(5, 31), default=5)
    parser.add_argument("--only", choices=["core", "timeline"], default="core")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "reports/evidence/core/benchmark.json"
    )
    args = parser.parse_args()
    os.nice(10)
    case_count = 1 if args.only == "timeline" else 3
    print(
        f"Estimated wall time: {case_count * args.seconds + 5}s; {case_count} sequential cases, 1 client, 1 repetition.",
        flush=True,
    )
    env = local_environment("up_benchmark_test")
    env["UP_DATABASE_URL"] = env["UP_TEST_DATABASE_URL"]
    env["UP_JWT_SECRET"] = secrets.token_hex(32)
    env["PYTHONPATH"] = str(ROOT / "backend")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "backend/alembic.ini",
            "upgrade",
            "head",
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    subprocess.run([sys.executable, "-m", "app.seed"], cwd=ROOT, env=env, check=True)
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = port_socket.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    log_path = ROOT / ".local-demo/core-checkpoint/benchmark-api.log"
    log_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with log_path.open("w") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.asgi:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--no-access-log",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            with httpx.Client(base_url=url, timeout=5) as client:
                for _ in range(40):
                    if process.poll() is not None:
                        raise RuntimeError(
                            "Temporary API exited; inspect benchmark-api.log."
                        )
                    try:
                        if client.get("/ready").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError("Temporary API was not ready within 8 seconds.")
                credentials = {
                    "email": f"benchmark-{uuid4()}@example.test",
                    "password": secrets.token_urlsafe(24),
                    "displayName": "Benchmark",
                }
                client.post(
                    "/api/v1/auth/register", json=credentials
                ).raise_for_status()
                pair = client.post(
                    "/api/v1/auth/login",
                    json={k: credentials[k] for k in ("email", "password")},
                )
                pair.raise_for_status()
                client.headers["Authorization"] = "Bearer " + pair.json()["accessToken"]
                for index in range(10):
                    client.post(
                        "/api/v1/tasks",
                        json={
                            "title": f"Benchmark task {index}",
                            "estimateMinutes": 30,
                        },
                    ).raise_for_status()
                today = datetime.now(UTC).date()
                monday = today + timedelta(days=(7 - today.weekday()) % 7)
                body = {
                    "weekStart": monday.isoformat(),
                    "goals": {"focus": "Benchmark", "workoutDaysPerWeek": 3},
                }
                plan = client.post("/api/v1/week-plans", json=body)
                plan.raise_for_status()
                cases = [
                    ("GET", "/api/v1/tasks?page=1&size=20", None),
                    ("GET", plan.headers["location"], None),
                    ("POST", "/api/v1/week-plans", body),
                ]
                if args.only == "timeline":
                    from uuid import UUID

                    from app.models import Event, WorkoutSession
                    from sqlalchemy import create_engine
                    from sqlalchemy.orm import Session

                    user_id = UUID(client.get("/api/v1/users/me").json()["id"])
                    start_at = datetime.combine(monday, datetime.min.time(), tzinfo=UTC)
                    engine = create_engine(env["UP_DATABASE_URL"])
                    with Session(engine) as db, db.begin():
                        db.add_all(
                            [
                                Event(
                                    user_id=user_id,
                                    title=f"Timeline fixture {i}",
                                    start_at=start_at + timedelta(minutes=15 * i),
                                    end_at=start_at + timedelta(minutes=15 * i + 30),
                                )
                                for i in range(40)
                            ]
                        )
                        # Stress only the internal read interface: snapshots should
                        # never be fetched just to render titles and time windows.
                        db.add(
                            WorkoutSession(
                                user_id=user_id,
                                title="Large snapshot fixture",
                                status="planned",
                                source="week-plan",
                                scheduled_at=start_at,
                                estimated_duration_minutes=75,
                                planned_content={"fixture": "x" * 131072},
                            )
                        )
                    engine.dispose()
                    cases = [
                        (
                            "GET",
                            f"/api/v1/timeline?fromDate={monday}&toDate={monday + timedelta(days=1)}&timezone=UTC",
                            None,
                        )
                    ]
                results = []
                for method, path, payload in cases:
                    client.request(
                        method, path, json=payload
                    ).raise_for_status()  # warmup
                    durations, statuses = [], {}
                    start = time.perf_counter()
                    while time.perf_counter() - start < args.seconds:
                        at = time.perf_counter()
                        response = client.request(method, path, json=payload)
                        durations.append((time.perf_counter() - at) * 1000)
                        statuses[str(response.status_code)] = (
                            statuses.get(str(response.status_code), 0) + 1
                        )
                        # At most 2 requests/s: below the single-worker generation limit.
                        time.sleep(max(0, 0.5 - (time.perf_counter() - at)))
                    elapsed = time.perf_counter() - start
                    failures = sum(
                        n for code, n in statuses.items() if int(code) >= 400
                    )
                    results.append(
                        {
                            "method": method,
                            "path": path,
                            "samples": len(durations),
                            "elapsedSeconds": round(elapsed, 2),
                            "p50Ms": percentile(durations, 0.5),
                            "p95Ms": percentile(durations, 0.95),
                            "throughputRequestsPerSecond": round(
                                len(durations) / elapsed, 2
                            ),
                            "statusCounts": statuses,
                            "errorRate": failures / len(durations),
                            "expected409or412": 0,
                        }
                    )
                report = {
                    "checkedAt": datetime.now(UTC).isoformat(),
                    "machine": {
                        "platform": platform.platform(),
                        "architecture": platform.machine(),
                        "logicalCPUs": os.cpu_count(),
                        "python": platform.python_version(),
                    },
                    "protocol": {
                        "caseSeconds": args.seconds,
                        "repetitions": 1,
                        "concurrency": 1,
                        "apiWorkers": 1,
                        "clientPacingSeconds": 0.5,
                        "nice": os.getpriority(os.PRIO_PROCESS, 0),
                        "database": "up_benchmark_test",
                        "datasetPerUser": {
                            "tasks": 10,
                            "exerciseCatalog": 24,
                            "foodCatalog": 2,
                            "events": 40 if args.only == "timeline" else 0,
                            "plannedWorkouts": 1 if args.only == "timeline" else 0,
                            "workoutSnapshotBytes": 131072
                            if args.only == "timeline"
                            else 0,
                        },
                    },
                    "sourceCommit": subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
                    ).strip(),
                    "workingTreeDirty": bool(
                        subprocess.check_output(
                            ["git", "status", "--porcelain"], cwd=ROOT
                        )
                    ),
                    "scope": "Short paced loopback HTTP measurements, not saturation, production capacity or the plan's longer benchmark protocol. Timeline fixture includes a synthetic 128 KiB snapshot; observations do not establish a general speedup.",
                    "cases": results,
                }
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(
                    json.dumps(report, indent=2, ensure_ascii=False) + "\n"
                )
                print(json.dumps(results, indent=2))
                if any(r["errorRate"] for r in results):
                    raise RuntimeError("Benchmark returned unexpected HTTP failures.")
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
