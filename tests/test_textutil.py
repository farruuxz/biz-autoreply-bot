import pytest

from app.textutil import cyr_to_lat, detect_lang, lat_to_cyr, normalize, to_script


@pytest.mark.parametrize(
    ("cyr", "lat"),
    [
        ("Ўзбекистон", "O'zbekiston"),
        ("қанча", "qancha"),
        ("Тошкент шаҳри", "Toshkent shahri"),
        ("Ер", "Yer"),
        ("ғишт", "g'isht"),
        ("Сколько стоит?", "Skolko stoit?"),
    ],
)
def test_cyr_to_lat(cyr, lat):
    assert cyr_to_lat(cyr) == lat


@pytest.mark.parametrize(
    ("lat", "cyr"),
    [
        ("O'zbekiston", "Ўзбекистон"),
        ("Toshkent shahri", "Тошкент шаҳри"),
        ("ertaga", "эртага"),
        ("yer", "ер"),
        ("g'isht", "ғишт"),
        ("choy", "чой"),
        ("Yo'q", "Йўқ"),
    ],
)
def test_lat_to_cyr(lat, cyr):
    assert lat_to_cyr(lat) == cyr


def test_lat_to_cyr_keeps_links_handles_and_placeholders():
    out = lat_to_cyr("Xarita: https://yandex.uz/maps/1 va @nafis_demo, {name}")
    assert "https://yandex.uz/maps/1" in out
    assert "@nafis_demo" in out
    assert "{name}" in out
    assert out.startswith("Харита:")


def test_lat_to_cyr_unifies_apostrophes():
    assert lat_to_cyr("Oʻzbekiston") == lat_to_cyr("O’zbekiston") == "Ўзбекистон"


def test_normalize_is_the_same_for_all_scripts_and_apostrophes():
    assert normalize("Narxi qancha?") == normalize("Нархи қанча?") == "narxi qancha"
    assert normalize("to‘lov") == normalize("to'lov") == normalize("tolov")


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Soch olish narxi qancha?", "uz_latn"),
        ("Манзилингиз қаерда?", "uz_cyrl"),
        ("Нархлар неча пул", "uz_cyrl"),
        ("Сколько стоит стрижка?", "ru"),
        ("Где вы находитесь?", "ru"),
        ("Вы работаете в выходные?", "ru"),
        ("skolko stoit manikyur", "ru"),
        ("123", "uz_latn"),
    ],
)
def test_detect_lang(text, lang):
    assert detect_lang(text) == lang


def test_to_script():
    assert to_script("Salom", "uz_cyrl") == "Салом"
    assert to_script("Salom", "uz_latn") == "Salom"
