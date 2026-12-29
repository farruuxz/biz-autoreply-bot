"""SQLite log of questions and of questions handed to a person.

The log lets the owner see what customers ask and what the bot couldn't answer, so the
knowledge file can be improved (/stats in the admin chat).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    text TEXT NOT NULL,
    lang TEXT NOT NULL,
    answered_by TEXT NOT NULL,  -- rule | llm | greeting | handoff
    score REAL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    customer_name TEXT,
    lang TEXT NOT NULL,
    question TEXT NOT NULL,
    admin_message_id INTEGER,
    status TEXT NOT NULL DEFAULT 'open',  -- open | answered
    answer TEXT,
    created_at TEXT NOT NULL,
    answered_at TEXT
);
CREATE INDEX IF NOT EXISTS handoffs_admin_msg ON handoffs (admin_message_id);
CREATE INDEX IF NOT EXISTS messages_created ON messages (created_at);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Handoff:
    id: int
    channel: str
    chat_id: str
    customer_name: str | None
    lang: str
    question: str
    status: str


@dataclass
class Stats:
    total: int
    by_rule: int
    by_llm: int
    handed_over: int
    open_handoffs: int
    recent_unanswered: list[str]


class Store:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        self._db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Store.open() was not called")
        return self._db

    async def log_message(
        self,
        channel: str,
        chat_id: str,
        text: str,
        lang: str,
        answered_by: str,
        score: float | None,
    ) -> None:
        await self.db.execute(
            "INSERT INTO messages (channel, chat_id, text, lang, answered_by, score, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (channel, chat_id, text, lang, answered_by, score, _now()),
        )
        await self.db.commit()

    async def create_handoff(
        self, channel: str, chat_id: str, customer_name: str | None, lang: str, question: str
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO handoffs (channel, chat_id, customer_name, lang, question, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (channel, chat_id, customer_name, lang, question, _now()),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def set_admin_message(self, handoff_id: int, admin_message_id: int) -> None:
        await self.db.execute(
            "UPDATE handoffs SET admin_message_id = ? WHERE id = ?", (admin_message_id, handoff_id)
        )
        await self.db.commit()

    async def handoff_by_admin_message(self, admin_message_id: int) -> Handoff | None:
        cur = await self.db.execute(
            "SELECT id, channel, chat_id, customer_name, lang, question, status"
            " FROM handoffs WHERE admin_message_id = ?",
            (admin_message_id,),
        )
        row = await cur.fetchone()
        return Handoff(**dict(row)) if row else None

    async def mark_answered(self, handoff_id: int, answer: str) -> None:
        await self.db.execute(
            "UPDATE handoffs SET status = 'answered', answer = ?, answered_at = ? WHERE id = ?",
            (answer, _now(), handoff_id),
        )
        await self.db.commit()

    async def stats(self, days: int = 7) -> Stats:
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        cur = await self.db.execute(
            "SELECT answered_by, COUNT(*) AS n FROM messages WHERE created_at >= ?"
            " GROUP BY answered_by",
            (since,),
        )
        counts = {r["answered_by"]: r["n"] for r in await cur.fetchall()}
        cur = await self.db.execute("SELECT COUNT(*) AS n FROM handoffs WHERE status = 'open'")
        open_n = (await cur.fetchone())["n"]
        cur = await self.db.execute(
            "SELECT question FROM handoffs WHERE created_at >= ? ORDER BY id DESC LIMIT 10",
            (since,),
        )
        recent = [r["question"] for r in await cur.fetchall()]
        return Stats(
            total=sum(counts.values()),
            by_rule=counts.get("rule", 0) + counts.get("greeting", 0),
            by_llm=counts.get("llm", 0),
            handed_over=counts.get("handoff", 0),
            open_handoffs=open_n,
            recent_unanswered=recent,
        )
