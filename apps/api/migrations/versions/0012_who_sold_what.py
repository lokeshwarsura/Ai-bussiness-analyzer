"""What a sales file says about each sale besides its product and its amount.

These belong to the line, also where they are about the whole order: two people
can share an order, and a product can be sold in two categories.
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_OF_A_WHOLE_ORDER = (
    "alter table order_line drop constraint order_line_whole,"
    " add constraint order_line_whole check (case when quantity is null"
)


def upgrade() -> None:
    for statement in (
        "alter table order_line"
        " add column product_name text,"
        " add column category text,"
        " add column salesperson text,"
        " add column payment_method text,"
        " add column customer_type text",
        f"{_OF_A_WHOLE_ORDER} then num_nonnulls("
        "line_number, product_ref, product_name, category, unit_cost, total_cost) = 0"
        " else num_nonnulls(line_number, product_ref, category) > 0 end)",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    # The older code knows a line by its number or its product.
    op.execute(
        "delete from order_line where quantity is not null"
        " and num_nonnulls(line_number, product_ref) = 0"
    )
    op.execute("update upload set answers = answers - 'cost_is' where answers->>'cost_is' = 'none'")
    # It fails on columns and typed values that it does not know. Without `fields_of`
    # the next update offers to read these files again.
    new = "'product_name', 'category', 'salesperson', 'payment_method', 'customer_type'"
    op.execute(
        f"update upload set mapping = mapping - array[{new}],"
        f" fixed_values = fixed_values - array[{new}, 'quantity'],"
        " recognised = recognised - 'fields_of'"
    )
    op.execute(
        f"{_OF_A_WHOLE_ORDER} then num_nonnulls(line_number, product_ref, unit_cost, total_cost)"
        " = 0 else num_nonnulls(line_number, product_ref) > 0 end)"
    )
    op.execute(
        "alter table order_line drop column product_name, drop column category,"
        " drop column salesperson, drop column payment_method, drop column customer_type"
    )
