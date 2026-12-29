"""Run the Telegram bot locally (polling): python -m app.bot"""

import asyncio
import logging

from app.config import get_settings
from app.runtime import build_runtime


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = get_settings()
    if settings.telegram_bot_token is None:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (get it from @BotFather)")
    rt = await build_runtime(settings)
    assert rt.bot and rt.dispatcher
    try:
        await rt.bot.delete_webhook()  # polling and a webhook can't run at the same time
        me = await rt.bot.get_me()
        logging.info("bot @%s started; press Ctrl+C to stop", me.username)
        await rt.dispatcher.start_polling(rt.bot, handle_signals=True)
    finally:
        await rt.close()


if __name__ == "__main__":
    asyncio.run(main())
