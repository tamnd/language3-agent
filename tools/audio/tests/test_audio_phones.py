import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from l3audio import phones


def say(text, language, **options):
    return phones.ipa(phones.read(text, language, **options))


CASES = {
    "la": {
        "malum": "ˈmalʊm",
        "mālum": "ˈmaːlʊm",
        "liber": "ˈlɪbɛr",
        "līber": "ˈliːbɛr",
        "venit": "ˈwɛnɪt",
        "vēnit": "ˈweːnɪt",
        "populus": "ˈpɔpʊlʊs",
        "pōpulus": "ˈpoːpʊlʊs",
        "ager": "ˈaɡɛr",
        "agger": "ˈaɡːɛr",
        "amīcus": "aˈmiːkʊs",
        "medicus": "ˈmɛdɪkʊs",
        "habēre": "haˈbeːrɛ",
        "legere": "ˈlɛɡɛrɛ",
        "aequus": "ˈaɪkwʊs",
        "equus": "ˈɛkwʊs",
        "quī": "ˈkwiː",
        "cui": "ˈkʊɪ",
        "ei": "ˈɛɪ",
        "vīs": "ˈwiːs",
        "bis": "ˈbɪs",
        "bōs": "ˈboːs",
        "vīnum": "ˈwiːnʊm",
        "quaesō": "ˈkwaɪsoː",
        "cōnstat": "ˈkoːnstat",
        "ignōsce": "ɪŋˈnoːskɛ",
        "assibus": "ˈasːɪbʊs",
        "pecūnia": "pɛˈkuːnɪa",
        "accipiō": "aˈkːɪpɪoː",
        "quattuor": "ˈkwatːʊɔr",
        "heus": "ˈhɛʊs",
        "frīgidam": "ˈfriːɡɪdam",
        "cāseō": "ˈkaːsɛoː",
        "duōbus": "dʊˈoːbʊs",
        "grātiās": "ˈɡraːtɪaːs",
        "Syra": "ˈsyra",
        "tenebrae": "ˈtɛnɛbraɪ",
        "iam": "ˈjam",
        "lingua": "ˈlɪŋɡwa",
        "philosophia": "pʰɪlɔˈsɔpʰɪa",
        "et": "ɛt",
        "puella": "pʊˈɛlːa",
        "aqua": "ˈakwa",
        "relinquō": "rɛˈlɪŋkwoː",
    },
    "eo": {
        "celo": "ˈtselo",
        "ĉelo": "ˈtʃelo",
        "sako": "ˈsako",
        "ŝako": "ˈʃako",
        "ago": "ˈaɡo",
        "aĝo": "ˈadʒo",
        "juro": "ˈjuro",
        "ĵuro": "ˈʒuro",
        "horo": "ˈhoro",
        "ĥoro": "ˈxoro",
        "roso": "ˈroso",
        "rozo": "ˈrozo",
        "kafo": "ˈkafo",
        "kafejo": "kaˈfejo",
        "ankaŭ": "ˈankaw",
        "eŭro": "ˈewro",
        "mi": "ˈmi",
        "la": "la",
        "familio": "famiˈlio",
        "bonan": "ˈbonan",
        "dankon": "ˈdankon",
        "kvar": "ˈkvar",
        "akvo": "ˈakvo",
        "tio": "ˈtio",
        "kaj": "kaj",
        "domoj": "ˈdomoj",
        "scias": "ˈstsias",
        "laktokafo": "laktoˈkafo",
        "Esperanto": "espeˈranto",
    },
    "sjn": {
        "nin": "ˈnin",
        "nín": "ˈniːn",
        "têw": "ˈtɛːu",
        "naw": "ˈnau",
        "Uuuuuuu": "ˈwuːuː",
        "calad": "ˈkalad",
        "galad": "ˈɡalad",
        "cûr": "ˈkuːr",
        "chûr": "ˈxuːr",
        "enedh": "ˈɛnɛð",
        "eneth": "ˈɛnɛθ",
        "cŷr": "ˈkyːr",
        "cîr": "ˈkiːr",
        "dorn": "ˈdɔrn",
        "daer": "ˈdaɛr",
        "aníra": "aˈniːra",
        "aglareb": "ˈaɡlarɛb",
        "periannath": "pɛriˈanːaθ",
        "pelargir": "pɛˈlarɡir",
        "nef": "ˈnɛv",
        "iaur": "ˈjaur",
        "lhûn": "ˈɬuːn",
        "mellon": "ˈmɛlːɔn",
        "ammen": "ˈamːɛn",
        "annin": "ˈanːin",
        "Fingolfin": "fiŋˈɡɔlfin",
        "i": "i",
        "rhûn": "ˈr̥uːn",
        "edhellen": "ɛˈðɛlːɛn",
        "Celebrimbor": "kɛlɛˈbrimbɔr",
        "Ecthelion": "ɛkˈθɛliɔn",
    },
}


class Phones(unittest.TestCase):
    def test_words(self):
        for language, words in CASES.items():
            for text, want in words.items():
                with self.subTest(language=language, text=text):
                    self.assertEqual(say(text, language), want)

    def test_marks(self):
        self.assertEqual(say("Dā mihi vīnum, quaesō.", "la"), "ˈdaː ˈmɪhɪ ˈwiːnʊm, ˈkwaɪsoː.")
        self.assertEqual(say("vīnum", "la", final_m="nasal"), "ˈwiːnũː")

    def test_from_ipa(self):
        words = phones.from_ipa("ˈdaː ˈmɪhɪ ˈwiːnʊm, ˈkwaɪ̯soː.", "Dā mihi vīnum, quaesō.")
        self.assertEqual(phones.ipa(words), "ˈdaː ˈmɪhɪ ˈwiːnʊm, ˈkwaɪsoː.")
        self.assertEqual([w.text for w in words], ["Dā", "mihi", "vīnum", "quaesō"])
        self.assertTrue(words[3].phones[3].glide)

    def test_every_letter_has_a_sound(self):
        letters = {
            "la": "abcdefghiklmnopqrstuvxyzāēīōūȳ",
            "eo": "abcĉdefgĝhĥijĵklmnoprsŝtuŭvz",
            "sjn": "aáâbcdeéêfghiíîlmnoóôprstuúûvwyýŷ",
        }
        for language, chars in letters.items():
            for c in chars:
                if (language, c) == ("la", "q"):
                    continue
                with self.subTest(language=language, letter=c):
                    self.assertTrue(phones.RULES[language](c))


if __name__ == "__main__":
    unittest.main()
