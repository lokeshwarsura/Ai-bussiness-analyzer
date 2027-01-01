"""Analyses that run in the worker, and which of their results still count.

A run remembers the imports it used. The screens only show a run whose imports
are exactly the ones the company has now, so a result can never outlive the
data it came from.
"""

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.jobs import enqueue, register
from app.core.models import AnalysisRun, Organisation, Upload

RUN = "run_analysis"
LANE = "analyses"

Kind = Literal["churn_risk", "review_themes", "forecast"]
State = Literal["no_data", "not_started", "waiting", "failed", "ready"]


@dataclass(frozen=True)
class _Analysis:
    needs: str
    also_uses: tuple[str, ...] = ()
    # Raise this when the method changes, so older results are worked out again.
    version: int = 1


ANALYSES: dict[Kind, _Analysis] = {
    "churn_risk": _Analysis(needs="subscriptions", also_uses=("sales",), version=2),
    "review_themes": _Analysis(needs="reviews", version=4),
    "forecast": _Analysis(needs="sales"),
}


def inputs(session: Session, organisation_id: uuid.UUID, kind: Kind) -> list[str] | None:
    """The method and the imports it would use now. None without its main upload."""
    analysis = ANALYSES[kind]
    uploads = session.execute(
        select(Upload.id, Upload.dataset)
        .where(
            Upload.organisation_id == organisation_id,
            Upload.status == "committed",
            Upload.dataset.in_((analysis.needs, *analysis.also_uses)),
        )
        .order_by(Upload.version)
    ).all()
    if not any(upload.dataset == analysis.needs for upload in uploads):
        return None
    return [f"version {analysis.version}", *(str(upload.id) for upload in uploads)]


def _current(
    session: Session, organisation_id: uuid.UUID, kind: Kind, wanted: list[str]
) -> AnalysisRun | None:
    return session.scalars(
        select(AnalysisRun)
        .where(
            AnalysisRun.organisation_id == organisation_id,
            AnalysisRun.kind == kind,
            AnalysisRun.inputs == wanted,
        )
        .order_by(AnalysisRun.created_at.desc())
        .limit(1)
    ).first()


def refresh(session: Session, organisation_id: uuid.UUID) -> None:
    """Queue what the current imports have no result for. Call it in the same
    transaction as the import or undo, after it."""
    for kind in ANALYSES:
        wanted = inputs(session, organisation_id, kind)
        if wanted is None:
            continue
        run = _current(session, organisation_id, kind, wanted)
        if run is None or run.status == "failed":
            _start(session, organisation_id, kind, wanted)


def _start(session: Session, organisation_id: uuid.UUID, kind: Kind, wanted: list[str]) -> None:
    run = AnalysisRun(
        id=uuid.uuid4(), organisation_id=organisation_id, kind=kind, status="queued", inputs=wanted
    )
    session.add(run)
    enqueue(session, organisation_id, RUN, run_id=str(run.id))
    session.flush()


def latest(
    session: Session, organisation_id: uuid.UUID, kind: Kind
) -> tuple[State, AnalysisRun | None]:
    wanted = inputs(session, organisation_id, kind)
    if wanted is None:
        return "no_data", None
    run = _current(session, organisation_id, kind, wanted)
    if run is None:
        return "not_started", None
    states: dict[str, State] = {"queued": "waiting", "failed": "failed", "done": "ready"}
    return states[run.status], run


def start_again(session: Session, organisation_id: uuid.UUID, kind: Kind) -> State:
    """For a run that failed, or data from before this analysis existed."""
    state, _ = latest(session, organisation_id, kind)
    if state in ("not_started", "failed"):
        wanted = inputs(session, organisation_id, kind)
        assert wanted is not None  # noqa: S101  (the state would be no_data)
        _start(session, organisation_id, kind, wanted)
        return "waiting"
    return state


def _analyse(session: Session, organisation: Organisation, kind: Kind) -> dict[str, Any]:
    # Imported here, so neither the API nor the worker loads these large libraries.
    if kind == "churn_risk":
        from app.analytics import churn_risk

        return churn_risk.analyse(session, organisation)
    if kind == "forecast":
        from app.analytics import forecast

        return forecast.analyse(session, organisation)
    from app.analytics import review_themes

    return review_themes.analyse(session, organisation)


def run_analysis(session: Session, payload: dict[str, Any]) -> None:
    run = session.get(AnalysisRun, uuid.UUID(payload["run_id"]))
    if run is None or run.status != "queued":
        return
    organisation = session.get_one(Organisation, run.organisation_id)
    if run.inputs == inputs(session, organisation.id, run.kind):
        result = _analyse(session, organisation, run.kind)
        # An import or undo may have finished meanwhile. It queued its own run.
        if run.inputs == inputs(session, organisation.id, run.kind):
            run.result, run.status, run.finished_at = result, "done", func.now()
            session.execute(
                delete(AnalysisRun).where(
                    AnalysisRun.organisation_id == organisation.id,
                    AnalysisRun.kind == run.kind,
                    AnalysisRun.id != run.id,
                    AnalysisRun.status != "queued",
                )
            )
            return
    session.delete(run)


def _mark_failed(session: Session, payload: dict[str, Any], message: str) -> None:
    run = session.get(AnalysisRun, uuid.UUID(payload["run_id"]))
    if run and run.status == "queued":
        run.status, run.failure, run.finished_at = "failed", message, func.now()


register(RUN, run_analysis, _mark_failed, lane=LANE)
