"""Prepares the database: restricted roles, sign-in database, then migrations.

    python -m app.core.setup_db

Safe to run again. Connects as the owner; nothing else in the app does.
"""

import sys
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.core.config import get_settings

API_ROOT = Path(__file__).resolve().parents[2]


def _connect(url: URL) -> psycopg.Connection:
    plain = url.set(drivername="postgresql").render_as_string(hide_password=False)
    return psycopg.connect(plain, autocommit=True)


def ensure_role(connection: psycopg.Connection, url: URL) -> None:
    role = sql.Identifier(url.username)
    exists = connection.execute(
        "select 1 from pg_roles where rolname = %s", (url.username,)
    ).fetchone()
    if not exists:
        connection.execute(sql.SQL("create role {}").format(role))
    connection.execute(
        sql.SQL(
            "alter role {} login nosuperuser nobypassrls nocreatedb nocreaterole password {}"
        ).format(role, sql.Literal(url.password))
    )


def ensure_database(connection: psycopg.Connection, name: str) -> None:
    if not connection.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
        connection.execute(sql.SQL("create database {}").format(sql.Identifier(name)))


def main() -> None:
    settings = get_settings()
    if not settings.owner_database_url:
        sys.exit("OWNER_DATABASE_URL is not set.")
    owner = make_url(settings.owner_database_url)

    with _connect(owner) as connection:
        ensure_role(connection, make_url(settings.database_url))
        ensure_role(connection, make_url(settings.worker_database_url))
        if settings.auth_database_url:
            ensure_database(connection, make_url(settings.auth_database_url).database)

    if settings.auth_database_url:
        with _connect(make_url(settings.auth_database_url)) as connection:
            connection.execute("create schema if not exists auth")

    config = Config(str(API_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(API_ROOT / "migrations"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    main()
