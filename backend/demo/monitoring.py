"""Trace local FastAPI probes without using the running server's rate limit."""

import json
import sys
import warnings
from contextlib import redirect_stdout
from tempfile import NamedTemporaryFile
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from app.main import create_app
from app.observability import configure_request_logging
from demo import local

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore", message=r"Using .*httpx.* with .*starlette.testclient.* is deprecated"
    )
    from fastapi.testclient import TestClient


def pause():
    if sys.stdin.isatty():
        input("\nNhấn Enter để tiếp tục…")


def probe(client, path, expected):
    response = client.get(path)
    body = response.json()
    print(f"GET {path:10} HTTP {response.status_code}   {body.get('detail') or body['status']}")
    if response.status_code != expected:
        sys.exit(f"Cần HTTP {expected}. Kiểm tra PostgreSQL và schema bằng 01-start.command.")


def trace(log, response, route, expected):
    rid = response.headers["X-Request-ID"]
    print(f"HTTP {response.status_code}   X-Request-ID: {rid}")
    log.seek(0)
    records = [json.loads(line) for line in log]
    (record,) = [row for row in records if row["requestId"] == rid]
    assert record["status"] == response.status_code == expected
    assert record["route"] == route and record["durationMs"] >= 0
    print("Log JSON khớp với header:")
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return records


def walkthrough(client, log):
    print("\n1  |  Monitoring · FastAPI TestClient + PostgreSQL local")
    probe(client, "/healthz", 200)
    probe(client, "/ready", 200)
    print("healthz: API còn phản hồi.   ready: truy vấn được schema cần thiết.")
    pause()

    print("\n2  |  Giả lập mất kết nối DB, không tắt PostgreSQL")
    with patch.object(client.app.state.engine, "connect", side_effect=SQLAlchemyError):
        probe(client, "/healthz", 200)
        probe(client, "/ready", 503)
    print("API vẫn sống nhưng chưa sẵn sàng. Bỏ giả lập, kiểm tra lại:")
    probe(client, "/ready", 200)
    pause()

    print("\n3  |  Truy vết truy cập bằng token không hợp lệ")
    key = str(uuid4())
    path = f"/api/v1/meal-logs/{key}"
    print("GET", path)
    response = client.get(
        path,
        headers={"Authorization": "Bearer DEMO_INVALID_TOKEN"},
        params={"note": "DEMO_PRIVATE_QUERY"},
    )
    log.seek(0)
    raw = log.read()
    assert not any(s in raw for s in (key, "DEMO_INVALID_TOKEN", "DEMO_PRIVATE_QUERY"))
    trace(log, response, "/api/v1/meal-logs/{id}", 401)
    print("401: xác thực thất bại. Log không chứa token mẫu, query hay UUID bữa ăn.")
    pause()

    print("\n4  |  Gửi dồn 31 POST /api/v1/week-plans không có token")
    route = "/api/v1/week-plans"
    responses = [client.post(route, json={}) for _ in range(31)]
    last = responses[-1]
    records = trace(log, last, route, 429)
    rows = [row for row in records if row["route"] == route]
    assert [row["requestId"] for row in rows] == [
        r.headers["X-Request-ID"] for r in responses
    ]
    assert len({row["requestId"] for row in rows}) == 31
    assert [row["status"] for row in rows] == [401] * 30 + [429]
    assert last.headers["Retry-After"] == "60"
    print("Log: 30 lần 401, lần 31 bị giới hạn (429). Retry-After: 60 giây.")
    print("Mỗi request có ID riêng. Log không định danh người gửi.")
    print("Log riêng của lần chạy:", log.name)


def main():
    started = local.ensure_postgres()
    try:
        env = local.environment()
        app = create_app(env["UP_DATABASE_URL"], env["UP_JWT_SECRET"])
        app.state.ai_queue_enabled = False
        try:
            with NamedTemporaryFile(
                mode="w+", dir=local.STATE, prefix="trace-", suffix=".jsonl", delete=False
            ) as log:
                with redirect_stdout(log):
                    configure_request_logging()
                with TestClient(app) as client:
                    walkthrough(client, log)
        finally:
            app.state.engine.dispose()
    finally:
        if started:
            local.run(
                [local.PG / "pg_ctl", "-D", local.DATA, "-m", "smart", "-t", "5", "-w", "stop"]
            )


if __name__ == "__main__":
    main()
