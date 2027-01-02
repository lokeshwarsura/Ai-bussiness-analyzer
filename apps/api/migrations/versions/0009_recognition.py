"""What the app made of a file by itself, and one value typed for all its rows.

A file is stored before anybody has said what it contains, so the type of a
draft can be missing.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        "alter table upload"
        " alter column dataset drop not null,"
        " add check (dataset is not null or status = 'draft'),"
        " add column heading_row integer not null default 1 check (heading_row >= 1),"
        " add column top_rows jsonb not null default '[]',"
        " add column fixed_values jsonb not null default '{}',"
        " add column recognised jsonb not null default '{}'"
    )
    # Files that nobody finished were read in another way.
    op.execute(
        "update upload set status = 'failed',"
        " failure = 'The app was updated. Discard this file and add it again.'"
        " where status in ('draft', 'checking', 'needs_answer', 'ready', 'committing')"
    )


def downgrade() -> None:
    op.execute("delete from upload where dataset is null")
    op.execute(
        "alter table upload alter column dataset set not null,"
        " drop column heading_row, drop column top_rows,"
        " drop column fixed_values, drop column recognised"
    )
