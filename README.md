# biz-autoreply-bot

[![CI](https://github.com/farruuxz/biz-autoreply-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/farruuxz/biz-autoreply-bot/actions/workflows/ci.yml)

**Kichik biznes uchun avtojavob bot.** Do'kon yoki salon egasi bitta faylga narxlar, manzil,
ish vaqti va ko'p beriladigan savollarni yozadi. Bot mijozlarga o'zbekcha (lotin yoki kirill)
yoki ruscha shu fayl asosida javob beradi. Javobni bilmasa, o'ylab topmaydi: savolni
administratorga yuboradi, administratorning javobi esa mijozga o'sha chatga qaytadi.

[Русская версия](README.ru.md)

- **Telegram bot**: mijozlar shaxsiy chatda yozadi, savollar xodimlar chatiga boradi.
- **3 xil yozuv**: "Soch olish narxi qancha?", "Нархи қанча?", "Сколько стоит стрижка?"
  bir xil topiladi va javob mijoz yozgan yozuvda qaytadi.
- **Sun'iy intellektsiz ham ishlaydi**: kalitsiz bot fayldagi tayyor javoblarni beradi.
  `ANTHROPIC_API_KEY` qo'yilsa, Claude topilgan faktlardan tabiiy javob yozadi.
- **Egasi uchun**: `/stats` buyrug'i bot javob bera olmagan savollarni ko'rsatadi,
  ularni faylga qo'shib `/reload` qilinadi.
- **Demo sahifa** va `/api/ask`: Telegramsiz ham brauzerda sinab ko'rish mumkin.

Stek: Python 3.12, FastAPI, aiogram 3, SQLite (aiosqlite), Pydantic, Anthropic SDK
(ixtiyoriy), Docker, GitHub Actions, pytest (103 test, tarmoqsiz).

## Qanday ishlaydi

```
 mijoz (Telegram, keyin Instagram) ─▶ kanal ─▶ Assistant.handle()
                                                   │
          1. til va yozuvni aniqlash ◀─────────────┤
          2. knowledge.yaml dan qidiruv (RAG) ◀────┤
          3. javob: Claude yoki tayyor javob ◀─────┤
          4. ishonch past bo'lsa ─▶ administrator chati ─▶ reply ─▶ mijozga
```

1. **Til.** Matn lotin, o'zbek kirill (ў, қ, ғ, ҳ va so'zlar bo'yicha) yoki rus tilida
   ekanini aniqlaydi.
2. **Qidiruv.** Fayldagi har bir fakt (har bir xizmat narxi, manzil, ish vaqti, har bir
   FAQ) alohida bo'lak bo'ladi. Savol va bo'laklar bitta lotin ko'rinishga keltiriladi
   (kirill ham, apostroflar ham), keyin so'z ichidagi 3-5 harfli bo'laklar bo'yicha TF-IDF
   o'xshashligi hisoblanadi. Shu sabab "narxi", "narxlari", "нархлар" va xatolar bilan
   yozilgan so'zlar ham topiladi. Savol turi (narx, manzil, vaqt, aloqa) alohida aniqlanib,
   mos bo'lakka ball qo'shiladi. Kichik biznesda faktlar o'nlab bo'ladi, shuning uchun
   vektor baza va embedding API kerak emas.
3. **Javob.** Kalit bo'lmasa, eng mos faktning tayyor javobi beriladi. Kalit bo'lsa,
   Claude'ga faqat topilgan faktlar va biznes kartasi beriladi; u JSON (`can_answer`,
   `answer`, `fact_ids`) qaytaradi. Mijoz xabari `<customer_message>` ichida beriladi va
   undagi "qoidalarni unut" kabi gaplar buyruq deb qabul qilinmaydi.
4. **Tekshiruv.** Claude javobida faktlarda yo'q 3+ xonali son (narx, telefon) bo'lsa,
   javob yuborilmaydi va savol administratorga ketadi. API ishlamasa, bot tayyor
   javoblarga o'tadi.
5. **Odamga uzatish.** Ball `MIN_SCORE` dan past bo'lsa yoki mijoz "operator" deb yozsa,
   savol xodimlar chatiga boradi. Xodim o'sha xabarga reply qiladi va bot javobni mijozga
   yuboradi ("Administrator javobi: ..."). Admin chati sozlanmagan bo'lsa, mijozga
   telefon raqami beriladi: bot hech qachon "javob berishadi" deb yolg'on va'da bermaydi.

## Ishga tushirish

Python 3.12+ kerak.

```bash
git clone https://github.com/farruuxz/biz-autoreply-bot
cd biz-autoreply-bot
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
cp knowledge.example.yaml knowledge.yaml   # o'z ma'lumotlaringizni yozing
```

**Brauzerda sinash** (Telegramsiz): `uvicorn app.main:app`, keyin http://localhost:8000.

**Telegram bot:**

1. [@BotFather](https://t.me/BotFather) da bot yarating, tokenni `.env` dagi
   `TELEGRAM_BOT_TOKEN` ga qo'ying.
2. Xodimlar guruhini yarating va botni qo'shing (yoki o'zingiz botga shaxsiy yozing).
   Guruhdagi bot o'z xabarlariga qilingan reply'larni va buyruqlarni maxfiylik rejimida
   ham ko'radi, boshqa sozlash kerak emas.
3. Guruhga `/stats` deb yozing (shaxsiy chatda istalgan matn) va
   `python -m app.admin_id` ni ishga tushiring. Chiqqan `ADMIN_CHAT_ID=...` qatorini
   `.env` ga qo'ying.
4. `python -m app.bot`, so'ng botga "Narxlar qancha?" deb yozing.

**Docker:** `make up` (veb + bot), to'xtatish `make down`.

### Muhit o'zgaruvchilari

| Kalit | Nima uchun | Majburiy |
|---|---|---|
| `KNOWLEDGE_FILE` | biznes ma'lumotlari fayli (`knowledge.yaml`) | yo'q, yo'q bo'lsa demo salon ishlatiladi |
| `TELEGRAM_BOT_TOKEN` | @BotFather bergan token | Telegram uchun ha |
| `ADMIN_CHAT_ID` | javobsiz savollar boradigan chat id | yo'q, lekin tavsiya etiladi |
| `ADMIN_LANG` | admin chatidagi xabarlar tili: `uz` yoki `ru` | yo'q |
| `ANTHROPIC_API_KEY` | Claude bilan tabiiy javoblar | yo'q |
| `LLM_MODEL`, `LLM_EFFORT` | model va "fikrlash" darajasi (standart `claude-opus-5-6`, `low`) | yo'q |
| `MIN_SCORE` | shu balldan past bo'lsa savol odamga ketadi (0..1, standart 0.38) | yo'q |
| `API_TOKEN` | qo'yilsa, `/api/ask` `Authorization: Bearer ...` talab qiladi | yo'q |
| `RATE_LIMIT_PER_MINUTE` | bir IP dan daqiqasiga savollar soni | yo'q |
| `RUN_BOT_IN_WEB`, `SITE_URL` | botni webhook orqali veb-server ichida ishlatish | bepul hosting uchun |

Kalitni olish: `ant auth login` yoki Console'da yaratilgan kalitni `ANTHROPIC_API_KEY` ga
qo'ying ([ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
Claude Opus 5.6 30 kunlik ma'lumot saqlashni talab qiladi; arzonroq model kerak bo'lsa,
`LLM_MODEL` ni almashtiring.

## Bilim fayli

Hammasi `knowledge.yaml` da: `business` (nomi, manzil, mo'ljal, ish vaqti, telefon),
`items` (xizmat yoki mahsulot, narx, "dan" belgisi, izoh, davomiyligi, qo'shimcha so'zlar)
va `faq` (bir savolning bir nechta yozilishi va javob). Matnlar o'zbek (lotin) va rus
tilida yoziladi, kirill javoblar avtomatik yasaladi. Namuna: [knowledge.example.yaml](knowledge.example.yaml).
Faylda xato bo'lsa, bot qaysi joyda xato ekanini aytadi (masalan `items.0.price`).

## Admin chati buyruqlari

| Buyruq | Nima qiladi |
|---|---|
| savol xabariga reply | javobni mijozga yuboradi |
| `/stats` | 7 kunlik hisobot va bot javob bera olmagan savollar |
| `/reload` | `knowledge.yaml` ni qayta o'qiydi (botni to'xtatmasdan) |

Mijoz uchun: `/start`, `/operator` (administratorni chaqirish).

## Bepul joylashtirish (Render)

`render.yaml` bitta bepul veb-servis yaratadi: demo sahifa, API va webhook orqali
Telegram bot. Render'da GitHub bilan kiring, **New > Blueprint**, shu repozitoriyni
tanlang va `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID` (va xohlasangiz `ANTHROPIC_API_KEY`) ni
kiriting. Manzil `RENDER_EXTERNAL_URL` dan avtomatik olinadi. Bepul servis 15 daqiqa
harakatsiz qolsa uxlaydi, birinchi xabarga javob taxminan bir daqiqa kechikadi; disk
vaqtinchalik, savollar jurnali qayta ishga tushganda tozalanadi.

## Instagram Direct'ni qo'shish

Yadro kanalga bog'liq emas (`app/assistant.py`). Yangi kanal uchun:

1. `Sender` ni yozing: `async def send(chat_id, text)` (Instagram uchun Meta Graph API
   orqali xabar yuborish).
2. Webhook'da kelgan xabarni `Incoming("instagram", sender_id, text, name)` ga aylantirib,
   `assistant.handle()` ni chaqiring va javobni yuboring.
3. `assistant.register_channel("instagram", sender)`.

Javobsiz savollar o'sha Telegram admin chatiga boradi, xodim reply'i esa Instagram'dagi
mijozga qaytadi. Bu yo'l testda soxta kanal bilan tekshirilgan
(`tests/test_handoff.py::test_another_channel_can_be_plugged_in`).

## Loyiha tuzilmasi

```
app/
  textutil.py        lotin ⇄ kirill, normallashtirish, til aniqlash
  knowledge.py       knowledge.yaml modeli va faktlarga bo'lish
  retriever.py       qidiruv: n-gram TF-IDF + savol turi
  llm.py             Claude: faqat faktlardan javob, JSON sxema, son tekshiruvi
  assistant.py       yadro: javob, odamga uzatish, javobni qaytarish
  store.py           SQLite: savollar jurnali, uzatilgan savollar, statistika
  channels/telegram.py   aiogram handlerlari, admin chati
  main.py            FastAPI: /health, demo sahifa, /api/ask, /telegram/webhook
  bot.py             Telegram polling rejimi
  admin_id.py        ADMIN_CHAT_ID ni topish
tests/               103 test; Telegram va Claude soxta, tarmoq kerak emas
```

## Testlar

```bash
make test    # pytest
make lint    # ruff
```

Testlar 3 yozuvda 24 ta odatiy savolni, odamga uzatish va reply'ni qaytarishni, haqiqiy
aiogram handlerlarini (soxta Telegram ulanishi bilan), webhook maxfiy kalitini, Claude
rejimini (soxta klient: to'g'ri javob, "bilmayman", o'ylab topilgan narx, rad etish, API
xatosi) va API'ni tekshiradi. CI Docker obrazini yig'ib, konteyner javob berishini ham
tekshiradi.

## Cheklovlar

- Rasm va ovozli xabarlarga hozircha javob yo'q, bot matn yozishni so'raydi.
- Tayyor javoblar rejimida bot bitta faktni qaytaradi; murakkab savollarni ("soch olish va
  bo'yash birga qancha?") Claude rejimi yaxshiroq tushunadi.
- Navbatga yozish (bron) qilinmaydi: bunday so'rov administratorga yuboriladi.
