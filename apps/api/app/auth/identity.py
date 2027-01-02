"""Checks the token issued by the sign-in service. Passwords never come here."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.core.db import app_engine, new_session
from app.core.models import AppUser


class InvalidToken(Exception):
    pass


@dataclass(frozen=True)
class Identity:
    user_id: uuid.UUID
    email: str
    sign_in_session: str


@dataclass(frozen=True)
class Current:
    db: Session
    user_id: uuid.UUID
    email: str


@lru_cache
def _signing_keys(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, timeout=5)


def verify_token(token: str) -> Identity:
    """The accepted algorithms come from our settings, never from the token."""
    settings = get_settings()
    try:
        if settings.auth_jwks_url:
            key = _signing_keys(settings.auth_jwks_url).get_signing_key_from_jwt(token).key
            algorithms = ["ES256", "RS256"]
        else:
            key, algorithms = settings.auth_jwt_secret, ["HS256"]
        claims = jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience=settings.auth_audience,
            issuer=settings.auth_issuer,
            leeway=10,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as problem:
        raise InvalidToken from problem

    # The sign-in service only issues a token with an email once the address is
    # confirmed. Anonymous sessions carry no confirmed address.
    email = (claims.get("email") or "").strip().lower()
    if claims.get("role") != "authenticated" or claims.get("is_anonymous") or not email:
        raise InvalidToken
    return Identity(user_id, email, str(claims.get("session_id") or f"{user_id}:{claims['iat']}"))


_seen: set[Identity] = set()


def _remember(session: Session, identity: Identity) -> None:
    if identity in _seen:
        return
    session.execute(
        insert(AppUser)
        .values(id=identity.user_id, email=identity.email)
        .on_conflict_do_update(index_elements=[AppUser.id], set_={"email": identity.email})
    )
    audit.record_sign_in(session, identity.user_id, identity.sign_in_session)
    session.commit()
    if len(_seen) > 10_000:
        _seen.clear()
    _seen.add(identity)


_bearer = HTTPBearer(auto_error=False, description="Access token from the sign-in service")


def signed_in(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Iterator[Current]:
    try:
        if credentials is None:
            raise InvalidToken
        identity = verify_token(credentials.credentials)
    except InvalidToken:
        raise HTTPException(
            401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"}
        ) from None
    session = new_session(app_engine(), user_id=identity.user_id, email=identity.email)
    try:
        _remember(session, identity)
        yield Current(session, identity.user_id, identity.email)
    finally:
        session.close()
