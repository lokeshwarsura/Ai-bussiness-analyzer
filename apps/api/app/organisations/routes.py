"""Companies, members, invitations, and the owner's data controls."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.errors import LockNotAvailable
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy import delete, exists, func, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.auth.identity import Current, signed_in
from app.core import audit
from app.core.config import get_settings
from app.core.db import enter_organisation
from app.core.jobs import enqueue
from app.core.models import (
    AppUser,
    AuditLog,
    Invitation,
    Job,
    Membership,
    Organisation,
    Upload,
)
from app.imports.reading import a_place
from app.metrics.remembered import MEMORY
from app.organisations import mail
from app.organisations.context import Owner, Role, Viewer
from app.organisations.export import export_zip

router = APIRouter(tags=["companies"])

INVITATION_DAYS = 14
PATIENCE = "5s"
"""How long deleting a company waits for work that is running."""
SignedIn = Annotated[Current, Depends(signed_in)]


def _timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Choose a time zone from the list.")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Timezone = Annotated[str, AfterValidator(_timezone)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class CompanyIn(BaseModel):
    name: Name
    currency: Currency
    timezone: Timezone
    financial_year_start_month: int = Field(ge=1, le=12)


class Company(CompanyIn):
    id: uuid.UUID
    is_demo: bool
    role: Role


class InvitationForMe(BaseModel):
    id: uuid.UUID
    company_name: str
    role: Role
    expires_at: datetime


class Me(BaseModel):
    id: uuid.UUID
    email: str
    companies: list[Company]
    invitations: list[InvitationForMe]


class Member(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Role


class InvitationIn(BaseModel):
    email: Email
    role: Role


class InvitationSent(InvitationIn):
    id: uuid.UUID
    expires_at: datetime
    mail: Literal["waiting", "sent", "failed"] | None
    """What happened to the mail. Empty on a server that sends none."""


class People(BaseModel):
    members: list[Member]
    invitations: list[InvitationSent]


class RoleIn(BaseModel):
    role: Role


class DeleteIn(BaseModel):
    confirm_name: str


class Activity(BaseModel):
    id: int
    action: str
    email: str | None
    detail: dict[str, Any]
    created_at: datetime


def _company(organisation: Organisation, role: str) -> Company:
    return Company(
        id=organisation.id,
        name=organisation.name,
        currency=organisation.currency,
        timezone=organisation.timezone,
        financial_year_start_month=organisation.financial_year_start_month,
        is_demo=organisation.is_demo,
        role=Role(role),
    )


@router.get("/me")
def me(current: SignedIn) -> Me:
    db = current.db
    companies = db.execute(
        select(Organisation, Membership.role)
        .join(Membership, Membership.organisation_id == Organisation.id)
        .where(Membership.user_id == current.user_id)
        .order_by(Organisation.is_demo, Organisation.name)
    ).all()
    invitations = db.execute(
        select(Invitation, Organisation.name)
        .join(Organisation, Organisation.id == Invitation.organisation_id)
        .where(Invitation.email == current.email, Invitation.expires_at > func.now())
    ).all()
    return Me(
        id=current.user_id,
        email=current.email,
        companies=[_company(organisation, role) for organisation, role in companies],
        invitations=[
            InvitationForMe(
                id=item.id, company_name=name, role=Role(item.role), expires_at=item.expires_at
            )
            for item, name in invitations
        ],
    )


def _done_by_me(db: Session, action: str, lately: timedelta) -> int:
    """In every company, also in those that are deleted."""
    return db.scalar(select(func.done_by_me(action, lately)))


def _create(current: Current, body: CompanyIn, *, is_demo: bool = False) -> Organisation:
    db = current.db
    most = get_settings().max_new_companies_per_day
    if _done_by_me(db, "company_created", timedelta(days=1)) >= most:
        raise HTTPException(
            429, f"You made {most} companies today, which is the most. Try again tomorrow."
        )
    organisation = Organisation(id=uuid.uuid4(), is_demo=is_demo, **body.model_dump())
    enter_organisation(db, organisation.id)
    db.add(organisation)
    db.flush()
    db.add(
        Membership(organisation_id=organisation.id, user_id=current.user_id, role=Role.owner.value)
    )
    audit.record(
        db,
        "company_created",
        organisation_id=organisation.id,
        user_id=current.user_id,
        name=body.name,
    )
    return organisation


@router.post("/organisations", status_code=201)
def create_company(body: CompanyIn, current: SignedIn) -> Company:
    most = get_settings().max_companies_per_person
    owned = current.db.scalar(
        select(func.count())
        .select_from(Membership)
        .join(Organisation, Organisation.id == Membership.organisation_id)
        .where(Membership.user_id == current.user_id, Membership.role == Role.owner.value)
        .where(~Organisation.is_demo)
    )
    if owned >= most:
        raise HTTPException(409, f"You own {most} companies, which is the most. Delete one first.")
    organisation = _create(current, body)
    current.db.commit()
    return _company(organisation, Role.owner)


@router.post("/demo-company", status_code=201)
def create_demo_company(current: SignedIn) -> Company:
    """A separate, labelled company with made-up data. One per person."""
    from app.demo import COMPANY, SEED

    existing = current.db.scalars(
        select(Organisation)
        .join(Membership, Membership.organisation_id == Organisation.id)
        .where(Membership.user_id == current.user_id, Membership.role == Role.owner.value)
        .where(Organisation.is_demo)
    ).first()
    if existing:
        enter_organisation(current.db, existing.id)
        started = current.db.scalar(
            select(
                exists().where(Upload.organisation_id == existing.id)
                | exists().where(
                    Job.organisation_id == existing.id, Job.kind == SEED, Job.status == "queued"
                )
            )
        )
        if not started:  # filling it failed, and left nothing behind
            enqueue(current.db, existing.id, SEED)
            current.db.commit()
        return _company(existing, Role.owner)
    organisation = _create(current, CompanyIn(**COMPANY), is_demo=True)
    enqueue(current.db, organisation.id, SEED)
    current.db.commit()
    return _company(organisation, Role.owner)


@router.post("/invitations/{invitation_id}/accept")
def accept_invitation(invitation_id: uuid.UUID, current: SignedIn) -> Company:
    db = current.db
    invitation = _my_invitation(current, invitation_id)
    enter_organisation(db, invitation.organisation_id)
    if db.get(Membership, (invitation.organisation_id, current.user_id)) is None:
        db.add(
            Membership(
                organisation_id=invitation.organisation_id,
                user_id=current.user_id,
                role=invitation.role,
            )
        )
        audit.record(
            db,
            "member_joined",
            organisation_id=invitation.organisation_id,
            user_id=current.user_id,
            role=invitation.role,
        )
    db.delete(invitation)
    db.flush()
    organisation = db.get_one(Organisation, invitation.organisation_id)
    role = db.get_one(Membership, (organisation.id, current.user_id)).role
    db.commit()
    return _company(organisation, role)


@router.post("/invitations/{invitation_id}/decline", status_code=204)
def decline_invitation(invitation_id: uuid.UUID, current: SignedIn) -> None:
    invitation = _my_invitation(current, invitation_id)
    enter_organisation(current.db, invitation.organisation_id)
    current.db.delete(invitation)
    current.db.commit()


def _my_invitation(current: Current, invitation_id: uuid.UUID) -> Invitation:
    invitation = current.db.scalars(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.email == current.email,
            Invitation.expires_at > func.now(),
        )
    ).first()
    if invitation is None:
        raise HTTPException(404, "This invitation has expired or was withdrawn.")
    return invitation


@router.get("/organisations/{organisation_id}")
def read_company(context: Viewer) -> Company:
    return _company(context.organisation, context.role)


@router.put("/organisations/{organisation_id}")
def update_company(body: CompanyIn, context: Owner) -> Company:
    db, organisation = context.db, context.organisation
    if body.currency != organisation.currency and db.scalar(
        select(func.count())
        .select_from(Upload)
        .where(Upload.organisation_id == organisation.id, Upload.status == "committed")
    ):
        raise HTTPException(
            409,
            f"Your data is in {organisation.currency}. Undo your imports before changing the "
            "currency, so amounts are never mixed.",
        )
    before = _company(organisation, context.role).model_dump(mode="json")
    changed = {
        key: value for key, value in body.model_dump(mode="json").items() if before[key] != value
    }
    for key, value in changed.items():
        setattr(organisation, key, value)
    if changed:
        audit.record(
            db,
            "company_updated",
            organisation_id=organisation.id,
            user_id=context.user_id,
            **changed,
        )
    db.commit()
    return _company(organisation, context.role)


@router.get("/organisations/{organisation_id}/people")
def list_people(context: Owner) -> People:
    db, organisation_id = context.db, context.organisation.id
    members = db.execute(
        select(AppUser.id, AppUser.email, Membership.role)
        .join(Membership, Membership.user_id == AppUser.id)
        .where(Membership.organisation_id == organisation_id)
        .order_by(AppUser.email)
    ).all()
    invitations = db.scalars(
        select(Invitation)
        .where(Invitation.organisation_id == organisation_id, Invitation.expires_at > func.now())
        .order_by(Invitation.created_at)
    ).all()
    return People(
        members=[Member(user_id=id_, email=email, role=role) for id_, email, role in members],
        invitations=[_sent(item) for item in invitations],
    )


def _sent(item: Invitation) -> InvitationSent:
    return InvitationSent(
        id=item.id, email=item.email, role=item.role, expires_at=item.expires_at, mail=item.mail
    )


@router.post("/organisations/{organisation_id}/invitations", status_code=201)
def invite(body: InvitationIn, context: Owner) -> InvitationSent:
    db, organisation_id = context.db, context.organisation.id
    member = db.scalar(
        select(func.count())
        .select_from(Membership)
        .join(AppUser, AppUser.id == Membership.user_id)
        .where(Membership.organisation_id == organisation_id, AppUser.email == body.email)
    )
    if member:
        raise HTTPException(409, f"{body.email} is already a member.")
    most = get_settings().max_invitations_per_hour
    if _done_by_me(db, "member_invited", timedelta(hours=1)) >= most:
        raise HTTPException(429, f"You can send {most} invitations in an hour. Try again later.")
    db.execute(
        delete(Invitation).where(
            Invitation.organisation_id == organisation_id, Invitation.email == body.email
        )
    )
    invitation = Invitation(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        email=body.email,
        role=body.role.value,
        invited_by=context.user_id,
        expires_at=datetime.now(UTC) + timedelta(days=INVITATION_DAYS),
    )
    mail.prepare(db, invitation)
    db.add(invitation)
    db.flush()
    audit.record(
        db,
        "member_invited",
        organisation_id=organisation_id,
        user_id=context.user_id,
        email=body.email,
        role=body.role.value,
    )
    db.commit()
    return _sent(invitation)


@router.delete("/organisations/{organisation_id}/invitations/{invitation_id}", status_code=204)
def withdraw_invitation(invitation_id: uuid.UUID, context: Owner) -> None:
    removed = context.db.execute(
        delete(Invitation)
        .where(
            Invitation.id == invitation_id, Invitation.organisation_id == context.organisation.id
        )
        .returning(Invitation.email)
    ).scalar()
    if removed is None:
        raise HTTPException(404, "There is no such invitation.")
    audit.record(
        context.db,
        "invitation_withdrawn",
        organisation_id=context.organisation.id,
        user_id=context.user_id,
        email=removed,
    )
    context.db.commit()


def _member(db: Session, organisation_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    """Locks the owners first, so two owners cannot remove each other at once."""
    owners = db.scalars(
        select(Membership)
        .where(Membership.organisation_id == organisation_id, Membership.role == Role.owner.value)
        .order_by(Membership.user_id)
        .with_for_update()
    ).all()
    membership = db.get(Membership, (organisation_id, user_id))
    if membership is None:
        raise HTTPException(404, "There is no such member.")
    if [owner.user_id for owner in owners] == [user_id]:
        raise HTTPException(409, "A company needs an owner. Make someone else owner first.")
    return membership


@router.put("/organisations/{organisation_id}/members/{user_id}", status_code=204)
def change_role(user_id: uuid.UUID, body: RoleIn, context: Owner) -> None:
    db, organisation_id = context.db, context.organisation.id
    _member(db, organisation_id, user_id)
    db.execute(
        update(Membership)
        .where(Membership.organisation_id == organisation_id, Membership.user_id == user_id)
        .values(role=body.role.value)
    )
    audit.record(
        db,
        "role_changed",
        organisation_id=organisation_id,
        user_id=context.user_id,
        member=str(user_id),
        role=body.role.value,
    )
    db.commit()


@router.delete("/organisations/{organisation_id}/members/{user_id}", status_code=204)
def remove_member(user_id: uuid.UUID, context: Owner) -> None:
    db, organisation_id = context.db, context.organisation.id
    db.delete(_member(db, organisation_id, user_id))
    audit.record(
        db,
        "member_removed",
        organisation_id=organisation_id,
        user_id=context.user_id,
        member=str(user_id),
    )
    db.commit()


@router.get("/organisations/{organisation_id}/activity")
def list_activity(context: Owner) -> list[Activity]:
    rows = context.db.execute(
        select(AuditLog, AppUser.email)
        .outerjoin(AppUser, AppUser.id == AuditLog.user_id)
        .where(AuditLog.organisation_id == context.organisation.id)
        .order_by(AuditLog.id.desc())
        .limit(100)
    ).all()
    return [
        Activity(
            id=log.id, action=log.action, email=email, detail=log.detail, created_at=log.created_at
        )
        for log, email in rows
    ]


@router.get("/organisations/{organisation_id}/export", response_class=Response)
def export_data(context: Owner) -> Response:
    with a_place():
        content = export_zip(context.db, context.organisation.id)
    audit.record(
        context.db,
        "data_exported",
        organisation_id=context.organisation.id,
        user_id=context.user_id,
    )
    context.db.commit()
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="company-data.zip"'},
    )


@router.post("/organisations/{organisation_id}/delete", status_code=204)
def delete_company(body: DeleteIn, context: Owner) -> None:
    db, organisation = context.db, context.organisation
    if body.confirm_name.strip() != organisation.name:
        raise HTTPException(422, "The name does not match. Nothing was deleted.")
    audit.record(db, "company_deleted", organisation_id=organisation.id, user_id=context.user_id)
    # A job that is running is locked, and the answer to a question can take minutes.
    db.execute(text("select set_config('lock_timeout', :wait, true)"), {"wait": PATIENCE})
    # Years of orders take longer than a question may.
    db.execute(text("set local statement_timeout = '80s'"))
    try:
        db.execute(delete(Organisation).where(Organisation.id == organisation.id))
    except OperationalError as problem:
        if not isinstance(problem.orig, LockNotAvailable):
            raise
        raise HTTPException(
            409,
            "An import, a report or a question to the assistant is still running. Nothing was "
            "deleted. Try again in a few minutes.",
        ) from None
    db.commit()
    MEMORY.forget(organisation.id)
