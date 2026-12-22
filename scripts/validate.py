"""Check the wordlists without writing files, or look up a Bulgarian entry."""
import argparse
import sys

from build import run, table
from catalog import CATEGORIES
from references import normalize, stored


def lookup(words):
    queries = [(word, normalize(word)) for word in words]
    results = [[] for _ in queries]
    for key, (title, _) in CATEGORIES.items():
        if key == "all":
            continue
        values = stored(key)
        for i, (raw, lower) in enumerate(queries):
            value = raw.strip() if key == "abbreviations" else lower
            if value in values:
                results[i].append(title.removeprefix("↳ "))
    for (raw, _), matches in zip(queries, results):
        print(f"{raw} → {', '.join(matches) or 'няма съвпадение'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--stats", action="store_true", help="print the README table")
    modes.add_argument("--lookup", nargs="+", help="show matching categories")
    args = parser.parse_args()
    if args.lookup:
        lookup(args.lookup)
        return
    counts = run(check=True)
    if args.stats:
        print(table(counts))
    else:
        print(f"OK: {len(counts)} files, {counts['cyrillic', 'all']:,} distinct entries.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
