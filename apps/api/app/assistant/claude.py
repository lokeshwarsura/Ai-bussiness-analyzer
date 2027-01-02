"""Claude, by Anthropic."""

from collections.abc import Sequence
from typing import Any

import anthropic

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
)

LONGEST_REPLY = 16_000
"""In tokens, with what the model thinks before it answers."""
_STOPPED = {
    "tool_use": "calls",
    "end_turn": "text",
    "refusal": "declined",
    "max_tokens": "long",
    "model_context_window_exceeded": "long",
}


class Claude:
    def __init__(self, key: str, name: str, http_client: Any = None) -> None:
        self.name = name
        self.client = anthropic.Anthropic(api_key=key, max_retries=0, http_client=http_client)

    def send(
        self,
        system: str,
        tools: list[dict[str, Any]],
        messages: Sequence[Message],
        seconds: float,
    ) -> Said:
        try:
            reply = self.client.beta.messages.create(
                timeout=seconds,
                model=self.name,
                max_tokens=LONGEST_REPLY,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                tools=[
                    {
                        "name": tool["name"],
                        "description": tool["about"],
                        "input_schema": tool["asks"],
                    }
                    for tool in tools
                ],
                messages=[_message(message) for message in messages],
                cache_control={"type": "ephemeral"},
                output_config={"effort": "medium"},
                # If the model declines a harmless question, another one answers it.
                fallbacks="default",
                betas=["server-side-fallback-2026-07-01"],
            )
        except anthropic.APIError as problem:
            raise _problem(problem) from None
        stopped, usage = _STOPPED.get(reply.stop_reason or ""), reply.usage
        if stopped is None or (stopped == "text" and not reply.content):
            raise Unreadable(f"stopped with {reply.stop_reason}")
        return Said(
            stopped=stopped,
            raw=reply.content,
            text="".join(block.text for block in reply.content if block.type == "text"),
            calls=[
                Call(block.name, block.input, block.id)
                for block in reply.content
                if block.type == "tool_use"
            ],
            tokens_in=usage.input_tokens
            + (usage.cache_read_input_tokens or 0)
            + (usage.cache_creation_input_tokens or 0),
            tokens_out=usage.output_tokens,
        )


def _message(message: Message) -> dict[str, Any]:
    if isinstance(message, Said):
        return {"role": "assistant", "content": message.raw}
    if isinstance(message, str):
        return {"role": "user", "content": message}
    return {"role": "user", "content": [_result(item) for item in message]}


def _result(item: Result) -> dict[str, Any]:
    out = {"type": "tool_result", "tool_use_id": item.call.id, "content": item.text}
    return {**out, "is_error": True} if item.failed else out


def _problem(problem: anthropic.APIError) -> Problem:
    kind, status = type(problem).__name__, getattr(problem, "status_code", None)
    if isinstance(problem, anthropic.RateLimitError | anthropic.InternalServerError):
        return Busy(kind, status)
    if isinstance(problem, anthropic.APITimeoutError):
        return Slow(kind)
    if isinstance(problem, anthropic.APIConnectionError):
        return Away(kind)
    if isinstance(problem, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return KeyRefused(kind, status)
    return NotAccepted(kind, status)
