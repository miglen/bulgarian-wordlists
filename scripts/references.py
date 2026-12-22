"""Read-only adapters for optional linguistic references. No network or SQL execution."""
import argparse
import gzip
import json
import re
import unicodedata
import zipfile
from pathlib import Path

from catalog import ROOT, path_for

WORD = re.compile(r"[а-ъьюяѝ]+")
NAME = re.compile(r"[а-ъьюяѝ]+(?:[ -][а-ъьюяѝ]+)*")
# The two female name arrays have reversed labels. Check each sample name
# before assigning entries to a category.
ARRAYS = {
    "firstNamesMale": ("names/male", "иван"),
    "familyNamesMale": ("surnames/male", "иванов"),
    "familyNamesFemale": ("names/female", "мария"),
    "firstNamesFemale": ("surnames/female", "иванова"),
}
EXCLUDE_NAMES = set("""
агро еад егн инженер химични микроелектроника управление община лекар районен народно
агенция директор дружество електроника инспектор кооперация отдел регионална сдружение спортна стопанство физика център
адвокат академик архитект бизнес бригадир дирекция експерт икономист магазин механик
началник професор работник склад специалист съд учител химик читалище шофьор
национална организация отделение технически търговска
""".split()) | {"манчестър юнайтед"}
LOOKALIKES = str.maketrans("aekoty", "аекоту")


def normalize(value):
    return unicodedata.normalize("NFC", " ".join(value.split())).lower()


def name_issue(name):
    if not NAME.fullmatch(name):
        return "правопис или азбука"
    if re.search(r"(.)\1\1", name):
        return "повторена буква"
    if name in EXCLUDE_NAMES:
        return "вероятно грешна категория"


def parse_names(html):
    """Read JSON arrays only, never evaluate the website's JavaScript."""
    result = {}
    rejected = set()
    for variable, (category, sentinel) in ARRAYS.items():
        matches = list(re.finditer(r"\bconst\s+" + variable + r"\s*=\s*", html))
        if len(matches) != 1:
            raise ValueError(f"Expected one array named {variable}")
        rows, _ = json.JSONDecoder().raw_decode(html, matches[0].end())
        if not isinstance(rows, list) or not all(isinstance(s, str) for s in rows):
            raise ValueError(f"Expected strings in {variable}")
        values = set()
        for row in rows:
            name = normalize(re.sub(r"\s*\([^()]*\)$", "", row)).translate(LOOKALIKES)
            for part in name.split("/"):
                issue = name_issue(part)
                if issue:
                    rejected.add((variable, row, issue))
                else:
                    values.add(part)
        if sentinel not in values:
            raise ValueError(f"Recheck array labels in {variable}, missing {sentinel}")
        result[category] = values
    return result, rejected


def dictionary(lines):
    """Accept the Bulgarian Hunspell .dic format, excluding proper names and flags."""
    rows = iter(lines)
    header = next(rows, "").strip().lstrip("\ufeff")
    if not header.isdecimal():
        raise ValueError("Missing .dic entry count")
    result = set()
    count = 0
    for line in rows:
        if not line.strip():
            continue
        count += 1
        word = line.split()[0].split("/", 1)[0]
        if WORD.fullmatch(word):
            result.add(word)
    if count != int(header):
        raise ValueError(f"Expected {header} entries, read {count}")
    return result


# Read only name and is_infinitive from Речко derivative_form rows.
DERIVATIVE = re.compile(
    r"\(\d+,'([а-ъьюяѝ-]+)',(?:(?:'[^']*'|NULL),){4}([01]),"
)


def morphology(lines, vocabulary):
    basic, inflected = set(), set()
    for line in lines:
        if not line.startswith("INSERT INTO `derivative_form` VALUES "):
            continue
        for match in DERIVATIVE.finditer(line):
            word, is_base = match.groups()
            if word in vocabulary and WORD.fullmatch(word):
                (basic if is_base == "1" else inflected).add(word)
    if not basic or not inflected:
        raise ValueError("No matching base/inflected forms in derivative_form")
    return basic, inflected


def settlements(archive):
    with zipfile.ZipFile(archive) as source:
        rows = json.loads(source.read("ek_atte.json"))
    names = {normalize(row["name"]) for row in rows if row.get("ekatte") and row.get("name")}
    if not names:
        raise ValueError("Empty EKATTE register")
    return names


def stored(key):
    return set((ROOT / path_for(key)).read_text(encoding="utf-8").splitlines())


def compare(label, reference, current):
    print(f"{label}: {len(reference)} reference, {len(current)} in list, "
          f"{len(reference & current)} shared, {len(reference - current)} reference only, "
          f"{len(current - reference)} list only")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--names", type=Path, help="bulgarian-names index.html")
    parser.add_argument("--dic", type=Path, help="Bulgarian.dic")
    parser.add_argument("--rechko", type=Path, help="db-rechko.sql.gz")
    parser.add_argument("--ekatte", type=Path, help="NSI JSON archive")
    args = parser.parse_args()
    if not any(vars(args).values()):
        parser.error("Provide at least one reference file")
    if args.names:
        groups, rejected = parse_names(args.names.read_text(encoding="utf-8"))
        for key, names in groups.items():
            compare(key, names, stored(key))
        print(f"Flagged upstream name rows: {len(rejected)}")
    if args.ekatte:
        compare("EKATTE", settlements(args.ekatte), stored("places"))
    if args.dic:
        with args.dic.open(encoding="utf-8") as source:
            compare("Hunspell", dictionary(source), stored("lemmas"))
    if args.rechko:
        vocabulary = stored("words")
        with gzip.open(args.rechko, "rt", encoding="utf-8") as source:
            basic, inflected = morphology(source, vocabulary)
        lemmas = stored("lemmas")
        compare("Речко, base", basic, lemmas)
        compare("Речко, inflected only", inflected - lemmas, stored("inflected") - {"ѝ"})


if __name__ == "__main__":
    main()
