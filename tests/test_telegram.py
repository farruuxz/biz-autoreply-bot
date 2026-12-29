"""The real aiogram handlers, with a fake Telegram connection (nothing leaves the machine)."""

from datetime import UTC, datetime

import pytest
from aiogram.types import Update
from fastapi.testclient import TestClient

from app.main import create_app
from app.runtime import build_runtime
from app.store import Store
from tests.conftest import ADMIN_CHAT, FakeTelegramSession, make_settings

CUSTOMER = 777

_update_ids = iter(range(1, 10_000))


def update(chat_id: int, text: str, *, reply_to: int | None = None, chat_type="private") -> dict:
    msg = {
        "message_id": next(_update_ids),
        "date": int(datetime.now(UTC).timestamp()),
        "chat": {"id": chat_id, "type": chat_type, "first_name": "Dilnoza"},
        "from": {
            "id": chat_id if chat_id > 0 else 1,
            "is_bot": False,
            "first_name": "Dilnoza",
            "username": "dilnoza_t",
        },
        "text": text,
    }
    if text.startswith("/"):
        msg["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    if reply_to is not None:
        msg["reply_to_message"] = {
            "message_id": reply_to,
            "date": msg["date"],
            "chat": msg["chat"],
            "text": "question",
        }
    return {"update_id": next(_update_ids), "message": msg}


@pytest.fixture
async def rt():
    session = FakeTelegramSession()
    settings = make_settings(telegram_bot_token="123456:TEST", admin_chat_id=ADMIN_CHAT)
    store = Store(":memory:")
    runtime = await build_runtime(settings, store, bot_session=session)
    runtime.session = session
    yield runtime
    await runtime.close()


async def feed(rt, data: dict) -> None:
    await rt.dispatcher.feed_update(rt.bot, Update.model_validate(data, context={"bot": rt.bot}))


async def test_customer_question_is_answered(rt):
    await feed(rt, update(CUSTOMER, "Сколько стоит стрижка?"))
    sent = rt.session.sent_messages()
    assert len(sent) == 1
    assert sent[0].chat_id == CUSTOMER
    assert sent[0].text.startswith("Женская стрижка")


async def test_start(rt):
    await feed(rt, update(CUSTOMER, "/start"))
    assert rt.session.sent_messages()[0].text.startswith("Assalomu alaykum!")


async def test_full_handoff_round_trip(rt):
    await feed(rt, update(CUSTOMER, "Massaj bormi?"))
    to_admin, to_customer = rt.session.sent_messages()
    assert to_admin.chat_id == ADMIN_CHAT
    assert "Massaj bormi?" in to_admin.text
    assert "Dilnoza (@dilnoza_t)" in to_admin.text
    assert to_customer.chat_id == CUSTOMER
    assert "administratorga yubordim" in to_customer.text

    admin_msg_id = 1000  # the fake connection numbers sent messages from 1000
    await feed(
        rt,
        update(
            ADMIN_CHAT, "Yo'q, massaj qilmaymiz.", reply_to=admin_msg_id, chat_type="supergroup"
        ),
    )
    to_customer2, confirm = rt.session.sent_messages()[2:]
    assert to_customer2.chat_id == CUSTOMER
    assert to_customer2.text == "Administrator javobi:\nYo'q, massaj qilmaymiz."
    assert confirm.chat_id == ADMIN_CHAT
    assert confirm.text.startswith("Javob mijozga yuborildi")


async def test_operator_command(rt):
    await feed(rt, update(CUSTOMER, "/operator"))
    to_admin, to_customer = rt.session.sent_messages()
    assert to_admin.chat_id == ADMIN_CHAT
    assert to_customer.text.startswith("Yaxshi, administratorni chaqirdim")


async def test_admin_stats_and_reload(rt):
    await feed(rt, update(CUSTOMER, "Massaj bormi?"))
    await feed(rt, update(ADMIN_CHAT, "/stats", chat_type="supergroup"))
    stats = rt.session.sent_messages()[-1]
    assert "Jami savollar: 1" in stats.text
    assert "Massaj bormi?" in stats.text
    await feed(rt, update(ADMIN_CHAT, "/reload", chat_type="supergroup"))
    assert rt.session.sent_messages()[-1].text.startswith("Ma'lumotlar yangilandi")


async def test_group_chats_are_ignored(rt):
    await feed(rt, update(-5, "Narxlar", chat_type="group"))
    assert rt.session.sent_messages() == []


def test_webhook_checks_the_secret():
    session = FakeTelegramSession()
    settings = make_settings(telegram_bot_token="123456:TEST", run_bot_in_web=True)
    app = create_app(settings, bot_session=session)
    with TestClient(app) as c:
        secret = app.state.rt.webhook_secret
        body = update(CUSTOMER, "Где вы находитесь?")
        assert c.post("/telegram/webhook", json=body).status_code == 403
        r = c.post(
            "/telegram/webhook", json=body, headers={"X-Telegram-Bot-Api-Secret-Token": secret}
        )
        assert r.status_code == 200
    assert session.sent_messages()[0].text.startswith("Наш адрес")
