"""Companies, people, audit log and jobs, with row-level security.

The API and the worker connect as restricted roles. Policies compare each row
with three settings that `app/core/db.py` makes at the start of every
transaction. When they are missing, nothing matches.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = """
create table organisation (
  id uuid primary key,
  name text not null check (length(name) between 1 and 120),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  timezone text not null,
  financial_year_start_month integer not null check (financial_year_start_month between 1 and 12),
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);

create table app_user (
  id uuid primary key,
  email text not null check (email = lower(email)),
  created_at timestamptz not null default now()
);

create table membership (
  organisation_id uuid not null references organisation (id) on delete cascade,
  user_id uuid not null references app_user (id) on delete cascade,
  role text not null check (role in ('owner', 'analyst', 'viewer')),
  created_at timestamptz not null default now(),
  primary key (organisation_id, user_id)
);
create index ix_membership_user_id on membership (user_id);

create table invitation (
  id uuid primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  email text not null check (email = lower(email)),
  role text not null check (role in ('owner', 'analyst', 'viewer')),
  invited_by uuid references app_user (id) on delete set null,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  unique (organisation_id, email)
);
create index ix_invitation_organisation_id on invitation (organisation_id);
create index ix_invitation_email on invitation (email);

create table audit_log (
  id bigint generated always as identity primary key,
  organisation_id uuid,
  user_id uuid,
  action text not null,
  detail jsonb not null default '{}',
  sign_in_session text unique,
  created_at timestamptz not null default now()
);
create index ix_audit_log_organisation_id on audit_log (organisation_id, id desc);

create table job (
  id bigint generated always as identity primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  kind text not null,
  payload jsonb not null default '{}',
  status text not null default 'queued' check (status in ('queued', 'done', 'failed')),
  attempts integer not null default 0,
  error text,
  created_at timestamptz not null default now(),
  finished_at timestamptz
);
create index ix_job_organisation_id on job (organisation_id);
create index ix_job_queued on job (id) where status = 'queued';
"""

FUNCTIONS = """
create function current_org() returns uuid language sql stable
  as $$ select nullif(current_setting('app.organisation_id', true), '')::uuid $$;
create function current_person() returns uuid language sql stable
  as $$ select nullif(current_setting('app.user_id', true), '')::uuid $$;
create function current_email() returns text language sql stable
  as $$ select nullif(current_setting('app.user_email', true), '') $$;
"""

POLICIES = """
create policy member_reads on organisation for select to {app} using (
  id = current_org()
  or id in (select organisation_id from membership where user_id = current_person())
  or id in (select organisation_id from invitation where email = current_email())
);
create policy worker_reads on organisation for select to {worker} using (id = current_org());
create policy company_adds on organisation for insert with check (id = current_org());
create policy company_changes on organisation for update using (id = current_org());
create policy company_deletes on organisation for delete using (id = current_org());

create policy person_reads on app_user for select using (
  id = current_person()
  or id in (select user_id from membership where organisation_id = current_org())
);
create policy person_adds on app_user for insert with check (id = current_person());
create policy person_changes on app_user for update using (id = current_person());

create policy member_reads on membership for select using (
  organisation_id = current_org() or user_id = current_person()
);
create policy company_adds on membership for insert with check (organisation_id = current_org());
create policy company_changes on membership for update using (organisation_id = current_org());
create policy company_deletes on membership for delete using (organisation_id = current_org());

create policy invited_reads on invitation for select using (
  organisation_id = current_org() or email = current_email()
);
create policy company_adds on invitation for insert with check (organisation_id = current_org());
create policy company_deletes on invitation for delete using (organisation_id = current_org());

create policy company_reads on audit_log for select using (organisation_id = current_org());
create policy company_adds on audit_log for insert with check (
  organisation_id = current_org()
  or (organisation_id is null and user_id = current_person())
);

create policy company_rows on job using (organisation_id = current_org())
  with check (organisation_id = current_org());
create policy worker_rows on job to {worker} using (true) with check (true);
"""

GRANTS = """
grant usage on schema public to {app}, {worker};
grant select, insert, update, delete on organisation, membership, invitation to {app};
grant select, insert, update on app_user to {app};
grant select, insert on audit_log, job to {app};
grant select on organisation to {worker};
grant insert on audit_log to {worker};
grant select, update on job to {worker};
"""


def run(statements: str) -> None:
    connection = op.get_bind()
    for statement in statements.split(";\n"):
        if statement.strip():
            connection.exec_driver_sql(statement)


def role_names() -> dict[str, str]:
    settings = get_settings()
    quote = op.get_bind().dialect.identifier_preparer.quote
    return {
        "app": quote(make_url(settings.database_url).username),
        "worker": quote(make_url(settings.worker_database_url).username),
    }


def upgrade() -> None:
    run(TABLES)
    run(FUNCTIONS)
    for table in ("organisation", "app_user", "membership", "invitation", "audit_log", "job"):
        run(f"alter table {table} enable row level security;\n")
    roles = role_names()
    run(POLICIES.format(**roles))
    run(GRANTS.format(**roles))


def downgrade() -> None:
    run("""
drop table job, audit_log, invitation, membership, app_user, organisation cascade;
drop function current_org();
drop function current_person();
drop function current_email();
""")
