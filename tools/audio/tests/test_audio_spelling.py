"""Tests of the text and the symbols for the languages of espeak. Only Python is needed, and num2words for Korean."""

import sys
import types

import pytest
from l3audio import ear, spelling


def spoken(line):
    for needed in ("numpy", "scipy", "soundfile"):
        pytest.importorskip(needed)
    from l3audio import make

    return make.spoken(line)


def test_the_quotation_marks_of_french_go_away():
    assert spelling.tidy("«\u00a0Vous\u00a0»\u202f?") == "Vous?"
    assert spelling.tidy("Bonjour, bonjour\u202f!") == "Bonjour, bonjour!"
    assert spoken(dict(language="fr", text="Il dit : «\u00a0Oui\u00a0»")) == "Il dit: Oui"


def test_a_line_of_another_language_does_not_change():
    assert spoken(dict(language="en", text="Hello  “you”")) == "Hello  “you”"


def test_fold_keeps_only_symbols_that_the_models_know():
    assert spelling.fold("¿kˈe tˈal?") == "kˈe tˈal?"
    assert spelling.fold("ɡg ɫ") == "ɡɡ l"


def test_the_full_stop_in_a_hindi_sound_is_not_the_end():
    assert spelling.hindi("लड़का।", "lˈər.kaː.") == "lˈəɽkaː."
    assert spelling.hindi("घर।", "ɡʱˈər.") == "ɡʱˈər."


def flat(text, language):
    """The parts that go to espeak, in brackets."""
    return spelling.sounds(text, language, say=lambda t, _: f"[{t.strip()}]")


def test_a_name_from_another_language_keeps_its_sound():
    assert flat("Mucho gusto, Hà. Soy Fermín.", "es") == "[Mucho gusto,] xˈa[. Soy Fermín.]"
    assert flat("Não é “ai”. É Hải.", "pt") == "[Não] ˈɛ [ai.] ˈɛ xˈI."
    assert flat('Não é "ai". É Hải.', "pt") == '[Não] ˈɛ ["ai".] ˈɛ xˈI.'
    assert flat("Hà", "es") == "xˈa"


def test_a_noise_is_not_a_row_of_letters():
    assert flat("Shhh. Clic, clic...", "es") == "ʃːː[. Clic, clic...]"
    assert flat("¡Riiing! Es el celular.", "es") == "¡rˈiːŋ[! Es el celular.]"
    assert flat("Krrrrrr", "es") == "krːː" and flat("Zzzz", "pt") == "zːː"
    assert flat("Sí, perro.", "es") == "[Sí, perro.]"


def test_what_is_only_for_the_eye():
    assert spelling.tidy("GRA-cias") == "gracias" and spelling.tidy("a-DIÓS") == "adiós"
    assert spelling.tidy("Dov'è Jean-Luc?") == "Dov'è Jean-Luc?"
    assert spelling.tidy("ㄴ + ㅏ = 나") == "ㄴ, 아, 나"
    assert spelling.tidy("म + -े = मे") == "म, ए, मे"
    assert spelling.tidy("Teig + Schüssel = die Teigschüssel") == "Teig, Schüssel, die Teigschüssel"


def test_whisper_writes_korean_numbers_as_digits():
    pytest.importorskip("num2words")
    assert ear.units("커피 2잔 주세요.", "ko") == list("커피두잔주세요")
    assert ear.units("12시 30분", "ko") == list("열두시삼십분")
    assert ear.units("20살이에요", "ko") == list("스무살이에요")
    assert ear.error("이거 얼마예요?", "이거얼마예요", "ko") == 0


def test_a_chinese_sign_in_the_reading_gives_no_reading(monkeypatch):
    cut = {"他吃粉。": ["他", "吃", "粉", "。"], "老人：“吃。”": ["老人", "：", "“", "吃", "。", "”"]}
    monkeypatch.setitem(sys.modules, "jieba", types.SimpleNamespace(lcut=cut.get))
    assert spelling.by_word("他吃粉。", "tā吃fěn。") == (["他", "粉"], ["tā", "fěn"])
    assert spelling.by_word("老人：“吃。”", "lǎorén：“吃。”") == (["老人"], ["lǎo rén"])
    assert spelling.by_word("他吃粉。", "tā fěn。") == (None, None)


def test_one_syllable_of_pinyin_for_each_chinese_sign():
    assert spelling.parts_of("Tāngmǔ：“shuǐ！shuǐ！") == ["tāng", "mǔ", "shuǐ", "shuǐ"]
    assert spelling.signs("汤姆：“水！水！") == "汤姆水水"
