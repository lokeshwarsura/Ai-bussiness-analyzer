"""Tables.

Business rows are versioned. An import never overwrites: it inserts new
versions, and exactly one version per natural key is current. The database
enforces that with a partial unique index, so nothing can be counted twice.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    LargeBinary,
    Numeric,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        str: Text,
        Decimal: Numeric,
        date: Date,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
    }


def _created_at() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def _organisation() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("organisation.id", ondelete="CASCADE"), index=True)


# --- Accounts -----------------------------------------------------------------


class Organisation(Base):
    __tablename__ = "organisation"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str]
    currency: Mapped[str]
    timezone: Mapped[str]
    financial_year_start_month: Mapped[int]
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default="false")
    assistant_on: Mapped[bool] = mapped_column(Boolean, server_default="false")
    assistant_with: Mapped[str | None]
    """Whose terms the owner agreed to. Under others it is off."""
    """Only an owner turns it on, because it sends figures to a model provider."""
    created_at: Mapped[datetime] = _created_at()


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str]
    created_at: Mapped[datetime] = _created_at()


class Membership(Base):
    __tablename__ = "membership"

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisation.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str]
    created_at: Mapped[datetime] = _created_at()


class Invitation(Base):
    __tablename__ = "invitation"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    email: Mapped[str]
    role: Mapped[str]
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime]
    mail: Mapped[str | None]


class AuditLog(Base):
    """Append-only. Not tied to the company row, so a deletion stays on record."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    user_id: Mapped[uuid.UUID | None]
    action: Mapped[str]
    detail: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    sign_in_session: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = _created_at()


class Job(Base):
    __tablename__ = "job"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    kind: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    status: Mapped[str] = mapped_column(server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    error: Mapped[str | None]
    leased_until: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created_at()
    finished_at: Mapped[datetime | None]


class AnalysisRun(Base):
    """One result of an analysis, and the imports it was worked out from."""

    __tablename__ = "analysis_run"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    kind: Mapped[str]
    status: Mapped[str]
    inputs: Mapped[list[Any]]
    result: Mapped[dict[str, Any] | None]
    failure: Mapped[str | None]
    # The clock, not the start of the transaction: a demo company imports all of
    # its files in one, and the newest run must be the newest.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
    finished_at: Mapped[datetime | None]


class Question(Base):
    """What one person asked the assistant, or had written by it. Nobody else in the
    company sees it."""

    __tablename__ = "question"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    user_id: Mapped[uuid.UUID]
    task: Mapped[str] = mapped_column(server_default="question")
    question: Mapped[str]
    about: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    """What a text is about: its dates, notes and the imports it was made from."""
    status: Mapped[str] = mapped_column(server_default="waiting")
    answer: Mapped[dict[str, Any] | None]
    failure: Mapped[str | None]
    created_at: Mapped[datetime] = _created_at()
    finished_at: Mapped[datetime | None]


class Report(Base):
    """The figures of one period, written down once. A finished one never changes."""

    __tablename__ = "report"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    status: Mapped[str]
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    uploads: Mapped[list[Any]] = mapped_column(server_default="[]")
    failure: Mapped[str | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    finished_at: Mapped[datetime | None]


class ReportFile(Base):
    __tablename__ = "report_file"

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("report.id", ondelete="CASCADE"), primary_key=True
    )
    format: Mapped[str] = mapped_column(primary_key=True)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    content: Mapped[bytes] = mapped_column(LargeBinary)


# --- Imports ------------------------------------------------------------------


class Upload(Base):
    """One import. `version` is its place in commit order: higher wins."""

    __tablename__ = "upload"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    # None while nobody has said what the file contains.
    dataset: Mapped[str | None]
    filename: Mapped[str]
    file_size: Mapped[int]
    file_sha256: Mapped[str]
    status: Mapped[str]
    version: Mapped[int | None]

    sheets: Mapped[list[Any]] = mapped_column(server_default="[]")
    columns: Mapped[list[Any]] = mapped_column(server_default="[]")
    sample: Mapped[list[Any]] = mapped_column(server_default="[]")
    top_rows: Mapped[list[Any]] = mapped_column(server_default="[]")
    # What the app made of the file by itself: guesses, unclear, started_from.
    recognised: Mapped[dict[str, Any]] = mapped_column(server_default="{}")

    sheet: Mapped[str | None]
    heading_row: Mapped[int] = mapped_column(server_default="1")
    mapping: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    date_format: Mapped[str | None]
    decimal_mark: Mapped[str | None]
    currency: Mapped[str]
    answers: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    # Values typed for every row, such as the channel of an advert export.
    fixed_values: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    tax: Mapped[str | None]

    questions: Mapped[list[Any]] = mapped_column(server_default="[]")
    row_count: Mapped[int | None]
    valid_count: Mapped[int | None]
    rejected_count: Mapped[int | None]
    preview: Mapped[dict[str, Any] | None]
    failure: Mapped[str | None]

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    committed_at: Mapped[datetime | None]
    undone_at: Mapped[datetime | None]


class UploadFile(Base):
    __tablename__ = "upload_file"

    upload_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("upload.id", ondelete="CASCADE"), primary_key=True
    )
    organisation_id: Mapped[uuid.UUID] = _organisation()
    content: Mapped[bytes] = mapped_column(LargeBinary)


