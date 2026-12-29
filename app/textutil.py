"""Text helpers for Uzbek (Latin and Cyrillic) and Russian.

Customers in Uzbekistan write in three ways: Uzbek Latin, Uzbek Cyrillic and Russian,
often with typos and without the o'/g' apostrophes. Search works on one normalized
form, and answers are converted back to the script the customer used.
"""

import re
import unicodedata
from typing import Literal

Lang = Literal["uz_latn", "uz_cyrl", "ru"]

_APOSTROPHES = "ʻʼ’‘`´'"

# Uzbek Cyrillic -> Latin (official 1995 alphabet), plus Russian-only letters.
_CYR_TO_LAT = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "yo",
    "ж": "j",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "x",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "sh",
    "ъ": "'",
    "ы": "i",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
    "ў": "o'",
    "қ": "q",
    "ғ": "g'",
    "ҳ": "h",
}

_UZ_CYRL_LETTERS = set("ўқғҳ")
_RU_ONLY_LETTERS = set("ыщэъ")
_RU_WORDS = {
    "сколько",
    "стоит",
    "цена",
    "где",
    "как",
    "адрес",
    "когда",
    "работаете",
    "здравствуйте",
    "привет",
    "можно",
    "есть",
    "у",
    "вас",
    "вы",
    "это",
    "что",
    "до",
    "скольки",
    "мне",
    "хочу",
    "спасибо",
    "записаться",
    "стрижка",
    "доставка",
    "открыты",
}
_UZ_CYRL_WORDS = {
    "салом",
    "нарх",
    "нархи",
    "манзил",
    "манзилингиз",
    "борми",
    "керак",
    "неча",
    "пул",
    "сизлар",
    "сиз",
    "соат",
    "қанча",
    "ишлайсизлар",
    "рахмат",
    "раҳмат",
    "қаерда",
}
# Russian typed in Latin letters ("skolko stoit") is common in chats.
_RU_LATIN_WORDS = {"skolko", "stoit", "cena", "tsena", "gde", "adres", "zdravstvuyte", "privet"}

_WORD_RE = re.compile(r"[a-z0-9']+")


def unify_apostrophes(text: str) -> str:
    for ch in _APOSTROPHES:
        text = text.replace(ch, "'")
    return text


def cyr_to_lat(text: str) -> str:
    """Transliterate Uzbek or Russian Cyrillic to Uzbek Latin, keeping letter case."""
    out = []
    for i, ch in enumerate(text):
        low = ch.lower()
        if low == "е":
            # "е" is "ye" at the start of a word and after a vowel, "e" elsewhere.
            prev = text[i - 1].lower() if i else " "
            lat = "ye" if not prev.isalpha() or prev in "аеёиоуўэюя" else "e"
        else:
            lat = _CYR_TO_LAT.get(low)
        if lat is None:
            out.append(ch)
        elif ch.isupper():
            out.append(lat[:1].upper() + lat[1:])
        else:
            out.append(lat)
    return "".join(out)


# Latin -> Cyrillic, longest letter groups first.
_LAT_TO_CYR = [
    ("yo'", "йў"),
    ("o'", "ў"),
    ("g'", "ғ"),
    ("sh", "ш"),
    ("ch", "ч"),
    ("yo", "ё"),
    ("yu", "ю"),
    ("ya", "я"),
    ("ye", "е"),
    ("ts", "ц"),
    ("a", "а"),
    ("b", "б"),
    ("d", "д"),
    ("e", "е"),
    ("f", "ф"),
    ("g", "г"),
    ("h", "ҳ"),
    ("i", "и"),
    ("j", "ж"),
    ("k", "к"),
    ("l", "л"),
    ("m", "м"),
    ("n", "н"),
    ("o", "о"),
    ("p", "п"),
    ("q", "қ"),
    ("r", "р"),
    ("s", "с"),
    ("t", "т"),
    ("u", "у"),
    ("v", "в"),
    ("x", "х"),
    ("y", "й"),
    ("z", "з"),
    ("'", "ъ"),
]
# Left as they are: links, @usernames, emails and {placeholders}.
_URLISH = re.compile(r"(https?://\S+|www\.\S+|@\w+|\S+@\S+\.\w+|\{\w+\})")


def lat_to_cyr(text: str) -> str:
    """Uzbek Latin -> Uzbek Cyrillic. Links, @usernames and emails are left as they are."""
    parts = _URLISH.split(unify_apostrophes(text))
    return "".join(p if _URLISH.fullmatch(p) else _lat_to_cyr_plain(p) for p in parts)


def _lat_to_cyr_plain(text: str) -> str:
    out = []
    i = 0
    while i < len(text):
        for lat, cyr in _LAT_TO_CYR:
            chunk = text[i : i + len(lat)]
            if chunk.lower() == lat:
                # "e" at the start of a word is "э" in Uzbek Cyrillic.
                if lat == "e" and (i == 0 or not text[i - 1].isalpha()):
                    cyr = "э"
                out.append(cyr[:1].upper() + cyr[1:] if chunk[:1].isupper() else cyr)
                i += len(lat)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def normalize(text: str) -> str:
    """One searchable form for every script: lowercase Latin, no apostrophes or punctuation."""
    text = unicodedata.normalize("NFC", text).lower()
    text = cyr_to_lat(unify_apostrophes(text))
    text = text.replace("'", "")
    return " ".join(_WORD_RE.findall(text.replace("'", "")))


def words(text: str) -> list[str]:
    return normalize(text).split()


def detect_lang(text: str, default: Lang = "uz_latn") -> Lang:
    """Guess how the customer writes: Uzbek Latin, Uzbek Cyrillic or Russian."""
    low = unify_apostrophes(text.lower())
    letters = [ch for ch in low if ch.isalpha()]
    if not letters:
        return default
    cyr = sum(1 for ch in letters if "а" <= ch <= "я" or ch in "ёўқғҳ")
    if cyr * 2 >= len(letters):
        if _UZ_CYRL_LETTERS & set(low):
            return "uz_cyrl"
        if _RU_ONLY_LETTERS & set(low):
            return "ru"
        tokens = set(re.findall(r"[а-яёўқғҳ]+", low))
        uz_hits = len(tokens & _UZ_CYRL_WORDS) + sum(
            1 for t in tokens if t.endswith(("ми", "лар", "мизда", "нгиз"))
        )
        ru_hits = len(tokens & _RU_WORDS)
        return "uz_cyrl" if uz_hits > ru_hits else "ru"
    tokens = set(_WORD_RE.findall(low))
    if tokens & _RU_LATIN_WORDS:
        return "ru"
    return "uz_latn"


def to_script(text_uz_latn: str, lang: Lang) -> str:
    """Show an Uzbek Latin text in the customer's script."""
    return lat_to_cyr(text_uz_latn) if lang == "uz_cyrl" else text_uz_latn


def base_lang(lang: Lang) -> Literal["uz", "ru"]:
    return "ru" if lang == "ru" else "uz"
