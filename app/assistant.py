"""The bot's core. It knows nothing about Telegram: a channel (Telegram today, Instagram
Direct later) turns its messages into `Incoming`, calls `handle`, and sends the reply.

Flow for one question:
1. Detect the language and script (Uzbek Latin / Uzbek Cyrillic / Russian).
2. Search the knowledge file for the closest facts.
3. Answer: Claude writes the reply from those facts if a key is set, otherwise the
   ready answer of the best fact is used.
4. If nothing fits well enough, the question goes to a person (the admin chat), and the
   person's reply is sent back to the customer through the same channel.
"""

import logging
from dataclasses import dataclass, field
from typing import Protocol

from app.config import Settings
from app.knowledge import Chunk, Knowledge, build_chunks, load_knowledge
from app.llm import ClaudeAnswerer, LLMUnavailableError
from app.retriever import Hit, Retriever, detect_intents
from app.store import Handoff, Store
from app.texts import GREETING_WORDS, OPERATOR_WORDS, THANKS_WORDS, tr
from app.textutil import Lang, detect_lang, normalize, to_script

logger = logging.getLogger(__name__)


@dataclass
class Incoming:
    channel: str  # "telegram", "instagram", "web"...
    chat_id: str
    text: str
    customer_name: str | None = None


@dataclass
class Reply:
    text: str
    lang: Lang
    answered_by: str  # rule | llm | greeting | handoff
    score: float | None = None
    fact_ids: list[str] = field(default_factory=list)
    handoff_id: int | None = None

    @property
    def handed_over(self) -> bool:
        return self.answered_by == "handoff"


class Sender(Protocol):
    """Sends a message to a customer in one channel."""

    async def send(self, chat_id: str, text: str) -> None: ...


class AdminNotifier(Protocol):
    """Tells staff about a question the bot couldn't answer; returns the staff message id."""

    async def notify(
        self, handoff_id: int, channel: str, customer: str | None, text: str
    ) -> int: ...


def _has_word(text: str, vocab: tuple[str, ...]) -> bool:
    """True if the text has one of the words; words of 4+ letters also match as a stem."""
    words = normalize(text).split()
    joined = " " + " ".join(words) + " "
    for stem in (normalize(v) for v in vocab):
        if " " in stem:
            if f" {stem} " in joined:
                return True
        elif any(w == stem or (len(stem) >= 4 and w.startswith(stem)) for w in words):
            return True
    return False


class Assistant:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        *,
        knowledge: Knowledge | None = None,
        llm: ClaudeAnswerer | None = None,
        notifier: AdminNotifier | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.llm = llm
        self.notifier = notifier
        self.senders: dict[str, Sender] = {}
        self._set_knowledge(knowledge or load_knowledge(settings.knowledge_file))

    def _set_knowledge(self, kb: Knowledge) -> None:
        self.knowledge = kb
        self.chunks: list[Chunk] = build_chunks(kb)
        self.retriever = Retriever(self.chunks)

    def reload(self) -> int:
        """Read the knowledge file again (after the owner edited it). Returns the fact count."""
        self._set_knowledge(load_knowledge(self.settings.knowledge_file))
        return len(self.chunks)

    def register_channel(self, name: str, sender: Sender) -> None:
        self.senders[name] = sender

    @property
    def staff_available(self) -> bool:
        return self.notifier is not None and self.settings.admin_chat_id is not None

    async def answer(self, question: str, *, staff_available: bool = False) -> Reply:
        """Find a reply without side effects (no handoff is created, nothing is logged).

        `staff_available` says whether the caller will pass a handoff to a person; if not,
        the customer is given the phone number instead of "a person will reply here".
        """
        lang = detect_lang(question)
        name = self.knowledge.business.name
        if _has_word(question, OPERATOR_WORDS):
            return Reply(
                tr("operator", lang)
                if staff_available
                else self._no_staff(lang, "operator_no_admin"),
                lang,
                "handoff",
            )

        hits = self.retriever.search(question, k=self.settings.top_k)
        top = hits[0].score if hits else 0.0
        small_talk = not detect_intents(question) and top < self.settings.min_score
        if small_talk and _has_word(question, THANKS_WORDS):
            return Reply(tr("thanks", lang), lang, "greeting", top)
        if small_talk and _has_word(question, GREETING_WORDS):
            return Reply(tr("greeting", lang, name=name), lang, "greeting", top)

        if self.llm is not None:
            try:
                ans = await self.llm.answer(self.knowledge, question, lang, hits)
            except LLMUnavailableError as exc:
                logger.warning("LLM unavailable (%s); using ready answers", exc)
            else:
                if ans.can_answer:
                    text = to_script(ans.answer, lang) if lang == "uz_cyrl" else ans.answer
                    return Reply(text, lang, "llm", top, ans.fact_ids)
                return Reply(self._handoff_text(lang, staff_available), lang, "handoff", top)

        return self._rule_answer(hits, lang, staff_available)

    def _rule_answer(self, hits: list[Hit], lang: Lang, staff_available: bool) -> Reply:
        min_score = self.settings.min_score
        if not hits or hits[0].score < min_score:
            top = hits[0].score if hits else None
            return Reply(self._handoff_text(lang, staff_available), lang, "handoff", top)
        best = hits[0]
        chosen = [best]
        if best.chunk.kind == "item":
            # "Soch turmagi narxi?" can match several services; show the close ones.
            chosen += [
                h
                for h in hits[1:3]
                if h.chunk.kind == "item" and h.score >= max(min_score, best.score * 0.85)
            ]
        text = "\n".join(h.chunk.answer.for_lang(lang) for h in chosen)
        return Reply(text, lang, "rule", best.score, [h.chunk.id for h in chosen])

    def _handoff_text(self, lang: Lang, staff_available: bool) -> str:
        return tr("handoff", lang) if staff_available else self._no_staff(lang)

    def _no_staff(self, lang: Lang, key: str = "handoff_no_admin") -> str:
        b = self.knowledge.business
        return tr(key, lang, phone=b.phone or b.instagram or b.telegram or "")

    async def handle(self, msg: Incoming) -> Reply:
        """Answer a customer message, hand it to a person if needed, and log it."""
        reply = await self.answer(msg.text, staff_available=self.staff_available)
        if reply.handed_over and self.staff_available:
            assert self.notifier is not None
            reply.handoff_id = await self.store.create_handoff(
                msg.channel, msg.chat_id, msg.customer_name, reply.lang, msg.text
            )
            try:
                admin_msg = await self.notifier.notify(
                    reply.handoff_id, msg.channel, msg.customer_name, msg.text
                )
            except Exception:
                logger.exception("could not notify the admin chat")
                reply.text = self._no_staff(reply.lang)
            else:
                await self.store.set_admin_message(reply.handoff_id, admin_msg)
        await self.store.log_message(
            msg.channel, msg.chat_id, msg.text, reply.lang, reply.answered_by, reply.score
        )
        return reply

    async def deliver_admin_reply(self, admin_message_id: int, text: str) -> Handoff | None:
        """Staff replied to a handoff message: send that reply to the customer."""
        handoff = await self.store.handoff_by_admin_message(admin_message_id)
        if handoff is None:
            return None
        sender = self.senders.get(handoff.channel)
        if sender is None:
            raise LookupError(f"no sender for channel {handoff.channel!r}")
        lang: Lang = handoff.lang  # type: ignore[assignment]
        await sender.send(handoff.chat_id, f"{tr('admin_reply_prefix', lang)}\n{text}")
        await self.store.mark_answered(handoff.id, text)
        return handoff
