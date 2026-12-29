"""Ready answers (no AI key): questions in all three scripts find the right fact."""

import pytest

from app.retriever import detect_intents


@pytest.mark.parametrize(
    ("question", "fact"),
    [
        ("Soch olish narxi qancha?", "item-1"),
        ("Сколько стоит стрижка?", "item-1"),
        ("Соч олиш неча пул?", "item-1"),
        ("Сколько стоит покраска?", "item-2"),
        ("manikyur necha pul", "item-3"),
        ("Qosh qancha turadi", "item-5"),
        ("Ресницы цена", "item-6"),
        ("Narxlar", "price_list"),
        ("Цены", "price_list"),
        ("Qanday xizmatlar bor?", "price_list"),
        ("Манзилингиз қаерда?", "address"),
        ("Где вы находитесь?", "address"),
        ("Salom, manzil qayerda?", "address"),
        ("До скольки вы работаете?", "hours"),
        ("bugun ochiqmisizlar", "hours"),
        ("Telefon raqamingiz", "contact"),
        ("Kartadan to'lasa bo'ladimi?", "faq-1"),
        ("Можно оплатить через Click?", "faq-1"),
        ("Как записаться?", "faq-2"),
        ("Есть парковка?", "faq-3"),
        ("Mashinaga joy bormi", "faq-3"),
        ("Мужчин обслуживаете?", "faq-4"),
        ("Скидки есть?", "faq-5"),
        ("Uyga kelasizlarmi", "faq-6"),
    ],
)
async def test_finds_the_right_fact(assistant, question, fact):
    reply = await assistant.answer(question)
    assert reply.answered_by == "rule", reply
    assert reply.fact_ids[0] == fact


@pytest.mark.parametrize(
    "question",
    [
        "Есть ли у вас массаж?",
        "sizlarda massaj bormi",
        "Доставка есть?",
        "Qachon yangi filial ochasiz?",
    ],
)
async def test_unknown_questions_go_to_a_person(assistant, question):
    reply = await assistant.answer(question)
    assert reply.handed_over
    assert "+998 00 000 00 00" in reply.text  # no admin chat: the phone is given


async def test_reply_is_in_the_customers_script(assistant):
    cyr = await assistant.answer("Манзилингиз қаерда?")
    assert cyr.lang == "uz_cyrl"
    assert cyr.text.startswith("Манзилимиз: Тошкент, Намуна кўчаси")
    ru = await assistant.answer("Где вы находитесь?")
    assert ru.text.startswith("Наш адрес: Ташкент")
    lat = await assistant.answer("manzil qayerda")
    assert lat.text.startswith("Manzilimiz: Toshkent")


async def test_close_services_are_shown_together(assistant):
    reply = await assistant.answer("manikyur necha pul")
    assert "Manikyur" in reply.text


async def test_greeting_and_thanks(assistant):
    hello = await assistant.answer("Assalomu alaykum")
    assert hello.answered_by == "greeting"
    assert "Nafis go'zallik saloni" in hello.text
    hello_ru = await assistant.answer("Здравствуйте")
    assert hello_ru.text.startswith("Здравствуйте!")
    thanks = await assistant.answer("Rahmat!")
    assert thanks.text.startswith("Arzimaydi")


async def test_greeting_with_a_question_answers_the_question(assistant):
    reply = await assistant.answer("Ассалому алайкум, нархлар қанча?")
    assert reply.answered_by == "rule"
    assert reply.text.startswith("Нархларимиз:")


async def test_greeting_keeps_the_business_name_in_cyrillic_reply(assistant):
    reply = await assistant.answer("Салом")
    assert reply.lang == "uz_cyrl"
    assert "Nafis go'zallik saloni" in reply.text
    assert reply.text.startswith("Ассалому алайкум!")


async def test_operator_request(assistant):
    reply = await assistant.answer("operator kerak")
    assert reply.handed_over
    reply = await assistant.answer("Позовите администратора", staff_available=True)
    assert reply.handed_over
    assert reply.text.startswith("Хорошо, я позвал администратора")


def test_intents():
    assert detect_intents("Сколько стоит?") == {"price"}
    assert "hours" in detect_intents("до скольки работаете")
    assert detect_intents("Kartadan to'lasa bo'ladimi?") == set()
