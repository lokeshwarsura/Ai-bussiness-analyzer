"""Gemini, by Google, over its REST interface.

https://ai.google.dev/api/generate-content
"""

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

ADDRESS = "https://generativelanguage.googleapis.com/v1beta/models"
LONGEST_REPLY = 16_000
"""In tokens, with what the model thinks before it answers."""
_DECLINED = {"SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


class Gemini:
    def __init__(self, key: str, name: str, transport: Any = None) -> None:
        self.name = name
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
        address = f"{ADDRESS}/{self.name}:generateContent"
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


def _seconds(details: list[dict[str, Any]]) -> float:
    """How long to wait, as in "retryDelay": "37s"."""
    for item in details:
        try:
            return float(str(item["retryDelay"]).removesuffix("s"))
        except (KeyError, ValueError):
            continue
    return 0
