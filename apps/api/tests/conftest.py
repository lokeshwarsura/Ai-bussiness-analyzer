"""Test set-up. Tests use a real Postgres and the same restricted roles as
production, so the isolation rules are tested for real.

Set TEST_DB_NAME to run several groups of tests at the same time.
"""

import dataclasses
import os

HOST = os.environ.get("TEST_DB_HOST", "127.0.0.1:55432")
NAME = os.environ.get("TEST_DB_NAME", "analyzer_test")
SECRET = "test-only-secret-test-only-secret-1234"
ISSUER = "http://test/auth/v1"
os.environ.update(
    ENVIRONMENT="test",
    OWNER_DATABASE_URL=f"postgresql+psycopg://postgres:local-only-owner@{HOST}/{NAME}",
    DATABASE_URL=f"postgresql+psycopg://analyzer_app:local-only-app@{HOST}/{NAME}",
    WORKER_DATABASE_URL=f"postgresql+psycopg://analyzer_worker:local-only-worker@{HOST}/{NAME}",
    AUTH_ISSUER=ISSUER,
    AUTH_JWT_SECRET=SECRET,
)
os.environ.pop("AUTH_DATABASE_URL", None)
os.environ.pop("ANTHROPIC_API_KEY", None)  # no test may reach the model provider

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.demo  # noqa: E402, F401
from app.analytics.minimums import MINIMUMS  # noqa: E402
from app.auth import identity  # noqa: E402
from app.core import setup_db  # noqa: E402
from app.metrics import remembered  # noqa: E402
from tests.helpers import Person  # noqa: E402

OWNER = f"postgresql://postgres:local-only-owner@{HOST}"


@pytest.fixture(scope="session")
def database() -> str:
    if not NAME.startswith("analyzer_test"):
        raise RuntimeError("Tests drop their database, so its name must start with analyzer_test.")
    with psycopg.connect(f"{OWNER}/postgres", autocommit=True) as connection:
        connection.execute("select pg_advisory_lock(1)")  # roles are shared between databases
        connection.execute(f"drop database if exists {NAME} with (force)")
        connection.execute(f"create database {NAME}")
        setup_db.main()
    return f"{OWNER}/{NAME}"


@pytest.fixture
def owner_sql(database: str):
    """A connection that ignores row-level security, for checking the truth."""
    with psycopg.connect(database, autocommit=True) as connection:
        yield connection


@pytest.fixture
def client(owner_sql) -> TestClient:
    from app.main import app

    owner_sql.execute("truncate organisation, app_user, audit_log restart identity cascade")
    identity._seen.clear()
    remembered.MEMORY.clear()
    return TestClient(app)


@pytest.fixture
def person(client: TestClient):
    return lambda email: Person(client, email)


@pytest.fixture
def asha(person) -> Person:
    return person("asha@example.com")


@pytest.fixture
def ben(person) -> Person:
    return person("ben@example.com")


@pytest.fixture
def shop(asha: Person) -> str:
    return asha.create_company("Asha's Shop")


@pytest.fixture
def minimum():
    """Lowers a minimum, so that a test can stay small enough to check by hand."""
    before = dataclasses.asdict(MINIMUMS)

    def change(**values: int) -> None:
        for name, value in values.items():
            assert name in before
            object.__setattr__(MINIMUMS, name, value)
        remembered.MEMORY.clear()

    yield change
    for name, value in before.items():
        object.__setattr__(MINIMUMS, name, value)
