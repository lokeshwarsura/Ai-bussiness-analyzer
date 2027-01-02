"""Who is asking, for which company, and whether their role allows it.

`require` is the only way a route gets company data. It checks membership on
every request and answers 404 to outsiders, so they cannot learn that a
company exists.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from fastapi import Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.auth.identity import Current, signed_in
from app.core.db import enter_organisation
from app.core.models import Membership, Organisation


class Role(StrEnum):
    owner = "owner"
    analyst = "analyst"
    viewer = "viewer"


_RANK = {Role.viewer: 0, Role.analyst: 1, Role.owner: 2}


@dataclass(frozen=True)
class OrgContext:
    db: Session
    user_id: uuid.UUID
    organisation: Organisation
    role: Role


def require(minimum: Role) -> Callable[..., OrgContext]:
    def dependency(
        organisation_id: Annotated[uuid.UUID, Path()],
        current: Annotated[Current, Depends(signed_in)],
    ) -> OrgContext:
        membership = current.db.get(Membership, (organisation_id, current.user_id))
        if membership is None:
            raise HTTPException(404, "There is no such company, or you are not a member of it.")
        role = Role(membership.role)
        if _RANK[role] < _RANK[minimum]:
            raise HTTPException(403, f"Your role is {role}. This needs the {minimum} role.")
        enter_organisation(current.db, organisation_id)
        organisation = current.db.get_one(Organisation, organisation_id)
        return OrgContext(current.db, current.user_id, organisation, role)

    return dependency


Viewer = Annotated[OrgContext, Depends(require(Role.viewer))]
Analyst = Annotated[OrgContext, Depends(require(Role.analyst))]
Owner = Annotated[OrgContext, Depends(require(Role.owner))]
