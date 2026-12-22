"""Measure word coverage using UD Bulgarian-BTB files in CoNLL-U format."""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from references import WORD, normalize, stored


def count_forms(lines):
    counts = Counter()
    for number, line in enumerate(lines, 1):
        if line.startswith("#") or not line.strip():
            continue
        columns = line.rstrip("\r\n").split("\t")
        if len(columns) != 10 or not re.fullmatch(r"\d+(?:[-.]\d+)?", columns[0]):
            raise ValueError(f"Invalid CoNLL-U at line {number}")
        if not columns[0].isdigit() or columns[3] in {"PUNCT", "PROPN", "SYM", "X"}:
            continue
        word = normalize(columns[1])
        if WORD.fullmatch(word):
            counts[word] += 1
    if not counts:
        raise ValueError("No eligible Bulgarian forms in sample")
    return counts


def metrics(counts, vocabulary):
    matched = vocabulary.intersection(counts)
    return {
        "tokens": (sum(counts[w] for w in matched), sum(counts.values())),
        "types": (len(matched), len(counts)),
        "single": (sum(counts[w] for w in matched if len(w) == 1),
                   sum(n for w, n in counts.items() if len(w) == 1)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="+", type=Path)
    parser.add_argument("--min-coverage", type=float, help="minimum validated token percentage")
    args = parser.parse_args()
    if args.min_coverage is not None and not 0 <= args.min_coverage <= 100:
        parser.error("--min-coverage must be a percentage from 0 to 100")
    lists = {k: stored(k) for k in ("words", "validated")}
    failed = False
    for path in args.corpus:
        with path.open(encoding="utf-8-sig") as source:
            counts = count_forms(source)
        print(path.name)
        for key, values in lists.items():
            result = metrics(counts, values)
            fields = [
                f"{label} {hits}/{total} ({100 * hits / total:.2f}%)" if total else f"{label} —"
                for label, (hits, total) in result.items()
            ]
            print("  " + key + " | " + " | ".join(fields))
            if key == "validated" and args.min_coverage is not None:
                hits, total = result["tokens"]
                failed |= 100 * hits / total < args.min_coverage
    if failed:
        sys.exit("Validated coverage below the requested threshold")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
