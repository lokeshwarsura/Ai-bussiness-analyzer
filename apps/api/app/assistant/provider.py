"""What the assistant needs from a model, whoever runs it.

Google's Gemini and Anthropic's Claude each have a module that speaks their own
format. The conversation knows only what is written here. Only the worker talks
to them. The web process never loads either.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal, Protocol

from app.core.config import Settings, get_settings

Company = Literal["google", "anthropic"]
Terms = Literal["google_free", "google_paid", "anthropic"]
"""Under which an owner agreed to send figures. Google treats what is sent with a
free key differently from what is sent with a paid one."""


@dataclass(frozen=True)
class Call:
    """A look-up that the model asks for."""

    name: str
    values: Any
    id: str | None = None


@dataclass(frozen=True)
class Result:
    call: Call
    text: str
    failed: bool = False


@dataclass(frozen=True)
class Said:
    """One reply of the model."""

    stopped: Literal["text", "calls", "declined", "long"]
    raw: Any
    """As it came. It goes back unchanged with the next request."""
    text: str = ""
    calls: list[Call] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0


Message = str | Said | list[Result]


class Model(Protocol):
    name: str

    def send(
        self,
        system: str,
        tools: list[dict[str, Any]],
        messages: Sequence[Message],
        seconds: float,
    ) -> Said:
        """Raises a Problem. It never tries again by itself, because first
        somebody has to ask whether the answer is still wanted."""
        ...


class Problem(Exception):
    """Why there is no reply. Never with the provider's own text, which can quote
    what was sent."""

    message = ""
    again = False
    """Whether the same request can succeed in a moment."""
    elsewhere = False
    """Whether another model of this provider can have the same request at once."""

    def __init__(self, kind: str, status: int | None = None, after: float = 0) -> None:
        super().__init__(f"{kind}, status {status}")
        self.status = status
        self.after = after
        """In how many seconds, if the provider says so."""


class Busy(Problem):
    message = "The AI's provider is busy. Try again in a minute."
    again = True


class Away(Problem):
    message = "The AI's provider could not be reached. Try again in a minute."
    again = True


class Unreadable(Problem):
    message = "The model's reply could not be read. Ask again."
    again = True


class Slow(Problem):
    message = "This took too long. Ask for less at once, or try again."


class UsedUp(Problem):
    message = (
        "The AI's provider allows no more requests today. Try again tomorrow. Whoever runs the "
        "server can raise this limit there."
    )


class KeyRefused(Problem):
    message = (
        "The AI's provider does not accept this server's key. Whoever runs the server has to "
        "check it."
    )


class NotAccepted(Problem):
    message = (
        "The AI's provider did not accept the request. Whoever runs the server finds the reason "
        "in its log."
    )


def company(settings: Settings) -> Company | None:
    """Gemini, if there are keys for both."""
    if settings.gemini_api_key:
        return "google"
    return "anthropic" if settings.anthropic_api_key else None


def terms(settings: Settings) -> Terms | None:
    who = company(settings)
    if who == "google":
        return "google_paid" if settings.gemini_paid else "google_free"
    return who


def model_names(settings: Settings) -> list[str]:
    """The one that is asked, and then those that step in when it cannot answer."""
    if company(settings) == "anthropic":
        return [settings.assistant_model]
    backups = (name.strip() for name in settings.gemini_backup_models.split(","))
    return list(dict.fromkeys([settings.gemini_model, *filter(None, backups)]))


@lru_cache
def connection() -> Model:
    # Imported here, so the web process never loads them.
    settings = get_settings()
    if settings.gemini_api_key:
        from app.assistant.gemini import Gemini

        return Gemini(settings.gemini_api_key.get_secret_value(), model_names(settings))
    if settings.anthropic_api_key:
        from app.assistant.claude import Claude

        return Claude(settings.anthropic_api_key.get_secret_value(), settings.assistant_model)
    raise RuntimeError("Neither GEMINI_API_KEY nor ANTHROPIC_API_KEY is set.")
