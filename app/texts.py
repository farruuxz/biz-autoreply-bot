"""Phrases the bot says itself. Uzbek is written in Latin; Cyrillic is made from it."""

from app.textutil import Lang, base_lang, to_script

TEXTS: dict[str, dict[str, str]] = {
    "greeting": {
        "uz": "Assalomu alaykum! {name} yordamchisiman. Narxlar, manzil va ish vaqti haqida so'rashingiz mumkin. Javob bera olmasam, savolingizni administratorga yuboraman.",
        "ru": "Здравствуйте! Я помощник {name}. Спросите о ценах, адресе или часах работы. Если я не смогу ответить, передам вопрос администратору.",
    },
    "thanks": {
        "uz": "Arzimaydi! Yana savol bo'lsa, yozing.",
        "ru": "Пожалуйста! Если будут вопросы, пишите.",
    },
    "handoff": {
        "uz": "Bu savolga aniq javob bera olmayman, uni administratorga yubordim. Tez orada shu yerda javob berishadi.",
        "ru": "На этот вопрос я не могу точно ответить, передал его администратору. Вам скоро ответят здесь.",
    },
    "handoff_no_admin": {
        "uz": "Bu savolga aniq javob bera olmayman. Iltimos, administratorga qo'ng'iroq qiling: {phone}",
        "ru": "На этот вопрос я не могу точно ответить. Пожалуйста, позвоните администратору: {phone}",
    },
    "operator": {
        "uz": "Yaxshi, administratorni chaqirdim. Tez orada shu yerda javob berishadi.",
        "ru": "Хорошо, я позвал администратора. Вам скоро ответят здесь.",
    },
    "operator_no_admin": {
        "uz": "Administrator bilan gaplashish uchun qo'ng'iroq qiling: {phone}",
        "ru": "Чтобы поговорить с администратором, позвоните: {phone}",
    },
    "admin_reply_prefix": {
        "uz": "Administrator javobi:",
        "ru": "Ответ администратора:",
    },
    "not_text": {
        "uz": "Hozircha faqat matnli savollarga javob beraman. Iltimos, savolingizni yozib yuboring.",
        "ru": "Пока я отвечаю только на текстовые вопросы. Пожалуйста, напишите вопрос.",
    },
}

# Words that mean "I want a person".
OPERATOR_WORDS = (
    "operator",
    "administrator",
    "admin",
    "menejer",
    "odam bilan",
    "jonli",
    "оператор",
    "администратор",
    "менеджер",
    "живой",
    "человек",
)
GREETING_WORDS = (
    "salom",
    "assalom",
    "assalomu",
    "salam",
    "privet",
    "zdravstvuyte",
    "dobriy",
    "добрый",
    "здравствуйте",
    "привет",
    "hello",
    "hi",
)
THANKS_WORDS = ("rahmat", "raxmat", "tashakkur", "spasibo", "спасибо", "благодарю", "thanks")


def tr(key: str, lang: Lang, **kwargs: str) -> str:
    # Names and phones are filled in after the script change, so they stay as written.
    return to_script(TEXTS[key][base_lang(lang)], lang).format(**kwargs)
