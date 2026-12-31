"""Suggestions over HTTP."""

from fastapi import APIRouter

from app.insights.actions import Actions, actions
from app.insights.dates import InSharedDates

router = APIRouter(prefix="/organisations/{organisation_id}", tags=["actions"])


@router.get("/actions")
def read_actions(chosen: InSharedDates) -> Actions:
    return actions(chosen)
