"""Web server: health check, a demo chat page, /api/ask and the Telegram webhook.

uvicorn app.main:app
"""

import hmac
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.client.session.base import BaseSession
from aiogram.types import Update
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.runtime import Runtime, build_runtime
from app.store import Store

logger = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class AskOut(BaseModel):
    answer: str
    lang: str
    answered_by: str
    handed_over: bool
    fact_ids: list[str]


class RateLimiter:
    """Simple per-IP limit, so a public demo can't run up the AI bill."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.calls: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.calls[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            return False
        q.append(now)
        return True


def create_app(
    settings: Settings | None = None,
    store: Store | None = None,
    bot_session: BaseSession | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO)
        rt = await build_runtime(settings, store, bot_session)
        app.state.rt = rt
        if settings.run_bot_in_web and rt.bot is not None:
            if not settings.site_url:
                logger.error("RUN_BOT_IN_WEB needs SITE_URL (the public https address)")
            else:
                url = settings.site_url.rstrip("/") + "/telegram/webhook"
                await rt.bot.set_webhook(url, secret_token=rt.webhook_secret)
                logger.info("Telegram webhook set to %s", url)
        try:
            yield
        finally:
            await rt.close()

    app = FastAPI(title="Business auto-reply bot", lifespan=lifespan)
    limiter = RateLimiter(settings.rate_limit_per_minute)

    def runtime(request: Request) -> Runtime:
        return request.app.state.rt

    @app.get("/health")
    async def health(rt: Runtime = Depends(runtime)) -> dict:
        return {
            "status": "ok",
            "business": rt.assistant.knowledge.business.name,
            "facts": len(rt.assistant.chunks),
            "llm": rt.assistant.llm is not None,
            "telegram": rt.bot is not None,
        }

    @app.get("/", response_class=HTMLResponse)
    async def demo(rt: Runtime = Depends(runtime)) -> HTMLResponse:
        if not settings.demo_page:
            raise HTTPException(404)
        html = (STATIC / "demo.html").read_text(encoding="utf-8")
        name = rt.assistant.knowledge.business.name
        safe = name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return HTMLResponse(html.replace("{{BUSINESS}}", safe))

    @app.post("/api/ask", response_model=AskOut)
    async def ask(
        body: AskIn,
        request: Request,
        rt: Runtime = Depends(runtime),
        authorization: str | None = Header(default=None),
    ) -> AskOut:
        if settings.api_token is not None:
            expected = f"Bearer {settings.api_token.get_secret_value()}"
            if not hmac.compare_digest(authorization or "", expected):
                raise HTTPException(401, "wrong or missing token")
        ip = request.client.host if request.client else "?"
        if not limiter.allow(ip):
            raise HTTPException(429, "too many questions, try again in a minute")
        reply = await rt.assistant.answer(body.question)
        await rt.store.log_message(
            "web", ip, body.question, reply.lang, reply.answered_by, reply.score
        )
        return AskOut(
            answer=reply.text,
            lang=reply.lang,
            answered_by=reply.answered_by,
            handed_over=reply.handed_over,
            fact_ids=reply.fact_ids,
        )

    @app.post("/telegram/webhook", include_in_schema=False)
    async def telegram_webhook(
        request: Request,
        rt: Runtime = Depends(runtime),
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
    ) -> dict:
        if rt.bot is None or rt.dispatcher is None or not settings.run_bot_in_web:
            raise HTTPException(404)
        if not hmac.compare_digest(x_telegram_bot_api_secret_token or "", rt.webhook_secret or ""):
            raise HTTPException(403)
        update = Update.model_validate(await request.json(), context={"bot": rt.bot})
        await rt.dispatcher.feed_update(rt.bot, update)
        return {"ok": True}

    return app


app = create_app()
