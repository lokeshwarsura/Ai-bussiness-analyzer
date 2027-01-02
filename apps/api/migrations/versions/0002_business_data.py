"""Uploads and the versioned business tables.

Each business table keeps every imported version of a row. The partial unique
index on (organisation_id, natural_key) allows one current version, which is
what makes double counting impossible.
"""

from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import get_settings

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UPLOADS = """
create table upload (
  id uuid primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  dataset text not null,
  filename text not null,
  file_size integer not null,
  file_sha256 text not null,
  status text not null check (status in ('draft', 'checking', 'needs_answer', 'ready',
    'committing', 'committed', 'failed', 'undone')),
  version integer,
  sheets jsonb not null default '[]',
  columns jsonb not null default '[]',
  sample jsonb not null default '[]',
  sheet text,
  mapping jsonb not null default '{}',
  date_format text check (date_format in ('dmy', 'mdy')),
  decimal_mark text check (decimal_mark in ('.', ',')),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  questions jsonb not null default '[]',
  row_count integer,
  valid_count integer,
  rejected_count integer,
  preview jsonb,
  failure text,
  created_by uuid references app_user (id) on delete set null,
  created_at timestamptz not null default now(),
  committed_at timestamptz,
  undone_at timestamptz,
  unique (organisation_id, version),
  check ((version is not null) = (status in ('committed', 'undone')))
);
create index ix_upload_organisation_id on upload (organisation_id);

create table upload_file (
  upload_id uuid primary key references upload (id) on delete cascade,
  organisation_id uuid not null references organisation (id) on delete cascade,
  content bytea not null
);
create index ix_upload_file_organisation_id on upload_file (organisation_id);

create table upload_error (
  id bigint generated always as identity primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  upload_id uuid not null references upload (id) on delete cascade,
  row_number integer not null,
  column_name text,
  value text,
  reason text not null
);
create index ix_upload_error_organisation_id on upload_error (organisation_id);
create index ix_upload_error_upload_id on upload_error (upload_id);
"""

BUSINESS = {
    "customer": """
  customer_ref text not null,
  signup_date date,
  region text,
  segment text""",
    "product": """
  product_ref text not null,
  name text not null,
  category text,
  unit_cost numeric check (unit_cost >= 0),
  currency text not null""",
    "customer_order": """
  order_ref text not null,
  order_date date not null,
  customer_ref text,
  region text,
  channel text,
  campaign text,
  currency text not null""",
    "order_line": """
  order_ref text not null,
  line_number text,
  product_ref text,
  quantity numeric not null,
  amount numeric not null,
  unit_cost numeric check (unit_cost >= 0),
  discount numeric check (discount >= 0),
  check (line_number is not null or product_ref is not null)""",
    "subscription": """
  customer_ref text not null,
  start_date date not null,
  end_date date check (end_date >= start_date),
  plan text,
  price numeric check (price >= 0),
  currency text not null""",
    "marketing_spend": """
  spend_date date not null,
  channel text not null,
  campaign text,
  spend numeric not null check (spend >= 0),
  impressions numeric check (impressions >= 0),
  clicks numeric check (clicks >= 0),
  conversions numeric check (conversions >= 0),
  attributed_revenue numeric,
  currency text not null""",
    "review": """
  product_ref text not null,
  body text not null,
  rating numeric check (rating >= 0),
  review_date date""",
}

LOOKUPS = """
create index ix_customer_order_date on customer_order (organisation_id, order_date) where is_current;
create index ix_customer_order_ref on customer_order (organisation_id, order_ref) where is_current;
create index ix_order_line_ref on order_line (organisation_id, order_ref) where is_current;
create index ix_product_ref on product (organisation_id, product_ref) where is_current;
"""


def run(statements: str) -> None:
    connection = op.get_bind()
    for statement in statements.split(";\n"):
        if statement.strip():
            connection.exec_driver_sql(statement)


def upgrade() -> None:
    settings = get_settings()
    quote = op.get_bind().dialect.identifier_preparer.quote
    app = quote(make_url(settings.database_url).username)
    worker = quote(make_url(settings.worker_database_url).username)

    run(UPLOADS)
    for table, columns in BUSINESS.items():
        run(f"""
create table {table} (
  id bigint generated always as identity primary key,
  organisation_id uuid not null references organisation (id) on delete cascade,
  upload_id uuid not null references upload (id) on delete cascade,
  row_number integer not null,
  natural_key text not null,
  is_current boolean not null default false,{columns}
);
create unique index uq_{table}_current on {table} (organisation_id, natural_key) where is_current;
create index ix_{table}_key on {table} (organisation_id, natural_key);
create index ix_{table}_upload_id on {table} (upload_id);
""")
    run(LOOKUPS)
    for table in ("upload", "upload_file", "upload_error", *BUSINESS):
        run(f"""
alter table {table} enable row level security;
create policy company_rows on {table} using (organisation_id = current_org())
  with check (organisation_id = current_org());
grant select, insert, update, delete on {table} to {app}, {worker};
""")


def downgrade() -> None:
    run(f"drop table {', '.join(BUSINESS)}, upload_error, upload_file, upload cascade;\n")
