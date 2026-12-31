"""Orders that a file gives in one row, without products.

Such an order is stored as one line without a quantity. Everything that only a
line can have stays empty, so that no figure can take it for a product.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in (
        "alter table order_line"
        " alter column quantity drop not null,"
        " drop constraint order_line_check,"
        " add constraint order_line_whole check (case when quantity is null"
        " then num_nonnulls(line_number, product_ref, unit_cost, total_cost) = 0"
        " else num_nonnulls(line_number, product_ref) > 0 end)",
        "create index ix_order_line_whole on order_line (organisation_id, order_ref)"
        " where is_current and quantity is null",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    # Before this version every line had a quantity, so these cannot stay. An
    # answer that the older code does not know would stop it from opening a file.
    op.execute("delete from order_line where quantity is null")
    op.execute("update upload set answers = answers - 'row_is'")
    op.execute("drop index ix_order_line_whole")
    op.execute(
        "alter table order_line drop constraint order_line_whole,"
        " add constraint order_line_check"
        " check (line_number is not null or product_ref is not null),"
        " alter column quantity set not null"
    )
