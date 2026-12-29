"""Find the id of the admin chat: python -m app.admin_id

Write any message to the bot (or add the bot to a staff group and write there),
then run this. It prints the chats the bot has seen recently.
"""

import asyncio

from aiogram import Bot

from app.config import get_settings


async def main() -> None:
    settings = get_settings()
    if settings.telegram_bot_token is None:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env first")
    bot = Bot(settings.telegram_bot_token.get_secret_value())
    try:
        await bot.delete_webhook()
        updates = await bot.get_updates(limit=50, timeout=5)
        seen = {}
        for u in updates:
            msg = u.message or u.edited_message
            if msg:
                seen[msg.chat.id] = msg.chat.title or msg.chat.full_name or msg.chat.type
        if not seen:
            print(
                "No messages yet. Send /stats in the group (or any text in a private chat),"
                " then run this again."
            )
        for chat_id, name in seen.items():
            print(f"ADMIN_CHAT_ID={chat_id}    # {name}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
