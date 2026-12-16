import os
import secrets
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from app.main import create_app
from app.seed import seed
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.errors import DuplicateDatabase
from recovery import backup, connect, rehearse
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def recovery_source():
    base = os.environ["UP_TEST_DATABASE_URL"]
    name = "up_recovery_" + uuid4().hex[:10] + "_test"
    url = make_url(base).set(database=name).render_as_string(hide_password=False)
    with connect(base, "postgres") as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                sql.Identifier(name)
            )
        )
        try:
            env = {**os.environ, "UP_DATABASE_URL": url}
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
                capture_output=True,
                check=True,
            )
            engine = create_engine(url)
            with Session(engine) as db, db.begin():
                seed(db)
            engine.dispose()
            yield url
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def test_binary_backup_restores_private_relations_and_fresh_login(
    recovery_source, tmp_path
):
    url = recovery_source
    credentials = {
        "email": "recovery@example.test",
        "password": "Recovery-test-only-2026",
    }
    secret = secrets.token_hex(32)
    app = create_app(url, secret)
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/auth/register",
                json={**credentials, "displayName": "Recovery fixture"},
            ).status_code
            == 201
        )
        token = client.post("/api/v1/auth/login", json=credentials).json()[
            "accessToken"
        ]
        headers = {"Authorization": "Bearer " + token}
        task = client.post(
            "/api/v1/tasks",
            headers=headers,
            json={"title": "Task preserved by recovery"},
        ).json()
        assert (
            client.post(
                "/api/v1/events",
                headers=headers,
                json={
                    "title": "Linked event",
                    "taskId": task["id"],
                    "startAt": "2026-12-14T05:00:00Z",
                    "endAt": "2026-12-14T05:30:00Z",
                },
            ).status_code
            == 201
        )
        meal = client.post(
            "/api/v1/meal-logs",
            headers=headers,
            json={
                "mealType": "lunch",
                "loggedAt": "2026-12-14T05:00:00Z",
                "items": [
                    {"foodId": "1a2b3c4d-1111-4a2b-8c3d-000000000101", "servings": 1.5}
                ],
            },
        ).json()
        assert meal["totalCaloriesKcal"] == 248
    app.state.engine.dispose()
    archive = tmp_path / "source.zip"
    saved = backup(url, archive)
    assert saved["tables"] == 23
    assert archive.stat().st_mode & 0o777 == 0o600
    assert Path(str(archive) + ".sha256").stat().st_mode & 0o777 == 0o600
    assert rehearse(url, archive)["allTableHashesMatch"] is True
    target = "up_recovered_test_" + uuid4().hex[:10]
    restored = rehearse(url, archive, target)
    assert restored["target"] == target and restored["rows"] == saved["rows"]
    assert (
        restored["restoredSessionsRevoked"] >= 1
        and restored["requiresFreshLogin"] is True
    )
    target_url = (
        make_url(url).set(database=target).render_as_string(hide_password=False)
    )
    try:
        restored_app = create_app(target_url, secret)
        with TestClient(restored_app) as client:
            assert (
                client.get(
                    "/api/v1/users/me", headers={"Authorization": "Bearer " + token}
                ).status_code
                == 401
            )
            pair = client.post("/api/v1/auth/login", json=credentials)
            assert pair.status_code == 200
            headers = {"Authorization": "Bearer " + pair.json()["accessToken"]}
            assert (
                client.get("/api/v1/tasks", headers=headers).json()["items"][0]["id"]
                == task["id"]
            )
            assert (
                client.get("/api/v1/meal-logs/" + meal["id"], headers=headers).json()[
                    "totalCaloriesKcal"
                ]
                == 248
            )
        restored_app.state.engine.dispose()
        with pytest.raises(DuplicateDatabase):
            rehearse(url, archive, target)  # CREATE must refuse this existing database.
        with connect(target_url) as db:
            assert db.execute("SELECT count(*) FROM tasks").fetchone()[0] == 1
    finally:
        with connect(url, "postgres") as admin:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))


def test_backup_refuses_a_destination_created_after_preflight(
    recovery_source, tmp_path, monkeypatch
):
    import recovery

    archive = tmp_path / "raced.zip"
    original = recovery.table_digest

    def concurrent_publication(*args, **kwargs):
        if not archive.exists():
            archive.write_bytes(b"Preserve this independently created archive")
        return original(*args, **kwargs)

    monkeypatch.setattr(recovery, "table_digest", concurrent_publication)
    with pytest.raises(FileExistsError):
        backup(recovery_source, archive)
    assert archive.read_bytes() == b"Preserve this independently created archive"
    assert archive.with_suffix(".zip.partial").exists()  # preserve checkpoint


def test_corrupt_archive_is_rejected_before_creating_a_database(
    recovery_source, tmp_path
):
    archive = tmp_path / "corrupt.zip"
    backup(recovery_source, archive)
    with connect(recovery_source, "postgres") as db:
        before = db.execute(
            "SELECT datname FROM pg_database ORDER BY datname"
        ).fetchall()
    archive.write_bytes(archive.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="checksum mismatch"):
        rehearse(recovery_source, archive)
    with connect(recovery_source, "postgres") as db:
        assert (
            db.execute("SELECT datname FROM pg_database ORDER BY datname").fetchall()
            == before
        )


def test_backup_refuses_overwrite_and_unrecognized_public_tables(
    recovery_source, tmp_path
):
    archive = tmp_path / "existing.zip"
    archive.write_bytes(b"existing checkpoint")
    with pytest.raises(ValueError, match="already exists"):
        backup(recovery_source, archive)
    assert archive.read_bytes() == b"existing checkpoint"
    with connect(recovery_source) as db:
        db.execute("CREATE TABLE unexpected_data (id integer PRIMARY KEY)")
    with pytest.raises(ValueError, match="Unexpected/missing public tables"):
        backup(recovery_source, tmp_path / "unexpected.zip")
    with connect(recovery_source) as db:
        assert (
            db.execute("SELECT to_regclass('public.unexpected_data')").fetchone()[0]
            is not None
        )
