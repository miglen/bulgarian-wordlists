"""Validate the structure of each editable Cyrillic category."""
import re
import unicodedata

from catalog import PARENTS
from references import NAME, WORD, name_issue

PATTERNS = {
    "abbreviations": re.compile("[а-ъьюяѝА-ЪЬЮЯЍ]+"),
    "places": re.compile("[а-ъьюяѝ]+(?:(?:-| - | )[а-ъьюяѝ]+)*"),
    "idioms": re.compile("[а-ъьюяѝ-]+(?:,? [а-ъьюяѝ-]+)+"),
    "idiom-tokens": re.compile("[а-ъьюяѝѐ\u0300]+"),
    "neologisms": NAME,
    "obscene": re.compile("[а-ъьюяѝ*4]+"),
    "slang": re.compile("[а-ъьюяѝѐ0-9\u0300!?().'…+-]+"),
}
NAMES = {"names", "surnames"}
SHORT = set("авеиосуяѝ")
REJECT = {"инжинер", "музиакнт", "населениегодина", "шфейцарец", "обурудване",
          "междуконтинеталната", "заболяемоста"}


def entry_error(key, value):
    if not value or value != value.strip() or "  " in value:
        return "empty or extra whitespace"
    if not unicodedata.is_normalized("NFC", value):
        return "expected NFC"
    if key in NAMES or PARENTS.get(key) in NAMES:
        return name_issue(value)
    if not PATTERNS.get(key, WORD).fullmatch(value):
        return "unexpected alphabet, punctuation or structure"
    if key in ("words", "validated", "review", "lemmas", "inflected") or key.startswith("topics/"):
        if (value in REJECT
                or (value.startswith("ь") and len(value) > 1)
                or (len(value) == 2 and value.endswith("ь"))):
            return "flagged or malformed spelling"
        if re.search(r"(.)\1{3}", value) or re.fullmatch(r"(.)\1{2}", value):
            return "flagged or repeated spelling"
    return None
