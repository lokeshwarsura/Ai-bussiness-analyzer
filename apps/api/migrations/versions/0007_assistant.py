"""The assistant: off until an owner turns it on, and what each person asked it.

A question belongs to a membership, so it goes when the person leaves the
company. The policy hides it from everybody else in the company.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _role(address: str) -> str:
    return op.get_bind().dialect.identifier_preparer.quote(make_url(address).username)


def upgrade() -> None:
    settings = get_settings()
    app, worker = _role(settings.database_url), _role(settings.worker_database_url)
    for statement in (
        "alter table organisation add column assistant_on boolean not null default false",
        """
create table question (
  id uuid primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  user_id uuid not null,
  question text not null check (length(question) between 1 and 1000),
  status text not null default 'waiting'
    check (status in ('waiting', 'answered', 'rejected', 'failed')),
  answer jsonb,
  failure text,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  foreign key (organisation_id, user_id)
    references membership (organisation_id, user_id) on delete cascade,
  check ((answer is not null) = (status in ('answered', 'rejected'))),
  check ((failure is not null) = (status = 'failed'))
)""",
        "create index ix_question_person on question (organisation_id, user_id, created_at)",
        # One at a time for each person, also when two requests arrive together.
        "create unique index ix_question_waiting on question (organisation_id, user_id)"
        " where status = 'waiting'",
        "alter table question enable row level security",
        f"create policy own_rows on question to {app}"
        " using (organisation_id = current_org() and user_id = current_person())"
        " with check (organisation_id = current_org() and user_id = current_person())",
        f"create policy company_rows on question to {worker}"
        " using (organisation_id = current_org())"
        " with check (organisation_id = current_org())",
        f"grant select, insert, delete on question to {app}",
        f"grant select, update on question to {worker}",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    op.execute("drop table question")
    op.execute("alter table organisation drop column assistant_on")
