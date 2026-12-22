"""Build the three wordlist folders and README from the Cyrillic sources."""
import argparse
import sys
import time
import unicodedata
from pathlib import Path
from tempfile import NamedTemporaryFile

from catalog import CATEGORIES, FOLDERS, PARENTS, ROOT, SOURCES, TABLES, path_for, variant_values
from checks import SHORT, entry_error

START = "<!-- wordlists:start -->"
END = "<!-- wordlists:end -->"


def read_source(path, key):
    values = set()
    with path.open(encoding="utf-8-sig") as source:
        for index, row in enumerate(source, 1):
            value = " ".join(row.split())
            if not value:
                continue
            if key != "abbreviations":
                value = value.lower()
            value = unicodedata.normalize("NFC", value)
            error = entry_error(key, value)
            if error:
                raise ValueError(f"{path}:{index}: {error}: {value!r}")
            values.add(value)
    if not values:
        raise ValueError(f"{path}: empty source")
    return values


def combine(data):
    """Derive the two Cyrillic aggregates and protect category boundaries."""
    if not data["lemmas"].isdisjoint(data["inflected"]):
        raise ValueError("A base spelling also occurs in the inflected-only list")
    data["validated"] = data["lemmas"] | data["inflected"]
    if not SHORT <= data["validated"]:
        raise ValueError(f"Missing short forms: {sorted(SHORT - data['validated'])}")
    if not data["review"].isdisjoint(data["validated"]):
        raise ValueError("Move verified entries out of review.txt")
    for child, parent in PARENTS.items():
        if not data[child] <= data[parent]:
            missing = min(data[child] - data[parent])
            raise ValueError(f"{child}.txt: {missing!r} missing from {parent}.txt")
    data["all"] = set().union(*data.values())


def table(counts):
    headers = ("Категория<br>Category", *FOLDERS.values())
    lines = [START, "| " + " | ".join(headers) + " |", "|:--|--:|--:|--:|"]
    for key, (bg, en) in CATEGORIES.items():
        title = f"{bg} · {en}"
        cells = []
        for folder in FOLDERS:
            label = f"{counts[folder, key]:,}".replace(",", " ")
            cells.append(f"[{label}]({path_for(key, folder).as_posix()})")
        lines.append("| " + " | ".join([title, *cells]) + " |")
    return "\n".join([*lines, END])


def render_readme(text, counts):
    if text.count(START) != 1 or text.count(END) != 1 or text.index(END) < text.index(START):
        raise ValueError("README.md needs exactly one ordered pair of wordlist markers")
    return text.split(START)[0] + table(counts) + text.split(END)[1]


def snapshot(root):
    paths = [root / path_for(key) for key in SOURCES] + [root / "README.md"]
    return tuple(path.stat().st_mtime_ns if path.exists() else None for path in paths)


def replace_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.close()
            staged.chmod(0o644)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def run(root=ROOT, *, check=False):
    """Validate all inputs before changing anything. Only replace files with new bytes."""
    before = snapshot(root)
    expected = {root / path_for(k, folder) for k in CATEGORIES for folder in FOLDERS}
    extra = set((root / "wordlists").rglob("*.txt")) - expected
    if extra:
        raise ValueError(f"Unknown list {min(extra)}. Check the catalog in scripts/catalog.py.")
    readme = root / "README.md"
    text = readme.read_text(encoding="utf-8")
    data = {key: read_source(root / path_for(key), key) for key in SOURCES}
    combine(data)

    changes = {}
    counts = {}
    for key in CATEGORIES:
        for folder in FOLDERS:
            values = variant_values(data[key], folder) if folder in TABLES else data[key]
            counts[folder, key] = len(values)
            content = ("\n".join(sorted(values)) + "\n").encode("utf-8")
            path = root / path_for(key, folder)
            if not path.exists() or path.read_bytes() != content:
                changes[path] = content
            del values
    updated = render_readme(text, counts)
    if updated != text:
        changes[readme] = updated.encode("utf-8")
    if snapshot(root) != before:
        raise ValueError("An input changed during the build. Run again.")
    if changes and check:
        paths = "\n".join(str(p.relative_to(root)) for p in changes)
        raise ValueError(f"Run make build to refresh:\n{paths}")
    for path, content in changes.items():
        replace_file(path, content)
        print(f"Updated {path.relative_to(root)}")
    return counts


def watch():
    previous = None
    while True:
        current = snapshot(ROOT)
        if current != previous:
            previous = current
            try:
                run()
                previous = snapshot(ROOT)
                print("Watching wordlists/cyrillic/ ...", flush=True)
            except (ValueError, OSError) as exc:
                print(exc, file=sys.stderr)
        time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="fail on drift without writing")
    modes.add_argument("--watch", action="store_true", help="rebuild when a source changes")
    args = parser.parse_args()
    try:
        if args.watch:
            watch()
        else:
            counts = run(check=args.check)
            print(f"OK: {len(counts)} files, {counts['cyrillic', 'all']:,} distinct entries.")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        pass
