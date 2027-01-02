"""Stands in for the model provider.

It answers over HTTP in the provider's own format, so the tests run the real
client. What the model says is written in each test, as a list of turns.
"""

import json
import re
from collections.abc import Callable
from itertools import takewhile
from typing import Any

import anthropic
import httpx2

from app.assistant import provider
from app.core.config import get_settings

THINKING = {"type": "thinking", "thinking": "", "signature": "signed-by-the-provider"}


def use(tool: str, **values: Any) -> dict:
    return {"type": "tool_use", "name": tool, "input": values}


def stop(reason: str, text: str = "") -> dict:
    return {"stop_reason": reason, "text": text}


class Results:
    """What the model has been given so far, read as the model would read it."""

    def __init__(self, text: str) -> None:
        self.text = text

    def figure(self, label: str) -> str:
        return re.search(rf"^- {re.escape(label)}: (\{{f\d+\}})", self.text, re.MULTILINE)[1]

    def change(self, label: str, than: str) -> str:
        line = re.search(rf"^- {re.escape(label)}: .*$", self.text, re.MULTILINE)[0]
        return re.search(rf"(\{{f\d+\}})=[^|]* than {than}", line)[1]

    def table(self, title: str) -> list[dict[str, str]]:
        """Its rows, each with the reference of every column."""
        part = self.text.split(f"\n## {title}\n", 1)[1].split("\n## ")[0]
        columns = re.search(r"^Columns: (.*)$", part, re.MULTILINE)[1].split(" | ")
        rows = takewhile(
            lambda line: line.startswith("- {"), part.split("Columns: ")[1].splitlines()[1:]
        )
        return [
            dict(zip(columns, (cell.split("=")[0] for cell in row[2:].split(" | ")), strict=True))
            for row in rows
        ]

    def note(self, words: str) -> str:
        return re.search(rf'(\{{f\d+\}})="[^"]*{re.escape(words)}', self.text)[1]


Turn = str | dict | list[dict] | Exception | httpx2.Response | Callable[[Results], Any]


class Provider:
    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.requests: list[dict] = []
        self.headers: list[httpx2.Headers] = []
        self.patience: list[float] = []
        """How many seconds the client would have waited for each reply."""
        self.before: Callable[[], None] = lambda: None

    def says(self, *turns: Turn) -> None:
        self.turns = list(turns)
        self.requests = []

    @property
    def sent(self) -> str:
        """Everything that left the server, as one text."""
        return json.dumps(self.requests, ensure_ascii=False)

    def given(self) -> Results:
        """The text of every message that is not the model's own."""
        texts = []
        for message in self.requests[-1]["messages"]:
            if message["role"] == "user":
                content = message["content"]
                blocks = [{"text": content}] if isinstance(content, str) else content
                texts += [str(block.get("text") or block.get("content")) for block in blocks]
        return Results("\n".join(texts))

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        self.headers.append(request.headers)
        self.patience.append(request.extensions["timeout"]["read"])
        self.before()
        turn = self.turns.pop(0)
        if callable(turn):
            turn = turn(self.given())
        if isinstance(turn, Exception):
            raise turn
        if isinstance(turn, httpx2.Response):
            return turn
        reason = "end_turn"
        if isinstance(turn, dict) and "stop_reason" in turn:
            reason, turn = turn["stop_reason"], turn["text"]
        if isinstance(turn, str):
            content = [{"type": "text", "text": turn}] if turn else []
        else:
            reason, uses = "tool_use", turn if isinstance(turn, list) else [turn]
            content = [
                THINKING,
                *({**item, "id": f"toolu_{len(self.requests)}_{n}"} for n, item in enumerate(uses)),
            ]
        return httpx2.Response(
            200,
            json={
                "id": f"msg_{len(self.requests)}",
                "type": "message",
                "role": "assistant",
                "model": "claude-opus-5-6",
                "content": content,
                "stop_reason": reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 100, "output_tokens": 20},
            },
        )


def error(status: int, kind: str) -> httpx2.Response:
    body = {"type": "error", "error": {"type": kind, "message": "The provider's own words."}}
    return httpx2.Response(status, json=body)


def connect(monkeypatch) -> Provider:
    """The server gets a key, and every request ends up here."""
    stand_in = Provider()
    client = anthropic.Anthropic(
        api_key="not-a-real-key",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(stand_in)),
    )
    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("not-a-real-key"))
    monkeypatch.setattr(provider, "client", lambda: client)
    monkeypatch.setattr("app.assistant.conversation.PAUSES", (0, 0))
    return stand_in


def answer_text(question: dict) -> str:
    """The answer as somebody reads it on the screen."""
    return "\n".join(
        "".join(part["text"] for part in paragraph["parts"])
        for paragraph in question["answer"]["paragraphs"]
    )
