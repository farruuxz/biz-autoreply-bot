import itertools
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from aiogram.client.session.base import BaseSession
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message

from app.assistant import Assistant
from app.config import Settings
from app.store import Store

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "knowledge.example.yaml"
ADMIN_CHAT = -1001


def make_settings(**kw) -> Settings:
    base = {"knowledge_file": EXAMPLE, "database_path": ":memory:"}
    base.update(kw)
    return Settings(_env_file=None, **base)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def store():
    s = Store(":memory:")
    await s.open()
    yield s
    await s.close()


@pytest.fixture
def assistant(settings, store) -> Assistant:
    return Assistant(settings, store)


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))


class FakeNotifier:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[int, str, str | None, str]] = []
        self.fail = fail
        self._ids = itertools.count(500)

    async def notify(self, handoff_id, channel, customer, text) -> int:
        if self.fail:
            raise RuntimeError("telegram is down")
        self.calls.append((handoff_id, channel, customer, text))
        return next(self._ids)


class FakeTelegramSession(BaseSession):
    """Answers Bot API calls locally and records them, so no request leaves the machine."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list = []
        self._ids = itertools.count(1000)

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 (aiogram API)
        self.requests.append(method)
        if isinstance(method, SendMessage):
            return Message(
                message_id=next(self._ids),
                date=datetime.now(UTC),
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        return True

    async def stream_content(self, *args, **kwargs):  # pragma: no cover - not used
        yield b""

    async def close(self) -> None:
        pass

    def sent_messages(self) -> list[SendMessage]:
        return [r for r in self.requests if isinstance(r, SendMessage)]


# --- fake Anthropic client ---------------------------------------------------------------


def llm_response(text: str = "", stop: str = "end_turn"):
    return SimpleNamespace(
        stop_reason=stop,
        model="claude-test",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        content=[SimpleNamespace(type="text", text=text)] if text else [],
    )


class FakeAnthropic:
    def __init__(self, *responses) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
