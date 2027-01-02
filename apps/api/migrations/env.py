"""Runs migrations as the database owner."""

from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.core.models import Base


def run() -> None:
    engine = create_engine(get_settings().owner_database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
