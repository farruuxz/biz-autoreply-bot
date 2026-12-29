"""Questions the bot can't answer go to a person, and the reply comes back."""

from app.assistant import Assistant, Incoming
from tests.conftest import ADMIN_CHAT, FakeNotifier, FakeSender, make_settings


def make(store, notifier=None):
    settings = make_settings(admin_chat_id=ADMIN_CHAT)
    a = Assistant(settings, store, notifier=notifier or FakeNotifier())
    sender = FakeSender()
    a.register_channel("telegram", sender)
    return a, sender


async def test_unknown_question_is_handed_over(store):
    a, _ = make(store)
    reply = await a.handle(Incoming("telegram", "42", "Массаж делаете?", "Dilnoza"))
    assert reply.handed_over
    assert reply.handoff_id is not None
    assert reply.text.startswith("На этот вопрос я не могу точно ответить, передал")
    assert a.notifier.calls == [(reply.handoff_id, "telegram", "Dilnoza", "Массаж делаете?")]


async def test_staff_reply_reaches_the_customer(store):
    a, sender = make(store)
    reply = await a.handle(Incoming("telegram", "42", "Massaj qilasizlarmi?", "Dilnoza"))
    handoff = await a.deliver_admin_reply(500, "Yo'q, massaj qilmaymiz.")
    assert handoff is not None and handoff.id == reply.handoff_id
    assert sender.sent == [("42", "Administrator javobi:\nYo'q, massaj qilmaymiz.")]
    stats = await store.stats()
    assert stats.open_handoffs == 0


async def test_staff_reply_prefix_follows_customer_script(store):
    a, sender = make(store)
    await a.handle(Incoming("telegram", "7", "Массаж қиласизларми?"))
    await a.deliver_admin_reply(500, "Йўқ.")
    assert sender.sent[0][1].startswith("Администратор жавоби:")


async def test_reply_to_an_unrelated_message(store):
    a, sender = make(store)
    assert await a.deliver_admin_reply(12345, "hi") is None
    assert sender.sent == []


async def test_another_channel_can_be_plugged_in(store):
    """An Instagram Direct channel only needs a sender; handoffs route back to it."""
    a, tg = make(store)
    insta = FakeSender()
    a.register_channel("instagram", insta)
    await a.handle(Incoming("instagram", "ig-user-9", "Do you sell gift cards?"))
    await a.deliver_admin_reply(500, "Yes, from 100 000 so'm.")
    assert insta.sent and not tg.sent
    assert a.notifier.calls[0][1] == "instagram"


async def test_admin_chat_down_gives_the_phone(store):
    a, _ = make(store, notifier=FakeNotifier(fail=True))
    reply = await a.handle(Incoming("telegram", "42", "Massaj bormi?"))
    assert "+998 00 000 00 00" in reply.text


async def test_answered_questions_create_no_handoff(store):
    a, _ = make(store)
    reply = await a.handle(Incoming("telegram", "42", "Где вы находитесь?"))
    assert reply.handoff_id is None
    assert a.notifier.calls == []


async def test_stats(store):
    a, _ = make(store)
    for q in ["Где вы находитесь?", "Narxlar", "Массаж делаете?", "Salom"]:
        await a.handle(Incoming("telegram", "1", q))
    s = await store.stats()
    assert (s.total, s.by_rule, s.handed_over, s.open_handoffs) == (4, 3, 1, 1)
    assert s.recent_unanswered == ["Массаж делаете?"]
