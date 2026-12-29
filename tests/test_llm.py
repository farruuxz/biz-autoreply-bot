"""Claude mode, with a fake client: no network, no key needed."""

import json

import anthropic
import httpx
import pytest

from app.assistant import Assistant
from app.llm import ClaudeAnswerer, invented_numbers
from tests.conftest import FakeAnthropic, llm_response, make_settings


def ok(answer: str, ids=("item-1",), can=True):
    return llm_response(json.dumps({"can_answer": can, "answer": answer, "fact_ids": list(ids)}))


def make(store, *responses):
    settings = make_settings(anthropic_api_key="test-key")
    fake = FakeAnthropic(*responses)
    llm = ClaudeAnswerer(settings, client=fake)
    return Assistant(settings, store, llm=llm), fake


async def test_answer_from_facts(store):
    a, fake = make(store, ok("Ayollar soch olish 120 000 so'm dan boshlanadi."))
    reply = await a.answer("soch olish qancha turadi")
    assert reply.answered_by == "llm"
    assert reply.text == "Ayollar soch olish 120 000 so'm dan boshlanadi."
    assert reply.fact_ids == ["item-1"]

    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-6"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["output_config"]["effort"] == "low"
    assert call["fallbacks"] == "default"
    user = call["messages"][0]["content"]
    assert "<customer_message>\nsoch olish qancha turadi\n</customer_message>" in user
    assert '<fact id="item-1">' in user  # search results are given to the model
    assert '<fact id="card">' in user
    assert "Uzbek, Latin script" in call["system"]


async def test_cyrillic_customer_gets_cyrillic(store):
    a, _ = make(store, ok("Manzilimiz: Toshkent, Namuna ko'chasi, 12-uy.", ids=("address",)))
    reply = await a.answer("Манзилингиз қаерда?")
    assert reply.text == "Манзилимиз: Тошкент, Намуна кўчаси, 12-уй."


async def test_model_says_it_cannot_answer(store):
    a, _ = make(store, ok("", ids=(), can=False))
    reply = await a.answer("Ertaga soat 15:00 ga yozib qo'ying")
    assert reply.handed_over


async def test_invented_price_is_not_sent(store):
    a, _ = make(store, ok("Massaj 90 000 so'm turadi."))
    reply = await a.answer("massaj qancha")
    assert reply.handed_over


async def test_unknown_fact_ids_are_dropped(store):
    a, _ = make(store, ok("Ha, kartadan to'lash mumkin.", ids=("faq-1", "made-up")))
    reply = await a.answer("kartadan to'lasa bo'ladimi")
    assert reply.fact_ids == ["faq-1"]


async def test_refusal_goes_to_a_person(store):
    a, _ = make(store, llm_response(stop="refusal"))
    reply = await a.answer("something odd")
    assert reply.handed_over


async def test_schema_failure_is_retried_once(store):
    a, fake = make(
        store,
        llm_response(stop="schema_enforcement_failed"),
        ok("Ha, salon oldida bepul to'xtash joyi bor.", ids=("faq-3",)),
    )
    reply = await a.answer("parkovka bormi")
    assert reply.answered_by == "llm"
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")),
        anthropic.APIStatusError(
            "overloaded",
            response=httpx.Response(529, request=httpx.Request("POST", "https://x")),
            body=None,
        ),
    ],
)
async def test_api_down_falls_back_to_ready_answers(store, error):
    a, _ = make(store, error)
    reply = await a.answer("Где вы находитесь?")
    assert reply.answered_by == "rule"
    assert reply.fact_ids == ["address"]


async def test_two_bad_outputs_fall_back_to_ready_answers(store):
    a, _ = make(store, llm_response("not json"), llm_response("still not json"))
    reply = await a.answer("Где вы находитесь?")
    assert reply.answered_by == "rule"


async def test_operator_words_skip_the_model(store):
    a, fake = make(store)
    reply = await a.answer("administrator bilan gaplashmoqchiman")
    assert reply.handed_over
    assert fake.calls == []


def test_invented_numbers():
    facts = "Ayollar soch olish: 120 000 so'm. Telefon: +998 00 000 00 00"
    assert invented_numbers("Narxi 120 000 so'm", facts) == set()
    assert invented_numbers("Narxi 120000 so'm", facts) == set()
    assert invented_numbers("Narxi 150 000 so'm", facts) == {"150000"}
    assert invented_numbers("Soat 9:00 da ochilamiz", facts) == set()
