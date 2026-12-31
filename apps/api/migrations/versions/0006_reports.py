"""Reports: the figures of one period as a PDF and a workbook.

A finished report never changes. `uploads` lists the imports it was made from,
so the list of reports can say that the data has changed since.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _role(address: str) -> str:
    return op.get_bind().dialect.identifier_preparer.quote(make_url(address).username)


def upgrade() -> None:
    settings = get_settings()
    app, worker = _role(settings.database_url), _role(settings.worker_database_url)
    for statement in (
        """
create table report (
  id uuid primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  status text not null check (status in ('waiting', 'ready', 'failed')),
  start_date date,
  end_date date,
  uploads jsonb not null default '[]',
  failure text,
  created_by uuid references app_user (id) on delete set null,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  check ((start_date is null) = (end_date is null)),
  check (start_date <= end_date),
  check ((failure is not null) = (status = 'failed'))
)""",
        "create index ix_report_latest on report (organisation_id, created_at)",
        """
create table report_file (
  report_id uuid not null references report (id) on delete cascade,
  organisation_id uuid not null references organisation (id) on delete cascade,
  format text not null check (format in ('pdf', 'xlsx')),
  content bytea not null,
  primary key (report_id, format)
)""",
        "create index ix_report_file_organisation_id on report_file (organisation_id)",
        *(
            statement
            for table in ("report", "report_file")
            for statement in (
                f"alter table {table} enable row level security",
                f"create policy company_rows on {table} using (organisation_id = current_org())"
                " with check (organisation_id = current_org())",
            )
        ),
        f"grant select, insert, delete on report to {app}",
        f"grant select on report_file to {app}",
        f"grant select, update on report to {worker}",
        f"grant select, insert on report_file to {worker}",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    op.execute("drop table report_file, report")
