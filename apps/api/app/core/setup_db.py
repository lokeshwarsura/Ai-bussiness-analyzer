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

from app.core.config import get_settings, role_of

API_ROOT = Path(__file__).resolve().parents[2]

# Supabase offers every table of `public` on the internet to these roles.
WEB_ROLES = ("anon", "authenticated", "service_role")


def _connect(url: URL) -> psycopg.Connection:
    plain = url.set(drivername="postgresql").render_as_string(hide_password=False)
    return psycopg.connect(plain, autocommit=True)


def ensure_role(connection: psycopg.Connection, database_url: str) -> None:
    name = role_of(database_url)
    role = sql.Identifier(name)
    special = connection.execute(
        "select rolsuper or rolbypassrls or rolcreatedb or rolcreaterole or rolreplication"
        " from pg_roles where rolname = %s",
        (name,),
    ).fetchone()
    if special is None:
        connection.execute(sql.SQL("create role {}").format(role))  # has no special rights
    elif special[0]:
        sys.exit(f"The database role {name} has special rights. Use a role without them.")
    # Hashed here, because the database may write this statement to its log.
    password = connection.pgconn.encrypt_password(
        make_url(database_url).password.encode(), name.encode(), b"scram-sha-256"
    )
    connection.execute(
        sql.SQL("alter role {} login password {}").format(role, sql.Literal(password.decode()))
    )


def close_web_access(connection: psycopg.Connection) -> None:
    """Takes the tables away from the host's own web interface. Only the API reads them."""
    connection.execute("revoke all on schema public from public")
    found = connection.execute(
        "select rolname from pg_roles where rolname = any(%s)", (list(WEB_ROLES),)
    ).fetchall()
    for (name,) in found:
        role = sql.Identifier(name)
        connection.execute(sql.SQL("revoke all on schema public from {}").format(role))
        for things in ("tables", "sequences", "functions"):
            kind = sql.SQL(things)
            for statement in (
                "alter default privileges in schema public revoke all on {} from {}",
                "revoke all on all {} in schema public from {}",
            ):
                connection.execute(sql.SQL(statement).format(kind, role))


def ensure_database(connection: psycopg.Connection, name: str) -> None:
    if not connection.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
        connection.execute(sql.SQL("create database {}").format(sql.Identifier(name)))


def main() -> None:
    settings = get_settings()
    if not settings.owner_database_url:
        sys.exit("OWNER_DATABASE_URL is not set.")
    owner = make_url(settings.owner_database_url)

    with _connect(owner) as connection:
        ensure_role(connection, settings.database_url)
        ensure_role(connection, settings.worker_database_url)
        close_web_access(connection)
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
