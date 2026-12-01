import os
import secrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Base
from app.seed import seed


@pytest.fixture(scope="session")
def engine():
    url = os.environ.get("UP_TEST_DATABASE_URL", "")
    if not url or not make_url(url).database.endswith("_test"):
        pytest.exit(
            "UP_TEST_DATABASE_URL must explicitly name a dedicated *_test database."
        )
    engine = create_engine(url, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(engine):
    names = ", ".join('"' + table.name + '"' for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE " + names + " RESTART IDENTITY CASCADE"))
    with Session(engine) as db, db.begin():
        seed(db)


@pytest.fixture
def client(engine):
    app = create_app(
        str(engine.url.render_as_string(hide_password=False)), secrets.token_hex(32)
    )
    with TestClient(app) as client:
        yield client
    app.state.engine.dispose()


@pytest.fixture
def db(engine):
    with Session(engine, expire_on_commit=False) as session:
        yield session
        session.rollback()


@pytest.fixture
def auth(client):
    email = f"{uuid4()}@example.test"
    password = "correct-horse-password"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "displayName": "Test Learner"},
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["accessToken"]}
