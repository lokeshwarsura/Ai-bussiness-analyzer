"""Texts that the assistant writes, and whose terms an owner agreed to.

An owner who turned the assistant on did so for the provider that the screen
named. With another one it stays off until an owner agrees again.
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in (
        "alter table organisation add column assistant_with text",
        "update organisation set assistant_with = 'anthropic' where assistant_on",
        "alter table question"
        " add column task text not null default 'question' check (task in"
        " ('question', 'analysis', 'summary', 'team', 'plan', 'win_back', 'reviews')),"
        " add column about jsonb not null default '{}'",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    # The older code would show them as questions.
    op.execute("delete from question where task <> 'question'")
    op.execute("alter table question drop column about, drop column task")
    op.execute("alter table organisation drop column assistant_with")
