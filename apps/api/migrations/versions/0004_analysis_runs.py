"""Results of the analyses that run in the worker.

`inputs` lists the imports a run used. A result counts only while the company
still has exactly those imports.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _role(address: str) -> str:
    return op.get_bind().dialect.identifier_preparer.quote(make_url(address).username)


def upgrade() -> None:
    settings = get_settings()
    app, worker = _role(settings.database_url), _role(settings.worker_database_url)
    for statement in (
        """
create table analysis_run (
  id uuid primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  kind text not null check (kind in ('churn_risk', 'review_themes')),
  status text not null check (status in ('queued', 'done', 'failed')),
  inputs jsonb not null,
  result jsonb,
  failure text,
  created_at timestamptz not null default clock_timestamp(),
  finished_at timestamptz,
  check ((result is not null) = (status = 'done'))
)""",
        "create index ix_analysis_run_latest on analysis_run (organisation_id, kind, created_at)",
        "alter table analysis_run enable row level security",
        "create policy company_rows on analysis_run using (organisation_id = current_org())"
        " with check (organisation_id = current_org())",
        f"grant select, insert on analysis_run to {app}",
        f"grant select, insert, update, delete on analysis_run to {worker}",
        # The worker queues an analysis when it finishes an import.
        f"grant insert on job to {worker}",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    worker = _role(get_settings().worker_database_url)
    op.execute(f"revoke insert on job from {worker}")
    op.execute("drop table analysis_run")
