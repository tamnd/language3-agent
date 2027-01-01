"""Tests of the text side of the check with Whisper, and of the names of the letters. No model is needed."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from l3audio import ear, phones


def test_rivals():
    assert ear.rivals("cô", "vi") == ["cô", "cồ", "cố", "cổ", "cộ"]
    assert ear.rivals("bạn", "vi") == ["bạn", "ban", "bàn", "bán", "bản"]
    assert ear.rivals("một", "vi") == ["một", "mốt"]  # a syllable with an ending stop has two tones only
    assert "cháu" in ear.rivals("cháu", "vi") and "chau" in ear.rivals("cháu", "vi")
    assert ear.rivals("cảm ơn", "vi") == ["cảm ơn"]
    assert len(ear.rivals("A", "en")) == 26
    assert ear.rivals("쌀", "ko") == ["쌀", "살"]
    assert ear.rivals("방", "ko") == ["방", "빵", "팡"]
    assert ear.rivals("나비", "ko") == ["나비"] and ear.rivals("물 있어요?", "ko") == ["물 있어요"]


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
    assert ear.sound_error("ˈkaweː", "k aː w e d") == (1, 4)  # one more sound at the end is a fault


FAR = """
import sys
sys.path.insert(0, {folder!r})
from l3audio import ear
class Fake:
    def choose(self, language, options):
        return {{o: len(o) / 4 for o in options}}
    def listen16(self, x, language, text, whole):
        return [f"{{len(x)}} {{x.max():.2f}} {{language}} {{text}} {{whole}}", []]
ear.serve(Fake(), sys.stdin, sys.stdout)
"""


def far(tmp_path):
    script = tmp_path / "far.py"
    script.write_text(FAR.format(folder=str(pathlib.Path(__file__).resolve().parents[1])))
    return ear.FarEar(f"{sys.executable} {script}", tries=2, wait=0)


def test_the_ear_on_another_computer_answers(tmp_path):
    e = far(tmp_path)
    assert e.choose("vi", ["cô", "cổ"]) == {"cô": 0.5, "cổ": 0.5}
    with pytest.raises(RuntimeError, match="TypeError"):  # a mistake there does not stop it
        e.choose("vi", [1])
    assert e.choose("vi", ["má"]) == {"má": 0.5}
    e.p.kill()  # the other computer had no memory left: the tool starts the ear again
    e.p.wait()
    assert e.choose("vi", ["má"]) == {"má": 0.5}


def test_an_ear_that_never_answers_stops_the_run():
    with pytest.raises(SystemExit):
        ear.FarEar(f"{sys.executable} -c pass", tries=2, wait=0).choose("vi", ["má"])


def test_a_clip_goes_to_the_other_computer(tmp_path):
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("soxr")
    heard, words = far(tmp_path).listen(numpy.full(48000, 0.5), "vi", "Dạ")
    assert heard.startswith("16000 0.5") and heard.endswith("vi Dạ False")
    assert words == []
