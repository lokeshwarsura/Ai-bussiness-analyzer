"""The set-up on a hosted database, where the owner is not a superuser and the
host offers the tables of `public` on the internet to roles of its own."""

import contextlib

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import setup_db
from app.core.config import Settings, get_settings, role_of
from tests.conftest import HOST, NAME, OWNER

HOSTED = f"{NAME}_hosted"
OWNER_ROLE, APP_ROLE, WORKER_ROLE = (f"{NAME}_{part}" for part in ("owner", "app", "worker"))
WEB_ROLE = "anon"  # the name Supabase gives to visitors who are not signed in


def address(role: str) -> str:
    return f"postgresql+psycopg://{role}:local-only-{role}@{HOST}/{HOSTED}"


@pytest.fixture
def hosted(monkeypatch: pytest.MonkeyPatch):
    """An empty database that looks like a new Supabase project."""

    def clean(connection: psycopg.Connection) -> None:
        connection.execute(f"drop database if exists {HOSTED} with (force)")
        for role in (APP_ROLE, WORKER_ROLE, OWNER_ROLE):
            connection.execute(f"drop role if exists {role}")

    with psycopg.connect(f"{OWNER}/postgres", autocommit=True) as connection:
        clean(connection)
        with contextlib.suppress(psycopg.errors.DuplicateObject, psycopg.errors.UniqueViolation):
            connection.execute(f"create role {WEB_ROLE} nologin")
        connection.execute(
            f"create role {OWNER_ROLE} login createrole createdb bypassrls"
            f" password 'local-only-{OWNER_ROLE}'"
        )
        connection.execute(f"create database {HOSTED} owner {OWNER_ROLE}")
        with psycopg.connect(f"{OWNER}/{HOSTED}", autocommit=True) as inside:
            inside.execute(f"grant usage on schema public to {WEB_ROLE}")
            for things in ("tables", "sequences", "functions"):
                inside.execute(
                    f"alter default privileges for role {OWNER_ROLE} in schema public"
                    f" grant all on {things} to {WEB_ROLE}"
                )
            monkeypatch.setenv("OWNER_DATABASE_URL", address(OWNER_ROLE))
            monkeypatch.setenv("DATABASE_URL", address(APP_ROLE))
            monkeypatch.setenv("WORKER_DATABASE_URL", address(WORKER_ROLE))
            get_settings.cache_clear()
            yield inside
        monkeypatch.undo()
        get_settings.cache_clear()
        clean(connection)


def test_an_owner_without_superuser_rights_can_set_up_the_database_twice(hosted):
    setup_db.main()
    setup_db.main()

    plain = address(APP_ROLE).replace("+psycopg", "")
    with psycopg.connect(plain) as connection:
        assert connection.execute("select count(*) from organisation").fetchone() == (0,)


def test_the_hosts_own_web_roles_get_nothing(hosted):
    setup_db.main()

    tables = hosted.execute(
        "select count(*), count(*) filter (where has_table_privilege(%s, oid,"
        " 'select, insert, update, delete, truncate'))"
        " from pg_class where relkind = 'r' and relnamespace = 'public'::regnamespace",
        (WEB_ROLE,),
    ).fetchone()
    assert tables[0] > 10
    assert tables[1] == 0
    assert hosted.execute(
        "select has_schema_privilege(%s, 'public', 'usage')", (WEB_ROLE,)
    ).fetchone() == (False,)


def test_rights_that_were_given_earlier_are_taken_back(hosted):
    setup_db.main()
    hosted.execute(f"grant select on organisation to {WEB_ROLE}")

    setup_db.main()

    assert hosted.execute(
        "select has_table_privilege(%s, 'organisation', 'select')", (WEB_ROLE,)
    ).fetchone() == (False,)


def test_the_password_does_not_reach_the_database_as_text(hosted, monkeypatch):
    """A host may write statements like `alter role` to its log."""
    hosted.execute(f"alter role {OWNER_ROLE} set log_statement to default")
    sent = []
    execute = psycopg.Connection.execute

    def record(self, query, *args, **kwargs):
        text = query if isinstance(query, str) else query.as_string(self)
        sent.append(text)
        return execute(self, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "execute", record)
    setup_db.main()

    assert any("password" in text for text in sent)
    assert not any(f"local-only-{APP_ROLE}" in text for text in sent)


def test_a_role_with_special_rights_is_refused(hosted):
    hosted.execute(f"create role {APP_ROLE} bypassrls")

    with pytest.raises(SystemExit, match=APP_ROLE):
        setup_db.main()


@pytest.mark.parametrize(
    ("url", "role"),
    [
        ("postgresql+psycopg://analyzer_app:x@db/analyzer", "analyzer_app"),
        ("postgresql+psycopg://analyzer_app.abcdefgh:x@pooler/postgres", "analyzer_app"),
    ],
)
def test_the_role_is_known_behind_a_shared_pooler(url: str, role: str):
    """A shared pooler wants the project after the name of the role."""
    assert role_of(url) == role


def test_production_does_not_publish_the_api_description(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    for name in ("DATABASE_URL", "WORKER_DATABASE_URL"):
        monkeypatch.setenv(name, "postgresql+psycopg://a:b@127.0.0.1:1/x")
    get_settings.cache_clear()
    try:
        from app.main import create_app

        client = TestClient(create_app())
        assert client.get("/api/v1/openapi.json").status_code == 404
        assert client.get("/api/v1/docs").status_code == 404
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_production_needs_an_encrypted_database_connection(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("REQUIRE_DATABASE_TLS", "true")
    monkeypatch.delenv("OWNER_DATABASE_URL")
    monkeypatch.setenv("WORKER_DATABASE_URL", "postgresql+psycopg://a:b@h/x?sslmode=verify-full")

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://a:b@h/x?sslmode=require")
    with pytest.raises(ValidationError, match="sslmode=verify-full"):
        Settings()

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://a:b@h/x?sslmode=verify-full")
    assert Settings().require_database_tls
