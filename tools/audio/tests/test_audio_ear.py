"""Tests of the text side of the check with Whisper, and of the names of the letters. No model is needed."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from l3audio import ear, phones


def test_rivals():
    assert ear.rivals("cô", "vi") == ["cô", "cồ", "cố", "cổ", "cộ"]
    assert ear.rivals("bạn", "vi") == ["bạn", "ban", "bàn", "bán", "bản"]
    assert ear.rivals("một", "vi") == ["một", "mốt"]  # a syllable with an ending stop has two tones only
    assert "cháu" in ear.rivals("cháu", "vi") and "chau" in ear.rivals("cháu", "vi")
    assert ear.rivals("cảm ơn", "vi") == ["cảm ơn"]
    assert len(ear.rivals("A", "en")) == 26


def test_southern_spelling_is_no_mistake():
    assert ear.error("dạ vâng", "dạ dâng", "vi") == 0
    assert ear.error("cũng ngã", "củng ngả", "vi") == 0
    assert ear.error("Lan ơi", "Lang ơi", "vi") == 0
    assert ear.error("Việt Nam, bát", "Việc Nam, bác", "vi") == 0
    assert ear.error("Lan ơi", "Làng ơi", "vi") > 0
    assert ear.error("em ăn", "em anh", "vi") > 0
    assert ear.error("tin", "tinh", "vi") > 0


def test_letters():
    assert phones.letter_names("A") == "[A](/ˈA/)"
    assert phones.letter_names("A coffee, please.") == "A coffee, please."
    assert phones.letter_names("I’m Linh.") == "I’m Linh."
    assert phones.letter_names("He is W-A-Y.") == "He is [W](/dˈʌbᵊljˌu/), [A](/ˈA/), [Y](/wˈI/)."


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok  ", name)


def test_many_lines_in_one_look():
    texts = ["Chào em!", "Anh ăn gì?", "Một tô phở."]
    assert ear.by_line(texts, "Chào em, anh ăn gì? Một tô phở.", "vi") == [0, 0, 0]
    assert ear.by_line(texts, "Chào em, anh ăn gì? Một tô phố.", "vi") == [0, 0, 1]
    assert ear.by_line(texts, "Chào em, anh gì? Một tô phở.", "vi") == [0, 1, 0]
    assert ear.by_line(texts, "Chào em, ạ, anh ăn gì? Một tô phở.", "vi") == [1, 1, 0]
    assert ear.by_line(texts, "", "vi") == [2, 3, 3]


def test_the_times_of_each_line_of_a_look():
    pieces = [(" Hi,", 0.0, 0.3), (" Sam.", 0.3, 0.7), (" Tea", 1.5, 1.9), (" please.", 1.9, 2.4)]
    first, second = ear.cut_pieces(["Hi, Sam.", "Tea please."], pieces)
    assert (first[0][0], first[0][1], second[0][1], second[-1][2]) == ("H", 0.0, 1.5, 2.4)
    assert ear.cut_pieces(["Hi, Sam.", "Tee please."], pieces)[1] is None


def test_sounds_of_a_language_that_whisper_does_not_know():
    assert ear.sound_error("ˈsal.weː", "s a l v e") == (1, 5)  # w and v are not the same sound
    assert ear.sound_error("ˈɡraːtɪa", "ɡ r a t i ɑː") == (0, 6)
    assert ear.sound_error("tʃu", "tʃ uː")[0] == 0
    assert ear.sound_error("ˈkaweː", "k aː w e d") == (0, 4)  # one more sound at the end is a habit of the model
    assert ear.sound_error("ˈkaweː", "d k aː w e") == (1, 4)
