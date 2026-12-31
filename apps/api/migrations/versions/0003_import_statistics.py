"""Lets the worker refresh Postgres's statistics on the tables it loads.

Without fresh statistics, the first figures after a large import can take
minutes instead of a fraction of a second. Needs Postgres 17 or later.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = "customer, product, customer_order, order_line, subscription, marketing_spend, review"


def _worker() -> str:
    name = make_url(get_settings().worker_database_url).username
    return op.get_bind().dialect.identifier_preparer.quote(name)


def upgrade() -> None:
    op.execute(f"grant maintain on {TABLES} to {_worker()}")


def downgrade() -> None:
    op.execute(f"revoke maintain on {TABLES} from {_worker()}")
