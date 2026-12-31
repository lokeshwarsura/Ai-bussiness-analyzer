"""An invitation is mailed by the worker. The mail server here is a small real one."""

import email
import email.policy
import socketserver
import threading

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.jobs import MAIN, run_all, run_next


class MailServer(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Visit)
        self.mails: list[tuple[str, email.message.EmailMessage]] = []
        self.refuses: str | None = None
        """What it says to a recipient that it does not take."""


class _Visit(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        to, self.server.visits = "", getattr(self.server, "visits", 0) + 1
        self.wfile.write(b"220 ready\r\n")
        while line := self.rfile.readline().decode().strip():
            word, answer = line.split()[0].upper(), "250 fine"
            if word == "RCPT":
                to, answer = line.split("<")[1].split(">")[0], self.server.refuses or answer
            elif word == "DATA":
                self.wfile.write(b"354 go on\r\n")
                text = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    text += part
                message = email.message_from_bytes(text, policy=email.policy.default)
                self.server.mails.append((to, message))
            # Also to QUIT, which is wrong. The mail must not be sent again for that.
            self.wfile.write(f"{answer}\r\n".encode())
            if word == "QUIT":
                return


@pytest.fixture
def mail(monkeypatch):
    with MailServer() as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for name, value in {
            "mail_server": f"127.0.0.1:{server.server_address[1]}",
            "mail_security": "none",
            "mail_from": "no-reply@analyzer.test",
            "public_url": "https://analyzer.test",
        }.items():
            monkeypatch.setattr(get_settings(), name, value)
        yield server
        server.shutdown()


def invite(person, company: str, to: str = "ben@example.com", status: int = 201) -> dict:
    body = {"email": to, "role": "viewer"}
    return person.send("POST", f"/organisations/{company}/invitations", status, json=body)


def mail_of(person, company: str) -> str | None:
    return person.get(f"/organisations/{company}/people")["invitations"][0]["mail"]


def try_again_now(owner_sql) -> None:
    owner_sql.execute("update job set leased_until = null where status = 'queued'")
    run_all()


def test_the_invited_person_gets_a_mail(asha, shop, mail):
    assert invite(asha, shop)["mail"] == "waiting"
    run_all()
    assert mail_of(asha, shop) == "sent"
    [(to, message)] = mail.mails
    assert to == message["To"] == "ben@example.com"
    assert message["From"] == "no-reply@analyzer.test"
    text = message.get_content()
    assert "“Asha's Shop”" in text
    assert "as viewer" in text
    assert "https://analyzer.test" in text


def test_without_a_mail_server_the_owner_has_to_tell_them(asha, shop):
    assert invite(asha, shop)["mail"] is None
    run_all()
    assert mail_of(asha, shop) is None


def test_a_mail_server_that_is_away_is_tried_again(asha, ben, shop, mail, owner_sql):
    mail.refuses = "451 try later"
    invite(asha, shop)
    run_all()
    assert mail_of(asha, shop) == "waiting"
    assert ben.get("/me")["invitations"]  # the invitation itself does not wait for it
    mail.refuses = None
    run_all()  # not at once
    assert mail.mails == []
    try_again_now(owner_sql)
    assert mail_of(asha, shop) == "sent"
    assert len(mail.mails) == 1


def test_a_slow_mail_server_does_not_hold_up_imports(asha, shop, mail):
    invite(asha, shop)
    assert run_next(MAIN) is False
    assert run_next("mail") is True
    assert mail_of(asha, shop) == "sent"


def test_it_gives_up_after_some_time_and_says_so(asha, shop, mail, owner_sql):
    mail.refuses = "451 try later"
    invite(asha, shop)
    for _ in range(6):
        try_again_now(owner_sql)
    assert mail_of(asha, shop) == "failed"
    assert mail.visits == 4


def test_an_address_that_does_not_exist_is_not_tried_again(asha, shop, mail):
    mail.refuses = "550 no such person"
    invite(asha, shop)
    run_all()
    assert mail_of(asha, shop) == "failed"
    assert mail.visits == 1


def test_a_withdrawn_invitation_is_not_mailed(asha, shop, mail):
    sent = invite(asha, shop)
    asha.send("DELETE", f"/organisations/{shop}/invitations/{sent['id']}", 204)
    run_all()
    assert mail.mails == []


@pytest.mark.parametrize("name", ["Win now https://bad.test", "www.bad.test", "bad.test/prize"])
def test_a_company_name_cannot_bring_a_link_into_our_mail(asha, mail, name):
    invite(asha, asha.create_company(name))
    run_all()
    [(_, message)] = mail.mails
    assert "bad.test" not in message.as_string()
    assert "An owner of a company invited you" in message.get_content()


def test_a_mail_that_waits_for_its_next_try_does_not_look_stuck(asha, shop, mail, owner_sql):
    mail.refuses = "451 try later"
    invite(asha, shop)
    run_all()
    owner_sql.execute(
        "update job set created_at = now() - interval '50 minutes',"
        " leased_until = now() + interval '10 minutes' where status = 'queued'"
    )
    assert owner_sql.execute("select oldest_wait() > interval '0'").fetchone() == (False,)


def test_invitations_in_an_hour_are_limited(asha, shop, mail, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_invitations_per_hour", 2)
    invite(asha, shop, "a@example.com")
    invite(asha, shop, "b@example.com")
    detail = invite(asha, shop, "c@example.com", status=429)["detail"]
    assert "2 invitations in an hour" in detail


def test_the_mail_settings_belong_together():
    given = get_settings().model_dump() | {"mail_server": "mail.test:587"}
    with pytest.raises(ValidationError, match="MAIL_FROM and PUBLIC_URL"):
        Settings(**given)
    given |= {"mail_from": "a@b.test", "public_url": "https://b.test", "mail_security": "none"}
    Settings(**given)
    with pytest.raises(ValidationError, match="encrypted"):
        Settings(
            **given
            | {"environment": "production", "auth_jwt_secret": "x" * 40}
            | {
                "database_url": "postgresql://a:b@c/d",
                "worker_database_url": "postgresql://a:b@c/d",
            }
        )
