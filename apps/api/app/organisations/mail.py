"""Mails an invitation, in the worker.

The invitation works without the mail: the person sees it after signing in. So
a mail server that is away delays nothing, and the people screen says when a
mail could not be sent.
"""

import logging
import re
import smtplib
import ssl
import uuid
from contextlib import suppress
from datetime import timedelta
from email.message import EmailMessage
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.jobs import enqueue, register, waiting_outside
from app.core.models import Invitation, Organisation

log = logging.getLogger(__name__)

SEND = "send_invitation"
SECONDS = 15.0
PAUSES = (timedelta(minutes=1), timedelta(minutes=10), timedelta(hours=1))
"""How long to wait before each new try."""

SUBJECT = "You are invited to a company in AI Business Analyzer"
TEXT = """\
An owner of {company} invited you to see its figures in AI Business Analyzer, as {role}.

To join, open {address} and sign in with this email address, {email}. If you \
have no account yet, create one with the same address.

The invitation ends on {end}. If you do not know this company, ignore this \
email. Nothing happens then.
"""

_ADDRESS = re.compile(r"://|www\.|\w\.\w{2,}")


def prepare(session: Session, invitation: Invitation) -> None:
    """Queues the mail for a new invitation, on a server that can send one."""
    if get_settings().mail_server:
        invitation.mail = "waiting"
        enqueue(session, invitation.organisation_id, SEND, invitation_id=str(invitation.id))


def _company(name: str) -> str:
    """Anybody can name a company. Our mail must not bring a stranger's link."""
    return "a company" if _ADDRESS.search(name) else f"“{name}”"


def _write(invitation: Invitation, organisation: Organisation) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = SUBJECT
    message["From"] = get_settings().mail_from
    message["To"] = invitation.email
    end = invitation.expires_at
    message.set_content(
        TEXT.format(
            company=_company(organisation.name),
            role=invitation.role,
            address=get_settings().public_url,
            email=invitation.email,
            end=f"{end.day} {end:%B %Y}",
        )
    )
    return message


def _deliver(message: EmailMessage) -> None:
    settings = get_settings()
    host, _, port = settings.mail_server.rpartition(":")
    # Without this, smtplib takes any certificate.
    checked = ssl.create_default_context()
    if settings.mail_security == "tls":
        server = smtplib.SMTP_SSL(host, int(port), timeout=SECONDS, context=checked)
    else:
        server = smtplib.SMTP(host, int(port), timeout=SECONDS)
    try:
        if settings.mail_security == "starttls":
            server.starttls(context=checked)
        if settings.mail_user:
            server.login(settings.mail_user, settings.mail_password.get_secret_value())
        server.send_message(message)
        # The mail is on its way now. A wrong goodbye must not send it again.
        with suppress(OSError):
            server.quit()
    finally:
        server.close()


def _is_final(problem: OSError) -> bool:
    """The server understood and said no. Asking again would change nothing."""
    if isinstance(problem, smtplib.SMTPRecipientsRefused):
        return all(code >= 500 for code, _ in problem.recipients.values())
    return isinstance(problem, smtplib.SMTPResponseException) and problem.smtp_code >= 500


def send_invitation(session: Session, payload: dict[str, Any]) -> None:
    invitation_id = uuid.UUID(payload["invitation_id"])
    invitation = session.get(Invitation, invitation_id)
    if invitation is None or invitation.mail != "waiting":
        return
    organisation = session.get_one(Organisation, invitation.organisation_id)
    message = _write(invitation, organisation)
    try:
        # Longer than one answer may take, because sending needs several.
        with waiting_outside(session, SECONDS * 8):
            _deliver(message)
    except OSError as problem:  # also every error of smtplib
        tries = payload.get("tries", 1)
        log.warning("An invitation was not mailed, try %s: %s", tries, type(problem).__name__)
        if _is_final(problem) or tries > len(PAUSES):
            _mark(session, invitation_id, "failed")
        else:
            enqueue(
                session,
                organisation.id,
                SEND,
                after=PAUSES[tries - 1],
                invitation_id=str(invitation_id),
                tries=tries + 1,
            )
    else:
        _mark(session, invitation_id, "sent")


def _mark(session: Session, invitation_id: uuid.UUID, mail: str) -> None:
    """Nothing happens when it was accepted or withdrawn meanwhile."""
    session.execute(update(Invitation).where(Invitation.id == invitation_id).values(mail=mail))


def _failed(session: Session, payload: dict[str, Any], _message: str) -> None:
    _mark(session, uuid.UUID(payload["invitation_id"]), "failed")


register(SEND, send_invitation, _failed, lane="mail")
