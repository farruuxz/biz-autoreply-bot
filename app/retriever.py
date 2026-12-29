"""Search: finds the facts closest to the customer's question.

Character n-grams inside words make the search forgive typos and Uzbek and Russian
word endings ("narxi", "narxlari", "narx"). Small shops have tens of facts, so plain
Python is enough: no vector database, no embeddings API.
"""

import math
from collections import Counter
from dataclasses import dataclass

from app.knowledge import Chunk
from app.textutil import normalize

# What the question is about, by words customers use. Word stems are matched by prefix.
INTENTS: dict[str, tuple[str, ...]] = {
    "price": (
        "narx",
        "nech pul",
        "necha pul",
        "qancha",
        "puli",
        "summa",
        "prays",
        "price",
        "skolko",
        "stoit",
        "tsen",
        "cena",
        "сколько",
        "стоит",
        "стоимост",
        "цен",
        "почем",
        "прайс",
        "kancha",
        "qanca",
    ),
    "address": (
        "manzil",
        "qayer",
        "qaerd",
        "kayer",
        "lokats",
        "lokatsiya",
        "mo'ljal",
        "joylash",
        "adres",
        "gde",
        "адрес",
        "где",
        "наход",
        "доех",
        "проех",
        "ориент",
        "локац",
    ),
    "hours": (
        "soat",
        "ochiq",
        "ishlaysiz",
        "ish vaqt",
        "vaqt",
        "grafik",
        "rejim",
        "dam olish",
        "yakshanba",
        "shanba",
        "когда",
        "работа",
        "открыт",
        "закрыт",
        "выходн",
        "до сколь",
        "график",
        "режим",
    ),
    "services": ("xizmat", "xizmatlar", "услуг", "nima qilasiz", "что делаете", "ассортимент"),
    "contact": (
        "telefon",
        "raqam",
        "nomer",
        "aloqa",
        "bog'lan",
        "телефон",
        "номер",
        "связ",
        "контакт",
    ),
}
_INTENT_KINDS = {
    "price": {"item", "price_list"},
    "address": {"address"},
    "hours": {"hours"},
    "contact": {"contact"},
    "services": {"price_list"},
}


# Stems are written in any script and compared in the normalized form.
_STEMS = {intent: tuple(normalize(s) for s in stems) for intent, stems in INTENTS.items()}


def detect_intents(question: str) -> set[str]:
    """Which kinds of facts the question asks about (a word must start with a stem)."""
    text = " " + normalize(question)
    return {intent for intent, stems in _STEMS.items() if any(f" {s}" in text for s in stems)}


# Words that appear in almost any question and say nothing about the topic.
STOPWORDS = {
    normalize(w)
    for w in (
        "bormi",
        "bor",
        "mi",
        "sizlarda",
        "sizda",
        "sizlar",
        "siz",
        "qanday",
        "bo'ladimi",
        "kerak",
        "iltimos",
        "va",
        "bilan",
        "uchun",
        "ham",
        "yoki",
        "есть",
        "ли",
        "у",
        "вас",
        "вы",
        "мне",
        "можно",
        "как",
        "какие",
        "а",
        "и",
        "в",
        "на",
        "с",
        "не",
        "это",
        "ваш",
        "pls",
        "please",
        "qilasiz",
        "qilasizmi",
        "qilasizlar",
        "qilasizlarmi",
        "qiladi",
        "qiladimi",
        "bo'ladi",
        "mumkin",
        "mumkinmi",
        "делаете",
        "делают",
        "делать",
        "делаешь",
    )
}


def _grams(text: str) -> Counter[str]:
    grams: Counter[str] = Counter()
    for word in normalize(text).split():
        if len(word) < 2 or word in STOPWORDS:
            continue
        padded = f"^{word}$"
        for n in (3, 4, 5):
            for i in range(len(padded) - n + 1):
                grams[padded[i : i + n]] += 1
    return grams


# Similarity above which we take it that the question names a product or service.
ITEM_NAMED = 0.15


def _price_list_score(best_item: float, intents: set[str]) -> float:
    if best_item >= ITEM_NAMED:
        return 0.3  # a service is named: its own line answers better
    return 0.6 if "price" in intents else 0.45


@dataclass
class Hit:
    chunk: Chunk
    score: float  # 0..1, how well the fact matches the question
    similarity: float


class Retriever:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        docs = [_grams(c.search_text) for c in chunks]
        df: Counter[str] = Counter()
        for d in docs:
            df.update(d.keys())
        n = len(docs)
        self._idf = {g: math.log((1 + n) / (1 + f)) + 1 for g, f in df.items()}
        self._vectors = [self._weigh(d) for d in docs]

    def _weigh(self, grams: Counter[str]) -> dict[str, float]:
        vec = {g: (1 + math.log(c)) * self._idf.get(g, 0.0) for g, c in grams.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items() if v}

    def search(self, question: str, k: int = 4) -> list[Hit]:
        q = self._weigh(_grams(question))
        intents = detect_intents(question)
        wanted = set().union(*(_INTENT_KINDS[i] for i in intents)) if intents else set()
        sims = [sum(w * vec.get(g, 0.0) for g, w in q.items()) for vec in self._vectors]
        best_item = max(
            (s for c, s in zip(self.chunks, sims, strict=True) if c.kind == "item"), default=0.0
        )
        hits = []
        for chunk, sim in zip(self.chunks, sims, strict=True):
            score = sim
            if chunk.kind in wanted:
                # The question is clearly about this kind of fact.
                score = 0.35 + 0.65 * sim
            if chunk.kind == "price_list" and intents & {"price", "services"}:
                # "How much is a haircut?" gets that item; "your prices?" gets the whole list.
                score = _price_list_score(best_item, intents)
            hits.append(Hit(chunk, min(score, 1.0), sim))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]
