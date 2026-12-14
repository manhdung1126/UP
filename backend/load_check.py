"""Short mixed HTTP load check on a disposable PostgreSQL *_test database.

Default estimate: 20-30 seconds including setup; 1 then 3 clients, 5 seconds
per case, one API worker, one repetition, 0.2 second pacing per client cycle.
No changes to demo/user databases. This is a development smoke budget, not a
production SLO/capacity claim. It requires no Docker when --local-demo is used.
"""

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from app.seed import seed
from psycopg import sql
from recovery import connect
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]


def stats(samples):
    ordered = sorted(samples)
    return (
        {
            "samples": len(samples),
            "p50Ms": round(ordered[math.ceil(len(ordered) * 0.5) - 1], 3),
            "p95Ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
        }
        if ordered
        else {"samples": 0, "p50Ms": None, "p95Ms": None}
    )


def checked(response, expected=200):
    if response.status_code != expected:
        raise RuntimeError(
            f"Fixture request failed: {response.request.method} {response.request.url.path}: {response.status_code}"
        )
    return response


def owner(base, monday):
    client = httpx.Client(base_url=base, timeout=10)
    credentials = {
        "email": f"load-{uuid4()}@example.test",
        "password": secrets.token_urlsafe(24),
    }
    checked(
        client.post(
            "/api/v1/auth/register", json={**credentials, "displayName": "Load fixture"}
        ),
        201,
    )
    pair = checked(client.post("/api/v1/auth/login", json=credentials)).json()
    client.headers["Authorization"] = "Bearer " + pair["accessToken"]
    for i in range(10):
        checked(
            client.post(
                "/api/v1/tasks", json={"title": f"Load task {i}", "estimateMinutes": 30}
            ),
            201,
        )
    plan = checked(
        client.post(
            "/api/v1/week-plans",
            json={
                "weekStart": monday,
                "mode": "mock",
                "goals": {
                    "focus": "Load fixture",
                    "workoutDaysPerWeek": 3,
                    "maxStudyHoursPerDay": 4,
                },
            },
        ),
        201,
    )
    checked(
        client.post(
            plan.headers["location"] + ":accept",
            headers={"If-Match": plan.headers["etag"], "Idempotency-Key": uuid4().hex},
            json={"acceptAll": True},
        )
    )
    return client


def workload(client, date):
    next_day = (datetime.fromisoformat(date) + timedelta(days=1)).date().isoformat()
    return [
        ("GET tasks", "GET", "/api/v1/tasks?page=1&size=20", None, 200),
        (
            "GET timeline",
            "GET",
            f"/api/v1/timeline?fromDate={date}&toDate={next_day}&timezone=Asia%2FHo_Chi_Minh",
            None,
            200,
        ),
        (
            "GET nutrition-summary",
            "GET",
            f"/api/v1/nutrition-summary?date={date}",
            None,
            200,
        ),
        (
            "POST tasks",
            "POST",
            "/api/v1/tasks",
            {"title": "Synthetic load capture", "estimateMinutes": 15},
            201,
        ),
    ]


