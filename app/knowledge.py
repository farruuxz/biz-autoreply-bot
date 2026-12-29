"""The owner's knowledge file (knowledge.yaml) and the pieces the bot searches in.

The owner writes everything in two languages: Uzbek (Latin) and Russian. Uzbek Cyrillic
answers are made from the Latin text automatically.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.textutil import Lang, base_lang, to_script


class Text(BaseModel):
    uz: str
    ru: str

    def for_lang(self, lang: Lang) -> str:
        return to_script(self.uz, lang) if base_lang(lang) == "uz" else self.ru


class Phrases(BaseModel):
    """Different ways customers ask the same thing."""

    uz: list[str] = Field(default_factory=list)
    ru: list[str] = Field(default_factory=list)


class Business(BaseModel):
    name: str
    about: Text | None = None
    address: Text
    landmark: Text | None = None
    map_url: str | None = None
    hours: Text
    phone: str | None = None
    instagram: str | None = None
    telegram: str | None = None
    currency: Text = Text(uz="so'm", ru="сум")


class Item(BaseModel):
    """A product or service with its price."""

    name: Text
    price: int | None = Field(default=None, ge=0)
    price_from: bool = False
    note: Text | None = None
    duration_min: int | None = Field(default=None, gt=0)
    keywords: list[str] = Field(default_factory=list)


class Faq(BaseModel):
    questions: Phrases
    answer: Text

    @field_validator("questions")
    @classmethod
    def _not_empty(cls, v: Phrases) -> Phrases:
        if not v.uz and not v.ru:
            raise ValueError("give at least one question in uz or ru")
        return v


class Knowledge(BaseModel):
    business: Business
    items: list[Item] = Field(default_factory=list)
    faq: list[Faq] = Field(default_factory=list)


class KnowledgeError(Exception):
    """The knowledge file is missing or has a mistake; the message says where."""


def load_knowledge(path: Path) -> Knowledge:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KnowledgeError(f"knowledge file not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise KnowledgeError(f"{path}: YAML syntax error: {exc}") from exc
    try:
        return Knowledge.model_validate(raw or {})
    except ValidationError as exc:
        lines = [f"  {'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()]
        raise KnowledgeError(f"{path} has mistakes:\n" + "\n".join(lines)) from exc


def format_price(amount: int, currency: str) -> str:
    return f"{amount:,}".replace(",", " ") + f" {currency}"


@dataclass
class Chunk:
    """One fact the bot can answer from."""

    id: str
    kind: str  # address | hours | contact | about | price_list | item | faq
    search_text: str  # every wording in every language, used for search
    answer: Text  # the reply in uz (Latin) and ru
    extra: dict = field(default_factory=dict)


def _item_line(item: Item, currency: Text, lang: str) -> str:
    name = item.name.uz if lang == "uz" else item.name.ru
    if item.price is None:
        price = "narxini administrator aytadi" if lang == "uz" else "цену уточнит администратор"
    else:
        price = format_price(item.price, currency.uz if lang == "uz" else currency.ru)
        if item.price_from:
            price = f"{price} dan" if lang == "uz" else f"от {price}"
    line = f"{name}: {price}"
    if item.note:
        line += f" ({item.note.uz if lang == 'uz' else item.note.ru})"
    if item.duration_min:
        line += (
            f", taxminan {item.duration_min} daqiqa"
            if lang == "uz"
            else f", около {item.duration_min} минут"
        )
    return line


def build_chunks(kb: Knowledge) -> list[Chunk]:
    b = kb.business
    chunks: list[Chunk] = []

    addr_uz = b.address.uz + (f". Mo'ljal: {b.landmark.uz}" if b.landmark else "")
    addr_ru = b.address.ru + (f". Ориентир: {b.landmark.ru}" if b.landmark else "")
    if b.map_url:
        addr_uz += f"\nXarita: {b.map_url}"
        addr_ru += f"\nКарта: {b.map_url}"
    chunks.append(
        Chunk(
            "address",
            "address",
            " ".join(
                [b.address.uz, b.address.ru, *(x for t in [b.landmark] if t for x in (t.uz, t.ru))]
            )
            + " manzil qayerda joylashgan lokatsiya адрес где находитесь",
            Text(uz=f"Manzilimiz: {addr_uz}", ru=f"Наш адрес: {addr_ru}"),
        )
    )
    chunks.append(
        Chunk(
            "hours",
            "hours",
            f"{b.hours.uz} {b.hours.ru} ish vaqti soat ochiq график работы часы",
            Text(uz=f"Ish vaqtimiz: {b.hours.uz}", ru=f"Мы работаем: {b.hours.ru}"),
        )
    )
    contacts = [
        ("Telefon", "Телефон", b.phone),
        ("Instagram", "Instagram", b.instagram),
        ("Telegram", "Telegram", b.telegram),
    ]
    present = [(uz, ru, v) for uz, ru, v in contacts if v]
    if present:
        chunks.append(
            Chunk(
                "contact",
                "contact",
                "telefon raqam nomer aloqa bog'lanish телефон номер связаться контакты",
                Text(
                    uz="\n".join(f"{uz}: {v}" for uz, _, v in present),
                    ru="\n".join(f"{ru}: {v}" for _, ru, v in present),
                ),
            )
        )
    if b.about:
        chunks.append(Chunk("about", "about", f"{b.name} {b.about.uz} {b.about.ru}", b.about))

    if kb.items:
        chunks.append(
            Chunk(
                "price_list",
                "price_list",
                "narxlar narx ro'yxati prays xizmatlar nima bor цены прайс услуги что есть",
                Text(
                    uz="Narxlarimiz:\n"
                    + "\n".join("• " + _item_line(i, b.currency, "uz") for i in kb.items),
                    ru="Наши цены:\n"
                    + "\n".join("• " + _item_line(i, b.currency, "ru") for i in kb.items),
                ),
            )
        )
    for n, item in enumerate(kb.items, 1):
        chunks.append(
            Chunk(
                f"item-{n}",
                "item",
                " ".join([item.name.uz, item.name.ru, *item.keywords]),
                Text(uz=_item_line(item, b.currency, "uz"), ru=_item_line(item, b.currency, "ru")),
            )
        )
    for n, faq in enumerate(kb.faq, 1):
        chunks.append(
            Chunk(
                f"faq-{n}",
                "faq",
                " ".join([*faq.questions.uz, *faq.questions.ru]),
                faq.answer,
            )
        )
    return chunks
