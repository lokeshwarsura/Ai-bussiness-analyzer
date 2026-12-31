"""What the person who imported a file said about it, and lines that do not count.

A cancelled order is stored, not skipped, so that it replaces the version from
before the cancellation. It may have no amount: some systems empty it.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in (
        "alter table upload"
        " add column answers jsonb not null default '{}',"
        " add column tax text check (tax in ('included', 'excluded', 'unknown'))",
        "alter table customer_order add column cancelled_on date",
        "alter table order_line"
        " add column status text,"
        " add column counts boolean not null default true,"
        " add column total_cost numeric,"
        " add check (unit_cost is null or total_cost is null),"
        " add check (amount is not null or not counts),"
        " alter column amount drop not null",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    # Before this version every stored line counted, so these cannot stay.
    op.execute("delete from order_line where not counts")
    op.execute(
        "alter table order_line alter column amount set not null,"
        " drop column status, drop column counts, drop column total_cost"
    )
    op.execute("alter table customer_order drop column cancelled_on")
    op.execute("alter table upload drop column answers, drop column tax")
