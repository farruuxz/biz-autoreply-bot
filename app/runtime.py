"""Builds the assistant and, if a token is set, the Telegram bot around it.

The same pieces run in two ways:
- `python -m app.bot`: the bot asks Telegram for new messages (polling); easiest locally.
- the web server with RUN_BOT_IN_WEB=true: Telegram sends messages to a webhook;
  this fits free hosting, where only one web process is allowed.
"""

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession

from app.assistant import Assistant
from app.channels.telegram import CHANNEL, TelegramAdminNotifier, TelegramSender, build_router
from app.config import Settings
from app.llm import ClaudeAnswerer
from app.store import Store

logger = logging.getLogger(__name__)


@dataclass
class Runtime:
    settings: Settings
    store: Store
    assistant: Assistant
    bot: Bot | None = None
    dispatcher: Dispatcher | None = None

    @property
    def webhook_secret(self) -> str | None:
        if self.settings.telegram_bot_token is None:
            return None
        token = self.settings.telegram_bot_token.get_secret_value()
        return hashlib.sha256(token.encode()).hexdigest()[:48]

    async def close(self) -> None:
        if self.bot is not None:
            await self.bot.session.close()
        await self.store.close()


EXAMPLE_KNOWLEDGE = Path("knowledge.example.yaml")


def _with_knowledge_file(settings: Settings) -> Settings:
    if not settings.knowledge_file.exists() and EXAMPLE_KNOWLEDGE.exists():
        logger.warning(
            "%s not found: using the demo salon from %s. Copy it and write your own data.",
            settings.knowledge_file,
            EXAMPLE_KNOWLEDGE,
        )
        return settings.model_copy(update={"knowledge_file": EXAMPLE_KNOWLEDGE})
    return settings


async def build_runtime(
    settings: Settings, store: Store | None = None, bot_session: BaseSession | None = None
) -> Runtime:
    settings = _with_knowledge_file(settings)
    store = store or Store(settings.database_path)
    await store.open()
    llm = ClaudeAnswerer(settings) if settings.llm_enabled else None
    assistant = Assistant(settings, store, llm=llm)
    rt = Runtime(settings, store, assistant)
    logger.info(
        "knowledge: %s facts from %s; answers: %s",
        len(assistant.chunks),
        settings.knowledge_file,
        "Claude" if llm else "ready answers",
    )
    if settings.telegram_bot_token is not None:
        bot = Bot(settings.telegram_bot_token.get_secret_value(), session=bot_session)
        assistant.register_channel(CHANNEL, TelegramSender(bot))
        if settings.admin_chat_id is not None:
            assistant.notifier = TelegramAdminNotifier(
                bot, settings.admin_chat_id, settings.admin_lang
            )
        else:
            logger.warning("ADMIN_CHAT_ID is not set: unanswered questions get the phone number")
        dp = Dispatcher()
        dp.include_router(build_router(assistant, settings.admin_chat_id, settings.admin_lang))
        rt.bot, rt.dispatcher = bot, dp
    return rt
