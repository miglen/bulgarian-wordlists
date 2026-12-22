"""Public paths and bilingual labels for the three representations."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = {
    "cyrillic": "Кирилица<br>Cyrillic",
    "transliterated": "Транслитерирани<br>Transliterated",
    "shlyokavitsa": "Шльокавица<br>Shlyokavitsa",
}
CATEGORIES = {
    "all": ("**Всички категории**", "**All categories**"),
    "words": ("Думи", "Words"),
    "topics/diminutives": ("↳ Умалителни", "Diminutives"),
    "topics/sounds": ("↳ Звуци и звукоподражания", "Sounds and imitative words"),
    "topics/archaic-and-regional": ("↳ Архаизми и диалектизми", "Archaic and regional words"),
    "topics/medicine": ("↳ Медицина и невронауки", "Medicine and neuroscience"),
    "topics/literary-studies": ("↳ Литературознание", "Literary studies"),
    "validated": ("Проверени думи и словоформи", "Validated words and forms"),
    "lemmas": ("Основни форми", "Headwords"),
    "inflected": ("Изменени форми", "Inflected forms"),
    "review": ("За проверка", "Pending review"),
    "names": ("Лични имена", "Given names"),
    "names/male": ("↳ Мъжки лични имена", "Male given names"),
    "names/female": ("↳ Женски лични имена", "Female given names"),
    "surnames": ("Фамилни имена", "Surnames"),
    "surnames/male": ("↳ Мъжки фамилии", "Male surnames"),
    "surnames/female": ("↳ Женски фамилии", "Female surnames"),
    "places": ("Населени места", "Populated places"),
    "idioms": ("Фразеологизми и устойчиви изрази", "Idioms and fixed expressions"),
    "idiom-tokens": ("Думи от фразеологизми", "Words from idioms"),
    "slang": ("Жаргон", "Slang"),
    "neologisms": ("Неологизми", "Neologisms"),
    "topics/digital": ("↳ Дигитална лексика", "Digital vocabulary"),
    "abbreviations": ("Съкращения и абревиатури", "Abbreviations and acronyms"),
    "obscene": ("Вулгарни думи и обиди", "Profanity and insults"),
}
PARENTS = {
    "validated": "words",
    "review": "words",
    "names/male": "names",
    "names/female": "names",
    "surnames/male": "surnames",
    "surnames/female": "surnames",
    "topics/diminutives": "words",
    "topics/sounds": "words",
    "topics/archaic-and-regional": "words",
    "topics/medicine": "words",
    "topics/literary-studies": "words",
    "topics/digital": "neologisms",
}
SOURCES = tuple(k for k in CATEGORIES if k not in {"validated", "all"})

# One spelling per letter, following the conventions of this collection.
ALPHABET = "абвгдежзийклмнопрстуфхцчшщъьюяѝѐ"
SPELLINGS = {
    "transliterated": "a b v g d e zh z i y k l m n o p r s t u f h ts ch sh sht a y yu ya i e",
    "shlyokavitsa": "a b v g d e j z i i k l m n o p r s t u f h c 4 6 6t 1 i iu q i e",
}
TABLES = {
    folder: str.maketrans(dict(zip(ALPHABET, text.split(), strict=True)) | {"\u0300": "", "…": "..."})
    for folder, text in SPELLINGS.items()
}


def path_for(key, folder="cyrillic"):
    return Path("wordlists") / folder / (key + ".txt")


def variant_values(values, folder):
    table = TABLES[folder]
    return {word.lower().translate(table) for word in values}
