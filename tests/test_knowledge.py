import pytest

from app.knowledge import KnowledgeError, build_chunks, format_price, load_knowledge
from tests.conftest import EXAMPLE


def test_example_file_loads():
    kb = load_knowledge(EXAMPLE)
    assert kb.business.name
    assert len(kb.items) >= 5
    assert len(kb.faq) >= 5


def test_chunks_cover_every_fact():
    kb = load_knowledge(EXAMPLE)
    chunks = build_chunks(kb)
    ids = [c.id for c in chunks]
    assert {"address", "hours", "contact", "about", "price_list"} <= set(ids)
    assert sum(i.startswith("item-") for i in ids) == len(kb.items)
    assert sum(i.startswith("faq-") for i in ids) == len(kb.faq)
    assert len(ids) == len(set(ids))


def test_price_lines():
    chunks = {c.id: c for c in build_chunks(load_knowledge(EXAMPLE))}
    haircut = chunks["item-1"].answer
    assert haircut.uz.startswith("Ayollar soch olish: 120 000 so'm dan")
    assert haircut.ru.startswith("Женская стрижка: от 120 000 сум")
    assert "60" in haircut.ru


def test_format_price():
    assert format_price(1250000, "so'm") == "1 250 000 so'm"


def test_missing_file(tmp_path):
    with pytest.raises(KnowledgeError, match="not found"):
        load_knowledge(tmp_path / "nope.yaml")


def test_mistakes_are_explained(tmp_path):
    bad = tmp_path / "k.yaml"
    bad.write_text(
        "business:\n  name: X\n  address: {uz: a}\n  hours: {uz: h, ru: h}\n"
        "items:\n  - name: {uz: a, ru: b}\n    price: -5\n",
        encoding="utf-8",
    )
    with pytest.raises(KnowledgeError) as err:
        load_knowledge(bad)
    msg = str(err.value)
    assert "business.address.ru" in msg
    assert "items.0.price" in msg


def test_yaml_syntax_error(tmp_path):
    bad = tmp_path / "k.yaml"
    bad.write_text("business: [unclosed", encoding="utf-8")
    with pytest.raises(KnowledgeError, match="YAML"):
        load_knowledge(bad)
