from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from app.models import Base, IdempotencyRecord, Task, User, now
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session


def test_postgresql_migration_upgrade_downgrade_and_upgrade(
    engine, monkeypatch, client
):
    # conftest refuses destructive setup unless the URL explicitly names a *_test database.
    url = engine.url.render_as_string(hide_password=False)
    assert engine.url.database.endswith("_test")
    monkeypatch.setenv("UP_DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        Base.metadata.drop_all(connection)
    command.stamp(config, "base")
    command.upgrade(config, "0001")
    assert client.get("/healthz").status_code == 200
    not_ready = client.get("/ready")
    command.upgrade(config, "0002")
    assert client.get("/ready").status_code == 503
    command.upgrade(config, "head")
    assert client.get("/ready").json() == {"status": "ready"}
    assert not_ready.status_code == 503
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
    command.check(config)
    user_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add(
            User(
                id=user_id,
                email="migration@example.test",
                display_name="Migration",
                password_hash="test-only",
            )
        )
        session.flush()
        session.add(Task(user_id=user_id, title="Preserve across 0002 rollback"))
        session.add(
            IdempotencyRecord(
                user_id=user_id,
                scope="migration",
                key="key",
                fingerprint="0" * 64,
                response_body={},
                response_etag='"1"',
                expires_at=now() + timedelta(hours=24),
            )
        )
    with pytest.raises(RuntimeError, match="Confirmation data exists"):
        command.downgrade(config, "0001")
    with Session(engine) as session, session.begin():
        assert session.scalar(select(Task)).title == "Preserve across 0002 rollback"
        record = session.scalar(select(IdempotencyRecord))
        assert record is not None
        session.delete(record)
    command.downgrade(config, "0001")
    command.upgrade(config, "head")
    with Session(engine) as session:
        assert session.scalar(select(Task)).title == "Preserve across 0002 rollback"
    with engine.begin() as connection:
        connection.execute(Task.__table__.delete())
        connection.execute(User.__table__.delete())
    command.downgrade(config, "base")
    assert set(Base.metadata.tables).isdisjoint(inspect(engine).get_table_names())
    command.upgrade(config, "head")
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
