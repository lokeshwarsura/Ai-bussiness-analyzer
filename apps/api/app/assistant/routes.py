"""The assistant over HTTP. The worker answers."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.assistant.check import Reply
from app.assistant.provider import Company, company, model_names, terms
from app.assistant.tasks import ANSWER, NOT_SET_UP, ask, is_on
from app.core import audit
from app.core.config import get_settings
from app.core.models import Job, Question
from app.insights.actions import actions
from app.insights.dates import shared_dates
from app.metrics.figure import PeriodOut
from app.metrics.period import Preset
from app.organisations.context import OrgContext, Owner, Viewer
from app.reports.tasks import committed_uploads

router = APIRouter(prefix="/organisations/{organisation_id}/assistant", tags=["assistant"])

KEPT = 50
"""How many questions of a person stay."""
WRITINGS_KEPT = 30
Task = Literal["analysis", "summary", "team", "plan", "win_back", "reviews"]
NEEDS_NO_SALES = ("reviews",)


class QuestionIn(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


class QuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    status: Literal["waiting", "answered", "rejected", "failed"]
    """Rejected: the model answered with a figure that no look-up returned. The
    answer then has only the sources that were looked up."""
    answer: Reply | None
    failure: str | None
    created_at: datetime


class Assistant(BaseModel):
    on: bool
    set_up: bool
    """Whether this server has a key for the model provider."""
    provider: Company
    free: bool
    """The key is a free one of Google, so Google uses what it gets to improve its
    products, and people there may read it."""
    agreed_before: bool
    """An owner turned it on for another provider or under other terms, so it is off
    until an owner does that again."""
    model: str
    backup_models: list[str]
    """Of the same provider. One of them answers while the first cannot."""
    questions: list[QuestionOut]
    """Your own, the oldest first. Nobody else gets them."""


class Switch(BaseModel):
    on: bool


Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class WritingIn(BaseModel):
    task: Task
    preset: Preset = "last_12_months"
    start: date | None = None
    end: date | None = None
    action: Annotated[str, StringConstraints(max_length=600)] | None = None
    """The title of the recommendation that a plan is for."""
    notes: Short | None = None


class WritingOut(BaseModel):
    id: uuid.UUID
    task: Task
    period: PeriodOut | None
    action: str | None
    notes: str | None
    status: Literal["waiting", "answered", "rejected", "failed"]
    answer: Reply | None
    failure: str | None
    created_at: datetime
    outdated: bool
    """Files were added or undone since, so its figures can differ from the screens."""


def _out(question: Question) -> QuestionOut:
    return QuestionOut.model_validate(question, from_attributes=True)


def _own(context: OrgContext, *, writings: bool = False):
    return (
        Question.organisation_id == context.organisation.id,
        Question.user_id == context.user_id,
        (Question.task != "question") if writings else (Question.task == "question"),
    )


@router.get("")
def read_assistant(context: Viewer) -> Assistant:
    settings, organisation = get_settings(), context.organisation
    model, *backups = model_names(settings)
    questions = context.db.scalars(
        select(Question).where(*_own(context)).order_by(Question.created_at, Question.id)
    )
    return Assistant(
        on=is_on(organisation),
        set_up=company(settings) is not None,
        provider=company(settings) or "google",
        free=terms(settings) in (None, "google_free"),
        agreed_before=organisation.assistant_on and not is_on(organisation),
        model=model,
        backup_models=backups,
        questions=[_out(question) for question in questions],
    )


@router.put("")
def switch_assistant(body: Switch, context: Owner) -> Assistant:
    organisation = context.organisation
    if is_on(organisation) != body.on or organisation.assistant_on != body.on:
        organisation.assistant_on = body.on
        organisation.assistant_with = terms(get_settings()) if body.on else None
        audit.record(
            context.db,
            "assistant_on" if body.on else "assistant_off",
            organisation_id=organisation.id,
            user_id=context.user_id,
        )
        context.db.commit()
    return read_assistant(context)


@router.post("/questions", status_code=201)
def ask_question(body: QuestionIn, context: Viewer) -> QuestionOut:
    question = _new(context, question=body.question)
    _start(context, question, KEPT, "Wait for the answer to your last question.")
    return _out(question)


def _new(context: OrgContext, **values) -> Question:
    return Question(
        id=uuid.uuid4(),
        organisation_id=context.organisation.id,
        user_id=context.user_id,
        status="waiting",
        **values,
    )


def _start(context: OrgContext, question: Question, kept: int, wait: str) -> None:
    """Hands it to the worker, if this person and this company can have one now."""
    db, organisation, settings = context.db, context.organisation, get_settings()
    if company(settings) is None:
        raise HTTPException(409, NOT_SET_UP)
    if not is_on(organisation):
        raise HTTPException(409, "The assistant is off. An owner can turn it on in Settings.")
    # From the jobs, because a question that was deleted has been paid for as well.
    recent = db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.organisation_id == organisation.id,
            Job.kind == ANSWER,
            Job.created_at > datetime.now(UTC) - timedelta(hours=1),
        )
    )
    if recent >= settings.max_questions_per_hour:
        raise HTTPException(429, "That is a lot of questions in one hour. Try again later.")
    ask(db, question)
    try:
        db.flush()
    except IntegrityError:  # one that is waiting already
        raise HTTPException(409, wait) from None
    own = _own(context, writings=question.task != "question")
    old = select(Question.id).where(*own).order_by(Question.created_at.desc(), Question.id)
    db.execute(delete(Question).where(*own, Question.id.in_(old.offset(kept))))
    db.commit()
    db.refresh(question)


@router.delete("/questions", status_code=204)
def start_again(context: Viewer) -> None:
    """Deletes your questions and their answers."""
    context.db.execute(delete(Question).where(*_own(context)))
    context.db.commit()


# --- Texts --------------------------------------------------------------------


def _writing(question: Question, uploads: list[str]) -> WritingOut:
    about = question.about
    dates = about.get("start") and about.get("end")
    return WritingOut(
        id=question.id,
        task=question.task,
        period=PeriodOut(start=about["start"], end=about["end"]) if dates else None,
        action=about.get("action"),
        notes=about.get("notes"),
        status=question.status,
        answer=Reply.model_validate(question.answer) if question.answer else None,
        failure=question.failure,
        created_at=question.created_at,
        outdated=about.get("uploads") != uploads,
    )


@router.get("/writings")
def read_writings(context: Viewer) -> list[WritingOut]:
    """Your own, the newest first. Nobody else gets them."""
    found = context.db.scalars(
        select(Question)
        .where(*_own(context, writings=True))
        .order_by(Question.created_at.desc(), Question.id)
    )
    uploads = committed_uploads(context.db, context.organisation.id)
    return [_writing(question, uploads) for question in found]


@router.post("/writings", status_code=201)
def write_text(body: WritingIn, context: Viewer) -> WritingOut:
    chosen = shared_dates(context, body.preset, body.start, body.end)
    if chosen.period is None and body.task not in NEEDS_NO_SALES:
        raise HTTPException(409, "There is nothing to write about yet. Add a sales file first.")
    if (body.action is not None) != (body.task == "plan"):
        raise HTTPException(422, "A plan needs a recommendation, and nothing else has one.")
    if body.action and body.action not in {item.title for item in actions(chosen).actions}:
        raise HTTPException(
            409, "This recommendation is not there for these dates any more. Choose another one."
        )
    uploads = committed_uploads(context.db, context.organisation.id)
    about = {"action": body.action, "notes": body.notes or None, "uploads": uploads}
    if chosen.period:
        about |= {"start": str(chosen.period.start), "end": str(chosen.period.end)}
    writing = _new(context, task=body.task, question=body.task, about=about)
    _start(context, writing, WRITINGS_KEPT, "Wait until the last text or answer is finished.")
    return _writing(writing, uploads)


@router.delete("/writings/{writing_id}", status_code=204)
def delete_writing(writing_id: uuid.UUID, context: Viewer) -> None:
    gone = context.db.execute(
        delete(Question).where(*_own(context, writings=True), Question.id == writing_id)
    )
    if not gone.rowcount:
        raise HTTPException(404, "This text does not exist any more.")
    context.db.commit()
