import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build import END, START, read_source, render_readme, run
from catalog import ALPHABET, CATEGORIES, FOLDERS, PARENTS, SOURCES, SPELLINGS, path_for, variant_values
from checks import entry_error
from references import dictionary, morphology, parse_names, stored
from treebank import count_forms, metrics


class FileTests(unittest.TestCase):
    def test_bad_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "words.txt"
            for contents in ("", "   \n", "а б", "музиакнт", "123", "bета"):
                p.write_bytes(contents.encode())
                with self.subTest(contents=contents), self.assertRaises(ValueError):
                    read_source(p, "words")
            p.write_bytes(b"\xff")
            with self.assertRaises(UnicodeDecodeError):
                read_source(p, "words")

    def test_no_hyphenated_dictionary_entries(self):
        for key in ("words", "lemmas", "inflected", "validated"):
            for value in ("по-добре", "министър-председател", "а б", "123", "думa", "гооооол"):
                with self.subTest(key=key, value=value):
                    self.assertTrue(entry_error(key, value))
        self.assertIsNone(entry_error("names", "иван-асен"))
        self.assertIsNone(entry_error("places", "граф-игнатиево"))

    def test_category_rules(self):
        self.assertIsNone(entry_error("abbreviations", "БАН"))
        self.assertIsNone(entry_error("idioms", "на куково лято"))
        self.assertTrue(entry_error("idioms", "лято"))
        self.assertTrue(entry_error("neologisms", "чат+B1144стая"))
        self.assertTrue(entry_error("names", "инженер"))
        self.assertTrue(entry_error("surnames", "микроелектроника"))

    def test_topic_words_use_dictionary_rules(self):
        for key in CATEGORIES:
            if not key.startswith("topics/"):
                continue
            with self.subTest(key=key):
                self.assertIn(key, PARENTS)
                self.assertIsNone(entry_error(key, "инженер"))
                for bad in ("а б", "по-добре", "вoда", "ьен", "инжинер", "гоооол"):
                    self.assertTrue(entry_error(key, bad))

    def test_actual_names_and_phrases(self):
        for key, example in (("names/female", "мария"), ("surnames/female", "иванова"),
                             ("names/male", "иван"), ("surnames/male", "иванов")):
            self.assertIn(example, stored(key))
        self.assertIn("на куково лято", stored("idioms"))
        self.assertIn("чатстая", stored("neologisms"))

    def test_latin_collisions(self):
        for spelling in SPELLINGS.values():
            self.assertEqual(len(ALPHABET), len(spelling.split()))
        self.assertEqual(variant_values({"бата", "бъта"}, "transliterated"), {"bata"})
        self.assertEqual(variant_values({"щъркел"}, "transliterated"), {"shtarkel"})

    def test_informal_spelling(self):
        self.assertEqual(variant_values({"чаша", "щъркел", "жаба", "яйце"}, "shlyokavitsa"),
                         {"4a6a", "6t1rkel", "jaba", "qice"})
        self.assertEqual(variant_values({"чаша"}, "transliterated"), {"chasha"})

    def test_obscene_expansion(self):
        self.assertTrue({"гадняр", "простачка", "отрепки"} <= stored("obscene"))


class BuilderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.readme = self.root / "README.md"
        self.readme.write_text(f"Intro\n{START}\n{END}\nFooter\n", encoding="utf-8")
        sources = {
            "words": "а в е и о с у я ѝ дом домове чаша бата бъта",
            "lemmas": "а в е и о с у я дом",
            "inflected": "ѝ домове",
            "review": "бата",
            "abbreviations": "БАН бан",
            "names": "иван елена",
            "names/male": "иван",
            "names/female": "елена",
            "surnames": "иванов иванова",
            "surnames/male": "иванов",
            "surnames/female": "иванова",
        }
        for key in SOURCES:
            if key.startswith("topics/"):
                sources[key] = "дом" if PARENTS[key] == "words" else "пример"
            rows = sources.get(key, "пример").split()
            if key == "idioms":
                rows = ["на куково лято"]
            self.put(key, "\n".join(sorted(rows)) + "\n")

    def put(self, key, text, folder="cyrillic"):
        path = self.root / path_for(key, folder)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def lines(self, key, folder="cyrillic"):
        return (self.root / path_for(key, folder)).read_text(encoding="utf-8").splitlines()

    def build(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return run(self.root)

    def test_fresh_build_and_idempotence(self):
        counts = self.build()
        self.assertEqual(len(counts), len(CATEGORIES) * len(FOLDERS))
        self.assertEqual(counts["transliterated", "words"], 12)
        self.assertIn("домове", self.lines("validated"))
        self.assertNotIn("бата", self.lines("validated"))
        self.assertIn("4a6a", self.lines("all", "shlyokavitsa"))
        self.assertEqual(self.lines("abbreviations"), ["БАН", "бан"])
        self.assertEqual(self.lines("abbreviations", "transliterated"), ["ban"])
        readme = self.readme.read_text(encoding="utf-8")
        self.assertTrue(readme.startswith("Intro\n") and readme.endswith("Footer\n"))
        self.assertIn("[12](wordlists/transliterated/words.txt)", readme)
        self.assertIn("Кирилица<br>Cyrillic", readme)
        self.assertIn("Шльокавица<br>Shlyokavitsa", readme)
        self.assertIn("| Думи · Words |", readme)
        self.assertEqual(readme.count(START), 1)
        self.assertEqual(counts, run(self.root, check=True))
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        self.assertEqual(counts, self.build())
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})

    def test_edit_normalization_and_removal(self):
        self.build()
        self.put("slang", "  ШЕГА  \r\nшега\n\nи\u0300")
        self.build()
        self.assertEqual(self.lines("slang"), ["шега", "ѝ"])
        self.assertIn("shega", self.lines("all", "transliterated"))
        self.assertIn("6ega", self.lines("slang", "shlyokavitsa"))
        self.put("slang", "дума\n")
        self.build()
        self.assertNotIn("6ega", self.lines("all", "shlyokavitsa"))
        self.assertIn("дума", self.lines("all"))

    def test_detects_drift_without_writing(self):
        self.build()
        path = self.root / path_for("names", "shlyokavitsa")
        path.unlink()
        self.put("all", "stale", "transliterated")
        self.readme.write_text(f"{START}{END}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "make build"):
            run(self.root, check=True)
        self.assertFalse(path.exists())
        self.assertEqual(self.lines("all", "transliterated"), ["stale"])
        self.build()
        run(self.root, check=True)

    def test_invalid_source_leaves_previous_files_intact(self):
        self.build()
        previous = self.lines("all")
        self.put("slang", "шега")
        self.put("lemmas", "а\nдомове")
        with self.assertRaisesRegex(ValueError, "base spelling"):
            self.build()
        self.assertEqual(previous, self.lines("all"))
        self.assertEqual(self.lines("slang"), ["шега"])
        self.assertEqual(self.lines("slang", "transliterated"), ["primer"])

    def test_category_consistency(self):
        for key, value in [("review", "дом"), ("names/male", "петър"),
                           ("words", "само"), ("inflected", "домове")]:
            original = self.lines(key)
            self.put(key, value)
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.build()
            self.put(key, "\n".join(original))
        self.put("unknown", "дума")
        with self.assertRaisesRegex(ValueError, "Unknown list"):
            self.build()

    def test_topic_membership_and_variants(self):
        self.put("topics/sounds", "ЧАША\nчаша\n")
        self.build()
        self.assertEqual(self.lines("topics/sounds", "transliterated"), ["chasha"])
        self.assertEqual(self.lines("topics/sounds", "shlyokavitsa"), ["4a6a"])
        self.assertNotIn("чаша", self.lines("validated"))
        for key, word, parent in [("topics/sounds", "ехо", "words"),
                                  ("topics/digital", "дом", "neologisms")]:
            original = self.lines(key)
            self.put(key, word)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"missing from {parent}"):
                self.build()
            self.put(key, "\n".join(original))

    def test_readme_drift_and_malformed_markers(self):
        self.build()
        self.readme.write_text(f"{START}{END}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "README.md"):
            run(self.root, check=True)
        self.readme.write_text("No table", encoding="utf-8")
        self.put("slang", "дума")
        with self.assertRaisesRegex(ValueError, "markers"):
            self.build()
        self.assertEqual(self.lines("slang", "transliterated"), ["primer"])

    def test_readme_markers(self):
        for text in ("", END + START, START + START + END):
            with self.assertRaisesRegex(ValueError, "markers"):
                render_readme(text, {})


class ReferenceTests(unittest.TestCase):
    def test_hunspell(self):
        self.assertEqual(dictionary(["4", "Мария", "дума/ab", "аз", "по-малко"]), {"дума", "аз"})
        for rows in ([], ["дума"], ["10", "само"]):
            with self.assertRaises(ValueError):
                dictionary(rows)

    def test_name_labels_and_unsupported_source(self):
        data = {"firstNamesMale": ["Иван", " Иван ", "инженер"],
                "familyNamesMale": ["Иванов"], "firstNamesFemale": ["Иванова"],
                "familyNamesFemale": ["Мария", "Ана (женско)"]}
        html = "\n".join(f"const {key} = {json.dumps(value)};" for key, value in data.items())
        groups, rejected = parse_names(html)
        self.assertEqual(groups["names/female"], {"мария", "ана"})
        self.assertEqual(groups["surnames/female"], {"иванова"})
        self.assertEqual(groups["names/male"], {"иван"})
        self.assertEqual(len(rejected), 1)
        with self.assertRaises(ValueError):
            parse_names(html.replace("familyNamesFemale", "other"))
        with self.assertRaises(ValueError):
            parse_names("const firstNamesMale = execute();")

    def test_only_local_forms_from_recognized_table(self):
        row = "INSERT INTO `derivative_form` VALUES (1,'котка',NULL,NULL,'ктк','ед.',1,1),(2,'котки',NULL,NULL,NULL,NULL,0,1),(3,'вода',NULL,NULL,NULL,NULL,1,1);"
        with self.assertRaises(ValueError):
            morphology([row.replace("derivative_form", "other")], {"котка", "котки"})
        self.assertEqual(morphology([row], {"котка", "котки"}), ({"котка"}, {"котки"}))

    def test_treebank_uses_forms_without_splitting_hyphens(self):
        rows = [("1", "И", "CCONJ"), ("2", "и", "CCONJ"), ("3", "Иван", "PROPN"),
                ("4-5", "аз", "PRON"), ("4.1", "тя", "PRON"), ("6", "по-добре", "ADV"),
                ("7", "котки", "NOUN"), ("8", "123", "NUM"), ("9", "и\u0300", "PRON")]
        text = "# test\n\n" + "".join(
            f"{i}\t{word}\tлема\t{tag}\t_\t_\t0\troot\t_\t_\n" for i, word, tag in rows)
        counts = count_forms(io.StringIO(text))
        self.assertEqual(counts, {"и": 2, "котки": 1, "ѝ": 1})
        result = metrics(counts, {"и", "ѝ"})
        self.assertEqual(result["tokens"], (3, 4))
        self.assertEqual(result["types"], (2, 3))
        self.assertEqual(result["single"], (3, 3))
        for invalid in ("# empty\n", "1\tформа"):
            with self.assertRaises(ValueError):
                count_forms(io.StringIO(invalid))


if __name__ == "__main__":
    unittest.main()
