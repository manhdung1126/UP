from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.models import Base


def test_postgresql_migration_upgrade_downgrade_and_upgrade(engine, monkeypatch):
    # conftest refuses destructive setup unless the URL explicitly names a *_test database.
    url = engine.url.render_as_string(hide_password=False)
    assert engine.url.database.endswith("_test")
    monkeypatch.setenv("UP_DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        Base.metadata.drop_all(connection)
    command.stamp(config, "base")
    command.upgrade(config, "head")
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
    command.check(config)
    command.downgrade(config, "base")
    assert set(Base.metadata.tables).isdisjoint(inspect(engine).get_table_names())
    command.upgrade(config, "head")
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
