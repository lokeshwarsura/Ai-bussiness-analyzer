"""Gemini, by Google, over its REST interface.

https://ai.google.dev/api/generate-content
"""

import logging
import time
from collections.abc import Sequence
from typing import Any

import httpx2

from app.assistant.provider import (
    Away,
    Busy,
    Call,
    KeyRefused,
    Message,
    NotAccepted,
    Problem,
    Result,
    Said,
    Slow,
    Unreadable,
    UsedUp,
)

log = logging.getLogger(__name__)

ADDRESS = "https://generativelanguage.googleapis.com/v1beta/models"
LONGEST_REPLY = 16_000
"""In tokens, with what the model thinks before it answers."""
PATIENCE = 40
"""How many seconds a model can take if there are others."""
MINUTE, HOUR = 60, 3600
_DECLINED = {"SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


class Gemini:
    """One request goes to one model. If that one cannot answer, it rests, and the
    same request can go to the next one. Whoever asks decides that, because first
    somebody has to ask whether the answer is still wanted."""

    def __init__(self, key: str, names: Sequence[str], transport: Any = None) -> None:
        self.names = list(names)
        self.name = self.names[0]
        self.rests = dict.fromkeys(self.names, 0.0)
        """Until when, by the clock of the process. All questions share it."""
        # In a header, because an address ends up in logs.
        self.client = httpx2.Client(headers={"x-goog-api-key": key}, transport=transport)

    def send(
        self,
        system: str,
        tools: list[dict[str, Any]],
        messages: Sequence[Message],
        seconds: float,
    ) -> Said:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [_message(message) for message in messages],
            "tools": [
                {
                    "functionDeclarations": [
                        {
                            "name": tool["name"],
                            "description": tool["about"],
                            "parametersJsonSchema": tool["asks"],
                        }
                        for tool in tools
                    ]
                }
            ],
            "generationConfig": {
                "maxOutputTokens": LONGEST_REPLY,
                "thinkingConfig": {"thinkingLevel": "MEDIUM"},
            },
            # Not in the log of the Google project.
            "store": False,
        }
        name = self._next()
        if len(self.names) > 1:
            seconds = min(seconds, PATIENCE)
        try:
            return self._ask(name, body, seconds)
        except Problem as problem:
            if not (rest := _rest(problem)) or len(self.names) == 1:
                raise
            self.rests[name] = time.monotonic() + rest
            log.info("%s rests for %.0f seconds: %s", name, rest, problem)
            if self._ready():
                problem.elsewhere = True
            elif not problem.again and min(self.rests.values()) - time.monotonic() <= MINUTE:
                # Another one is only busy, so there is no need to wait until tomorrow.
                raise Busy(str(problem)) from None
            raise

    def _ready(self) -> list[str]:
        now = time.monotonic()
        return [name for name in self.names if self.rests[name] <= now]

    def _next(self) -> str:
        return next(iter(self._ready()), None) or min(self.names, key=self.rests.__getitem__)

    def _ask(self, name: str, body: dict[str, Any], seconds: float) -> Said:
        address = f"{ADDRESS}/{name}:generateContent"
        try:
            reply = self.client.post(address, json=body, timeout=seconds)
        except httpx2.TimeoutException as problem:
            raise Slow(type(problem).__name__) from None
        except httpx2.TransportError as problem:
            raise Away(type(problem).__name__) from None
        if reply.status_code != 200:
            raise _problem(reply)
        return _said(_json(reply))


def _json(reply: httpx2.Response) -> dict[str, Any]:
    try:
        found = reply.json()
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _said(reply: dict[str, Any]) -> Said:
    usage = reply.get("usageMetadata", {})
    spent = {
        "tokens_in": usage.get("promptTokenCount", 0) + usage.get("toolUsePromptTokenCount", 0),
        "tokens_out": usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    }
    if reply.get("promptFeedback", {}).get("blockReason"):
        return Said("declined", None, **spent)
    first = next(iter(reply.get("candidates", [])), {})
    content, reason = first.get("content", {}), first.get("finishReason")
    if reason in _DECLINED:
        return Said("declined", content, **spent)
    if reason == "MAX_TOKENS":
        return Said("long", content, **spent)
    parts = content.get("parts", [])
    calls = [
        Call(call["name"], call.get("args", {}), call.get("id"))
        for part in parts
        if (call := part.get("functionCall"))
    ]
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    if reason != "STOP" or not (calls or text):
        raise Unreadable(f"stopped with {reason}")
    return Said("calls" if calls else "text", content, text, calls, **spent)


def _message(message: Message) -> dict[str, Any]:
    if isinstance(message, Said):
        # Whole, because its parts carry signatures that have to come back.
        return {**message.raw, "role": "model"}
    if isinstance(message, str):
        return {"role": "user", "parts": [{"text": message}]}
    return {"role": "user", "parts": [{"functionResponse": _result(item)} for item in message]}


def _result(item: Result) -> dict[str, Any]:
    out = {
        "name": item.call.name,
        "response": {"error" if item.failed else "result": item.text},
    }
    return {**out, "id": item.call.id} if item.call.id else out


def _problem(reply: httpx2.Response) -> Problem:
    status, error = reply.status_code, _json(reply).get("error", {})
    details = [item for item in error.get("details", []) if isinstance(item, dict)]
    reasons = {item.get("reason") for item in details}
    kind = f"{error.get('status')} {' '.join(sorted(filter(None, reasons)))}".strip()
    # A wrong key is a 400 here, not a 401.
    if status in (401, 402, 403) or "API_KEY_INVALID" in reasons:
        return KeyRefused(kind, status)
    if status == 429:
        broken = [each for item in details for each in item.get("violations", [])]
        if any("PerDay" in str(each.get("quotaId")) for each in broken):
            return UsedUp(kind, status)
        return Busy(kind, status, _seconds(details))
    if status == 504:
        return Slow(kind, status)
    return Busy(kind, status) if status >= 500 else NotAccepted(kind, status)


def _rest(problem: Problem) -> float:
    """For how long a model is left alone. 0 if another one would say the same."""
    if isinstance(problem, UsedUp):
        return HOUR
    if isinstance(problem, NotAccepted) and problem.status == 404:
        return HOUR  # it was shut down
    if isinstance(problem, Slow):
        return 15 * MINUTE  # somebody waits each time that it is tried
    return max(problem.after, MINUTE) if isinstance(problem, Busy) else 0


def _seconds(details: list[dict[str, Any]]) -> float:
    """How long to wait, as in "retryDelay": "37s"."""
    for item in details:
        try:
            return float(str(item["retryDelay"]).removesuffix("s"))
        except (KeyError, ValueError):
            continue
    return 0
