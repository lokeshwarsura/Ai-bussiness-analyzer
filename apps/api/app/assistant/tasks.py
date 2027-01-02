"""Answers a question in the worker."""

import uuid
from datetime import UTC, datetime
from functools import partial
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assistant import provider
from app.core.config import get_settings
from app.core.jobs import enqueue, register, waiting_outside
from app.core.models import Organisation, Question
from app.organisations.context import OrgContext, Role
from app.reports.tasks import committed_uploads

ANSWER = "answer_question"
LANE = "assistant"

EARLIER = 6
"""How many earlier questions the model gets with a new one."""
OFF = "The assistant was turned off before this was answered."
NOT_SET_UP = "The assistant is not set up on this server."
CHANGED = (
    "Your data changed while this was answered, so its figures would not fit together. Ask again."
)


def ask(session: Session, question: Question) -> None:
    session.add(question)
    enqueue(session, question.organisation_id, ANSWER, question_id=str(question.id))


def _text(answer: dict[str, Any]) -> str:
    return " ".join(
        "".join(part["text"] for part in paragraph["parts"]) for paragraph in answer["paragraphs"]
    )


def _earlier(session: Session, question: Question) -> list[tuple[str, str]]:
    found = session.scalars(
        select(Question)
        .where(
            Question.organisation_id == question.organisation_id,
            Question.user_id == question.user_id,
            Question.status == "answered",
            Question.created_at < question.created_at,
        )
        .order_by(Question.created_at.desc())
        .limit(EARLIER)
    ).all()
    return [(item.question, _text(item.answer or {"paragraphs": []})) for item in reversed(found)]


def _is_on(session: Session, organisation_id: uuid.UUID) -> bool:
    query = select(Organisation.assistant_on).where(Organisation.id == organisation_id)
    return bool(session.scalar(query))


def answer_question(session: Session, payload: dict[str, Any]) -> None:
    from app.assistant.conversation import Outcome, Stopped, answer

    question_id = uuid.UUID(payload["question_id"])
    question = session.get(Question, question_id)
    if question is None or question.status != "waiting":
        return
    organisation = session.get_one(Organisation, question.organisation_id)

    def wanted() -> bool:
        """Asked anew each time. The person or an owner can change it meanwhile."""
        there = session.scalar(select(Question.id).where(Question.id == question_id))
        return there is not None and _is_on(session, organisation.id)

    settings = get_settings()
    used = committed_uploads(session, organisation.id)
    if settings.anthropic_api_key is None:
        outcome = Outcome("failed", failure=NOT_SET_UP)
    else:
        try:
            outcome = answer(
                provider.client(),
                settings.assistant_model,
                question.question,
                _earlier(session, question),
                OrgContext(session, question.user_id, organisation, Role.viewer),
                datetime.now(UTC),
                wanted,
                partial(waiting_outside, session),
            )
        except Stopped:
            outcome = Outcome("failed", failure=OFF)
    if outcome.status == "answered" and used != committed_uploads(session, organisation.id):
        outcome = Outcome("failed", failure=CHANGED)
    found = session.get(Question, question_id, populate_existing=True, with_for_update=True)
    if found is None:
        return  # the person started again
    found.status, found.failure = outcome.status, outcome.failure
    found.answer = outcome.answer.model_dump(mode="json") if outcome.answer else None
    found.finished_at = func.now()


def _mark_failed(session: Session, payload: dict[str, Any], message: str) -> None:
    question = session.get(Question, uuid.UUID(payload["question_id"]))
    if question and question.status == "waiting":
        question.status, question.failure, question.finished_at = "failed", message, func.now()


register(ANSWER, answer_question, _mark_failed, lane=LANE)
