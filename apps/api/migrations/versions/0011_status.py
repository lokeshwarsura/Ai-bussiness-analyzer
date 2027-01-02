"""What the worker needs beside its jobs.

- A lease on a job. The assistant's job waits minutes for the model. With a
  lease it stays taken without a transaction that is open all the time.
- Whether an invitation was mailed. Empty on a server that sends no mail.
- What the status page tells: when the worker last gave a sign of life, and how
  long the queue has not moved. The row rules hide the queue of every company
  from the API. The function looks past them, so it gives back one number and
  nothing else.
- How often a person did something lately, in any company. The row rules show the
  log of one company only, and a limit must not start again with a new company.
"""

from alembic import op

from app.core.config import get_settings, role_of

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def _role(address: str) -> str:
    return op.get_bind().dialect.identifier_preparer.quote(role_of(address))


def upgrade() -> None:
    settings = get_settings()
    app, worker = _role(settings.database_url), _role(settings.worker_database_url)
    for statement in (
        "alter table job add column leased_until timestamptz",
        "alter table invitation add column mail text"
        " check (mail in ('waiting', 'sent', 'failed'))",
        f"grant select, update (mail) on invitation to {worker}",
        f"create policy worker_marks on invitation for update to {worker}"
        " using (organisation_id = current_org())",
        "create table worker_beat ("
        " only_one boolean primary key default true check (only_one),"
        " beat_at timestamptz not null default now())",
        f"grant select on worker_beat to {app}",
        f"grant select, insert, update on worker_beat to {worker}",
        # A job that is being worked on has an attempt, so it does not count. One
        # that is to start later waits only from then on.
        "create function oldest_wait() returns interval"
        " language sql stable security definer set search_path = '' as"
        " $$ select pg_catalog.now() - min(greatest(created_at, leased_until)) from public.job"
        " where status = 'queued' and attempts = 0 $$",
        "revoke all on function oldest_wait() from public",
        f"grant execute on function oldest_wait() to {app}",
        "create index ix_audit_log_user_id on audit_log (user_id, action, created_at)",
        "create function done_by_me(what text, lately interval) returns bigint"
        " language sql stable security definer set search_path = '' as"
        " $$ select count(*) from public.audit_log where user_id = public.current_person()"
        " and action = what and created_at > pg_catalog.now() - lately $$",
        "revoke all on function done_by_me(text, interval) from public",
        f"grant execute on function done_by_me(text, interval) to {app}",
    ):
        op.get_bind().exec_driver_sql(statement)


def downgrade() -> None:
    op.execute("drop function done_by_me(text, interval)")
    op.execute("drop index ix_audit_log_user_id")
    op.execute("drop function oldest_wait()")
    op.execute("drop table worker_beat")
    op.execute("drop policy worker_marks on invitation")
    op.execute(
        "revoke all on invitation from "
        f"{_role(get_settings().worker_database_url)}"
    )
    op.execute("alter table invitation drop column mail")
    op.execute("alter table job drop column leased_until")
