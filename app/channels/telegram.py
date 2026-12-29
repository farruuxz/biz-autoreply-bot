"""Telegram channel: customers write to the bot in private chats; the bot sends questions it
can't answer to the admin chat, and a staff reply to that message goes back to the customer.

Admin chat commands: /stats (last 7 days), /reload (read knowledge.yaml again).
"""

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from app.assistant import Assistant, Incoming
from app.knowledge import KnowledgeError
from app.store import Stats
from app.texts import tr
from app.textutil import detect_lang

logger = logging.getLogger(__name__)

CHANNEL = "telegram"

ADMIN_TEXTS = {
    "uz": {
        "new": "Yangi savol #{id} ({channel})\nMijoz: {customer}\n\n{text}\n\n"
        "Javob berish uchun shu xabarga reply qiling.",
        "sent": "Javob mijozga yuborildi (#{id}).",
        "unknown": "Bu xabar mijoz savoli emas. Savolga javob berish uchun bot yuborgan "
        "xabarga reply qiling.",
        "reloaded": "Ma'lumotlar yangilandi: {n} ta fakt.",
        "reload_error": "Faylda xato bor, eski ma'lumotlar qoldi:\n{error}",
        "stats": "Oxirgi 7 kun:\nJami savollar: {total}\nTayyor javob: {rule}\n"
        "AI javobi: {llm}\nAdministratorga: {handoff}\nJavobsiz qolganlar: {open}",
        "recent": "\n\nBot javob bera olmagan savollar (bularni knowledge.yaml ga qo'shing):",
    },
    "ru": {
        "new": "Новый вопрос #{id} ({channel})\nКлиент: {customer}\n\n{text}\n\n"
        "Чтобы ответить, ответьте (reply) на это сообщение.",
        "sent": "Ответ отправлен клиенту (#{id}).",
        "unknown": "Это сообщение не вопрос клиента. Чтобы ответить, используйте reply на "
        "сообщение бота с вопросом.",
        "reloaded": "Данные обновлены: {n} фактов.",
        "reload_error": "В файле ошибка, остались старые данные:\n{error}",
        "stats": "За 7 дней:\nВсего вопросов: {total}\nГотовый ответ: {rule}\n"
        "Ответ ИИ: {llm}\nАдминистратору: {handoff}\nБез ответа: {open}",
        "recent": "\n\nВопросы, на которые бот не ответил (добавьте их в knowledge.yaml):",
    },
}


def stats_text(stats: Stats, lang: str) -> str:
    t = ADMIN_TEXTS[lang]
    text = t["stats"].format(
        total=stats.total,
        rule=stats.by_rule,
        llm=stats.by_llm,
        handoff=stats.handed_over,
        open=stats.open_handoffs,
    )
    if stats.recent_unanswered:
        text += t["recent"] + "".join(f"\n• {q[:200]}" for q in stats.recent_unanswered)
    return text


def customer_label(message: Message) -> str:
    user = message.from_user
    if user is None:
        return str(message.chat.id)
    label = user.full_name
    if user.username:
        label += f" (@{user.username})"
    return label


class TelegramSender:
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    async def send(self, chat_id: str, text: str) -> None:
        await self.bot.send_message(int(chat_id), text)


class TelegramAdminNotifier:
    def __init__(self, bot: Bot, admin_chat_id: int, lang: str = "uz") -> None:
        self.bot = bot
        self.admin_chat_id = admin_chat_id
        self.lang = lang

    async def notify(self, handoff_id: int, channel: str, customer: str | None, text: str) -> int:
        body = ADMIN_TEXTS[self.lang]["new"].format(
            id=handoff_id, channel=channel, customer=customer or "-", text=text
        )
        sent = await self.bot.send_message(self.admin_chat_id, body)
        return sent.message_id


def build_router(assistant: Assistant, admin_chat_id: int | None, admin_lang: str = "uz") -> Router:
    router = Router()
    t = ADMIN_TEXTS[admin_lang]
    private = F.chat.type == ChatType.PRIVATE

    if admin_chat_id is not None:
        is_admin = F.chat.id == admin_chat_id

        @router.message(is_admin, Command("stats"))
        async def stats(message: Message) -> None:
            await message.answer(stats_text(await assistant.store.stats(), admin_lang))

        @router.message(is_admin, Command("reload"))
        async def reload(message: Message) -> None:
            try:
                n = assistant.reload()
            except KnowledgeError as exc:
                await message.answer(t["reload_error"].format(error=str(exc)[:3000]))
            else:
                await message.answer(t["reloaded"].format(n=n))

        @router.message(is_admin, F.reply_to_message, F.text)
        async def staff_reply(message: Message) -> None:
            handoff = await assistant.deliver_admin_reply(
                message.reply_to_message.message_id, message.text
            )
            if handoff is None:
                await message.reply(t["unknown"])
            else:
                await message.reply(t["sent"].format(id=handoff.id))

    @router.message(private, CommandStart())
    async def start(message: Message) -> None:
        lang = (
            "ru" if (message.from_user and message.from_user.language_code == "ru") else "uz_latn"
        )
        await message.answer(tr("greeting", lang, name=assistant.knowledge.business.name))

    @router.message(private, Command("operator"))
    async def operator(message: Message) -> None:
        await _answer(message, "operator")

    @router.message(private, F.text)
    async def question(message: Message) -> None:
        await _answer(message, message.text)

    @router.message(private)
    async def not_text(message: Message) -> None:
        await message.answer(tr("not_text", detect_lang(message.caption or "")))

    async def _answer(message: Message, text: str) -> None:
        reply = await assistant.handle(
            Incoming(CHANNEL, str(message.chat.id), text, customer_label(message))
        )
        await message.answer(reply.text)

    return router
