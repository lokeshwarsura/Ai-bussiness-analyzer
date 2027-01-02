"""Going back to the version before a migration, as docs/deployment.md describes it.

Everything happens in one transaction that is never kept."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

VERSIONS = Path(__file__).parents[2] / "migrations" / "versions"
NEW = {"category", "salesperson", "payment_method", "customer_type", "product_name"}


def migration(name: str):
    spec = importlib.util.spec_from_file_location(name, VERSIONS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_version_before_0012_can_open_every_import(asha, shop, database):
    rows = "Date,Category,Sales\n2026-04-01,Kitchen,40.50\n2026-04-02,Living,11.25\n"
    asha.import_file(
        shop,
        "sales",
        rows,
        mapping={"order_date": "Date", "category": "Category", "amount": "Sales"},
        fixed_values={"quantity": "1", "salesperson": "Mira", "channel": "Shop"},
        answers={"row_is": "sale", "cost_is": "none"},
    )

    engine = create_engine(database.replace("postgresql://", "postgresql+psycopg://"))
    with engine.connect() as connection:
        step = migration("0012_who_sold_what")
        with Operations.context(MigrationContext.configure(connection)):
            step.downgrade()
            found = connection.execute(
                text("select mapping, fixed_values, answers, recognised from upload")
            ).one()
            left = connection.scalar(text("select count(*) from order_line"))
            step.upgrade()
        connection.rollback()
    engine.dispose()
    mapping, fixed, answers, recognised = found
    assert NEW.isdisjoint(mapping)
    assert fixed == {"channel": "Shop"}
    assert answers == {"row_is": "sale"}
    assert left == 0
    # So that the next update offers to read the file again.
    assert "fields_of" not in recognised