def run_client(client, operations, deadline, pacing):
    samples = []
    while time.monotonic() < deadline:
        for label, method, path, body, expected in operations:
            if time.monotonic() >= deadline:
                break
            tick = time.perf_counter()
            try:
                r = client.request(method, path, json=body)
                status = r.status_code
            except httpx.TransportError:
                status = 0
            samples.append(
                {
                    "operation": label,
                    "ms": (time.perf_counter() - tick) * 1000,
                    "status": status,
                    "expected": expected,
                }
            )
        time.sleep(pacing)
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-demo", action="store_true")
    parser.add_argument("--seconds", type=int, choices=range(5, 31), default=5)
    parser.add_argument("--clients", default="1,3")
    parser.add_argument("--p95-budget-ms", type=float, default=1500)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    levels = [int(value) for value in args.clients.split(",")]
    if (
        len(levels) > 3
        or not levels
        or any(n < 1 or n > 5 for n in levels)
        or args.p95_budget_ms <= 0
    ):
        parser.error(
            "At most three cases, 1-5 clients each; positive smoke budget required."
        )
    os.nice(10)
    print(
        f"Estimated budget: {sum(levels) * 2 + len(levels) * args.seconds + 5}s; serial cases, one API worker, no production traffic.",
        flush=True,
    )
    if args.local_demo:
        from demo.local import environment

        source = environment()["UP_DATABASE_URL"]
    else:
        source = os.environ.get("UP_TEST_DATABASE_URL", "")
        if not source or not make_url(source).database.endswith("_test"):
            raise RuntimeError(
                "UP_TEST_DATABASE_URL must name a dedicated *_test database."
            )
    database = "up_load_" + uuid4().hex[:10] + "_test"
    target = (
        make_url(source).set(database=database).render_as_string(hide_password=False)
    )
    clients = []
    process = None
    completed = False
    scratch = Path(tempfile.mkdtemp(prefix="up-load-"))
    output = {
        "status": "RUNNING",
        "protocol": "UP mixed HTTP smoke v1",
        "startedAt": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "libraryVersions": {
            name: importlib.metadata.version(name)
            for name in ["fastapi", "SQLAlchemy", "psycopg", "httpx"]
        },
        "sourceFingerprints": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT / "backend/app").glob("*.py"))
        },
        "python": platform.python_version(),
        "apiWorkers": 1,
        "repetitions": 1,
        "secondsPerCase": args.seconds,
        "pacingSeconds": 0.2,
        "p95BudgetMs": args.p95_budget_ms,
        "workload": "Each cycle: GET tasks, GET timeline, GET nutrition-summary, POST tasks. Each owner starts with 10 tasks and a confirmed three-domain mock plan. Warmup per endpoint excluded.",
        "cases": [],
        "limits": "Small synthetic dataset and low concurrency; development regression budget only. No production SLO or capacity claim.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with connect(source, "postgres") as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                sql.Identifier(database)
            )
        )
        try:
            env = {
                **os.environ,
                "UP_DATABASE_URL": target,
                "UP_JWT_SECRET": secrets.token_hex(32),
                "PYTHONPATH": str(ROOT / "backend"),
            }
            migration = subprocess.run(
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
                capture_output=True,
                check=False,
            )
            if migration.returncode:
                raise RuntimeError("Load fixture migration failed.")
            engine = create_engine(target)
            with Session(engine) as db, db.begin():
                seed(db)
            engine.dispose()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            base = f"http://127.0.0.1:{port}"
            log = (scratch / "api.log").open("w")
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
            with httpx.Client(base_url=base, timeout=2) as probe:
                for _ in range(80):
                    try:
                        if checked(probe.get("/ready")).json() == {"status": "ready"}:
                            break
                    except (httpx.TransportError, RuntimeError):
                        pass
                    if process.poll() is not None:
                        raise RuntimeError("Temporary API exited before readiness.")
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Temporary API readiness timed out.")
            today = datetime.now(UTC).date()
            monday = (today - timedelta(days=today.weekday())).isoformat()
            for count in levels:
                group = [owner(base, monday) for _ in range(count)]
                clients.extend(group)
                operations = [workload(client, monday) for client in group]
                for client, ops in zip(group, operations):
                    for label, method, path, body, expected in ops:
                        checked(client.request(method, path, json=body), expected)
                initial = [
                    checked(client.get("/api/v1/tasks?size=1")).json()["total"]
                    for client in group
                ]
                started = time.monotonic()
                deadline = started + args.seconds
                with ThreadPoolExecutor(max_workers=count) as pool:
                    futures = [
                        pool.submit(run_client, client, ops, deadline, 0.2)
                        for client, ops in zip(group, operations)
                    ]
                    samples = [row for future in futures for row in future.result()]
                elapsed = time.monotonic() - started
                errors = [r for r in samples if r["status"] != r["expected"]]
                latency = stats([r["ms"] for r in samples])
                case = {
                    "clients": count,
                    "elapsedSeconds": round(elapsed, 3),
                    "initialTaskCounts": initial,
                    **latency,
                    "requestsPerSecondIncludingPacing": round(
                        len(samples) / elapsed, 3
                    ),
                    "unexpectedErrors": len(errors),
                    "errorRate": round(len(errors) / len(samples), 5) if samples else 1,
                    "byOperation": {
                        label: {
                            **stats(
                                [r["ms"] for r in samples if r["operation"] == label]
                            ),
                            "statuses": {
                                str(status): sum(
                                    r["operation"] == label and r["status"] == status
                                    for r in samples
                                )
                                for status in sorted(
                                    {
                                        r["status"]
                                        for r in samples
                                        if r["operation"] == label
                                    }
                                )
                            },
                        }
                        for label in sorted({r["operation"] for r in samples})
                    },
                }
                case["withinDevelopmentBudget"] = (
                    bool(samples)
                    and not errors
                    and {row[0] for row in operations[0]} == set(case["byOperation"])
                    and all(
                        row["p95Ms"] <= args.p95_budget_ms
                        for row in case["byOperation"].values()
                    )
                )
                output["cases"].append(case)
                args.output.write_text(
                    json.dumps(output, indent=2) + "\n"
                )  # checkpoint after every case
            output["status"] = (
                "PASS"
                if all(c["withinDevelopmentBudget"] for c in output["cases"])
                else "FAIL"
            )
            output["finishedAt"] = datetime.now(UTC).isoformat()
            completed = True
        finally:
            for client in clients:
                client.close()
            if process:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                log.close()
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            if completed:
                (scratch / "api.log").unlink(missing_ok=True)
                scratch.rmdir()
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))
    if output["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
