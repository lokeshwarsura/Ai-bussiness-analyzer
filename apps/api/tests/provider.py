"""Stands in for the model provider.

It answers over HTTP in the format of Google or of Anthropic, so the tests run
the real clients. What the model says is written in each test, as a list of turns.
"""

import json
import re
from collections.abc import Callable, Sequence
from itertools import takewhile
from typing import Any

import anthropic
import httpx2
from pydantic import SecretStr

from app.assistant import provider
from app.assistant.claude import Claude
from app.assistant.gemini import Gemini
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
    """What all stand-ins share. Each speaks the format of one company."""

    requests: list[dict]

    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.requests = []
        self.headers: list[httpx2.Headers] = []
        self.addresses: list[str] = []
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
        return Results("\n".join(self.texts(self.requests[-1])))

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        self.headers.append(request.headers)
        self.addresses.append(str(request.url))
        self.patience.append(request.extensions["timeout"]["read"])
        self.before()
        turn = self.turns.pop(0)
        if callable(turn):
            turn = turn(self.given())
        if isinstance(turn, Exception):
            raise turn
        if isinstance(turn, httpx2.Response):
            return turn
        if isinstance(turn, dict) and "stop_reason" in turn:
            return self.reply(turn["text"], [], turn["stop_reason"])
        if isinstance(turn, str):
            return self.reply(turn, [], None)
        return self.reply("", turn if isinstance(turn, list) else [turn], None)

    def reply(self, text: str, uses: list[dict], stopped: str | None) -> httpx2.Response:
        raise NotImplementedError

    def texts(self, request: dict) -> list[str]:
        raise NotImplementedError

    def results(self, request: dict) -> list[tuple[str, bool]]:
        """What went back for the last look-ups, and whether it was an error."""
        raise NotImplementedError

    def system(self, request: dict) -> str:
        raise NotImplementedError


class ClaudeStandIn(Provider):
    def reply(self, text, uses, stopped):
        content = [{"type": "text", "text": text}] if text else []
        if uses:
            number = len(self.requests)
            ids = (f"toolu_{number}_{n}" for n in range(len(uses)))
            content = [
                THINKING,
                *({**item, "id": key} for item, key in zip(uses, ids, strict=True)),
            ]
        return httpx2.Response(
            200,
            json={
                "id": f"msg_{len(self.requests)}",
                "type": "message",
                "role": "assistant",
                "model": "claude-opus-5-6",
                "content": content,
                "stop_reason": stopped or ("tool_use" if uses else "end_turn"),
                "stop_sequence": None,
                "usage": {"input_tokens": 100, "output_tokens": 20},
            },
        )

    def texts(self, request):
        out = []
        for message in request["messages"]:
            if message["role"] == "user":
                content = message["content"]
                blocks = [{"text": content}] if isinstance(content, str) else content
                out += [str(block.get("text") or block.get("content")) for block in blocks]
        return out

    def results(self, request):
        return [
            (item["content"], item.get("is_error", False))
            for item in request["messages"][-1]["content"]
        ]

    def system(self, request):
        return request["system"][0]["text"]


SIGNATURE = "signed-by-google"


class GeminiStandIn(Provider):
    def reply(self, text, uses, stopped):
        parts: list[dict] = [{"text": text}] if text else []
        for n, item in enumerate(uses):
            call = {"name": item["name"], "args": item["input"], "id": f"{len(self.requests)}-{n}"}
            # Only the first of several has a signature.
            parts.append({"functionCall": call} | ({} if n else {"thoughtSignature": SIGNATURE}))
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": parts},
                        "finishReason": stopped or "STOP",
                        "index": 0,
                    }
                ],
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
                "modelVersion": "gemini-3.8-flash",
            },
        )

    def texts(self, request):
        out = []
        for content in request["contents"]:
            if content["role"] == "user":
                for part in content["parts"]:
                    answer = part.get("functionResponse", {}).get("response", {})
                    out.append(part.get("text") or answer.get("result") or answer["error"])
        return out

    def results(self, request):
        answers = [
            part["functionResponse"]["response"] for part in request["contents"][-1]["parts"]
        ]
        return [(item.get("result") or item["error"], "error" in item) for item in answers]

    def system(self, request):
        return request["systemInstruction"]["parts"][0]["text"]


def error(status: int, kind: str) -> httpx2.Response:
    """As Anthropic sends it."""
    body = {"type": "error", "error": {"type": kind, "message": "The provider's own words."}}
    return httpx2.Response(status, json=body)


def refused(status: int, kind: str, *details: dict) -> httpx2.Response:
    """As Google sends it."""
    message = "The provider's own words."
    body = {"code": status, "message": message, "status": kind, "details": list(details)}
    return httpx2.Response(status, json={"error": body})


def connect(monkeypatch, company: str = "google", backups: Sequence[str] = ()) -> Provider:
    """The server gets a key, and every request ends up here."""
    settings = get_settings()
    key = SecretStr("not-a-real-key")
    if company == "google":
        stand_in = GeminiStandIn()
        names = [settings.gemini_model, *backups]
        model = Gemini("not-a-real-key", names, httpx2.MockTransport(stand_in))
        monkeypatch.setattr(settings, "gemini_api_key", key)
    else:
        stand_in = ClaudeStandIn()
        client = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(stand_in))
        model = Claude("not-a-real-key", settings.assistant_model, client)
        monkeypatch.setattr(settings, "anthropic_api_key", key)
    monkeypatch.setattr(provider, "connection", lambda: model)
    monkeypatch.setattr("app.assistant.conversation.PAUSES", (0, 0))
    return stand_in


def answer_text(question: dict) -> str:
    """The answer as somebody reads it on the screen."""
    return "\n".join(
        "".join(part["text"] for part in paragraph["parts"])
        for paragraph in question["answer"]["paragraphs"]
    )