class UploadError(Base):
    __tablename__ = "upload_error"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    organisation_id: Mapped[uuid.UUID] = _organisation()
    upload_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("upload.id", ondelete="CASCADE"), index=True
    )
    row_number: Mapped[int]
    column_name: Mapped[str | None]
    value: Mapped[str | None]
    reason: Mapped[str]


class Versioned:
    """Shared by every business table that is filled by imports."""

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisation.id", ondelete="CASCADE")
    )
    upload_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("upload.id", ondelete="CASCADE"), index=True
    )
    row_number: Mapped[int]
    natural_key: Mapped[str]
    is_current: Mapped[bool] = mapped_column(Boolean, server_default="false")


class Customer(Versioned, Base):
    __tablename__ = "customer"

    customer_ref: Mapped[str]
    signup_date: Mapped[date | None]
    region: Mapped[str | None]
    segment: Mapped[str | None]


class Product(Versioned, Base):
    __tablename__ = "product"

    product_ref: Mapped[str]
    name: Mapped[str]
    category: Mapped[str | None]
    unit_cost: Mapped[Decimal | None]
    currency: Mapped[str]


class CustomerOrder(Versioned, Base):
    __tablename__ = "customer_order"

    order_ref: Mapped[str]
    order_date: Mapped[date]
    customer_ref: Mapped[str | None]
    region: Mapped[str | None]
    channel: Mapped[str | None]
    campaign: Mapped[str | None]
    currency: Mapped[str]
    cancelled_on: Mapped[date | None]


class OrderLine(Versioned, Base):
    __tablename__ = "order_line"

    order_ref: Mapped[str]
    line_number: Mapped[str | None]
    product_ref: Mapped[str | None]
    product_name: Mapped[str | None]
    category: Mapped[str | None]
    # None for an order that its file gives in one row, without products.
    quantity: Mapped[Decimal | None]
    # Only a line that does not count can lack its amount.
    amount: Mapped[Decimal | None]
    # What one unit cost or what the whole line cost, never both.
    unit_cost: Mapped[Decimal | None]
    total_cost: Mapped[Decimal | None]
    discount: Mapped[Decimal | None]
    # About the order, and still here: two people can share one.
    salesperson: Mapped[str | None]
    payment_method: Mapped[str | None]
    customer_type: Mapped[str | None]
    status: Mapped[str | None]
    # False for a cancelled line, or one with a status that is not a sale.
    counts: Mapped[bool] = mapped_column(Boolean, server_default="true")


class Subscription(Versioned, Base):
    __tablename__ = "subscription"

    customer_ref: Mapped[str]
    start_date: Mapped[date]
    end_date: Mapped[date | None]
    plan: Mapped[str | None]
    price: Mapped[Decimal | None]
    currency: Mapped[str]


class MarketingSpend(Versioned, Base):
    __tablename__ = "marketing_spend"

    spend_date: Mapped[date]
    channel: Mapped[str]
    campaign: Mapped[str | None]
    spend: Mapped[Decimal]
    impressions: Mapped[Decimal | None]
    clicks: Mapped[Decimal | None]
    conversions: Mapped[Decimal | None]
    attributed_revenue: Mapped[Decimal | None]
    currency: Mapped[str]


class Review(Versioned, Base):
    __tablename__ = "review"

    product_ref: Mapped[str]
    body: Mapped[str]
    rating: Mapped[Decimal | None]
    review_date: Mapped[date | None]


BUSINESS_TABLES: tuple[type[Versioned], ...] = (
    Customer,
    Product,
    CustomerOrder,
    OrderLine,
    Subscription,
    MarketingSpend,
    Review,
)
