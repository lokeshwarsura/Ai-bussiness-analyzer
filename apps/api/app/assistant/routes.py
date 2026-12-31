"""The assistant over HTTP. The worker answers."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.assistant.check import Reply
from app.assistant.tasks import ANSWER, NOT_SET_UP, ask
from app.core import audit
from app.core.config import get_settings
from app.core.models import Job, Question
from app.organisations.context import OrgContext, Owner, Viewer

router = APIRouter(prefix="/organisations/{organisation_id}/assistant", tags=["assistant"])

KEPT = 50
"""How many questions of a person stay."""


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
    model: str
    questions: list[QuestionOut]
    """Your own, the oldest first. Nobody else gets them."""


class Switch(BaseModel):
    on: bool


def _out(question: Question) -> QuestionOut:
    return QuestionOut.model_validate(question, from_attributes=True)


def _own(context: OrgContext):
    return (
        Question.organisation_id == context.organisation.id,
        Question.user_id == context.user_id,
    )


@router.get("")
def read_assistant(context: Viewer) -> Assistant:
    settings = get_settings()
    questions = context.db.scalars(
        select(Question).where(*_own(context)).order_by(Question.created_at, Question.id)
    )
    return Assistant(
        on=context.organisation.assistant_on,
        set_up=settings.anthropic_api_key is not None,
        model=settings.assistant_model,
        questions=[_out(question) for question in questions],
    )


@router.put("")
def switch_assistant(body: Switch, context: Owner) -> Assistant:
    if context.organisation.assistant_on != body.on:
        context.organisation.assistant_on = body.on
        audit.record(
            context.db,
            "assistant_on" if body.on else "assistant_off",
            organisation_id=context.organisation.id,
            user_id=context.user_id,
        )
        context.db.commit()
    return read_assistant(context)


@router.post("/questions", status_code=201)
def ask_question(body: QuestionIn, context: Viewer) -> QuestionOut:
    db, organisation, settings = context.db, context.organisation, get_settings()
    if settings.anthropic_api_key is None:
        raise HTTPException(409, NOT_SET_UP)
    if not organisation.assistant_on:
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
    question = Question(
        id=uuid.uuid4(),
        organisation_id=organisation.id,
        user_id=context.user_id,
        question=body.question,
        status="waiting",
    )
    ask(db, question)
    try:
        db.flush()
    except IntegrityError:  # one that is waiting already
        raise HTTPException(409, "Wait for the answer to your last question.") from None
    old = (
        select(Question.id)
        .where(*_own(context))
        .order_by(Question.created_at.desc(), Question.id)
        .offset(KEPT)
    )
    db.execute(delete(Question).where(*_own(context), Question.id.in_(old)))
    db.commit()
    db.refresh(question)
    return _out(question)


@router.delete("/questions", status_code=204)
def start_again(context: Viewer) -> None:
    """Deletes your questions and their answers."""
    context.db.execute(delete(Question).where(*_own(context)))
    context.db.commit()
