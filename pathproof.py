"""Check Git paths for problems on case-insensitive and Windows filesystems."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import asdict, dataclass
from typing import Iterable, Tuple


@dataclass(frozen=True, order=True)
class Finding:
    code: str
    paths: Tuple[str, ...]
    hint: str


DEVICE = re.compile(r"(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.I)
FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def portable_key(name: str) -> str:
    return unicodedata.normalize("NFC", name.casefold()).rstrip(" .")


def inspect(paths: Iterable[str]):
    """Compare each directory entry once, even in a large subtree."""
    groups = {}
    seen = set()
    findings = set()
    for path in paths:
        parts = path.split("/")
        parent = key_parent = ""
        for index, name in enumerate(parts):
            prefix = parent + name
            parent = prefix + "/"
            directory = index < len(parts) - 1
            key = key_parent + portable_key(name)
            key_parent = key + "/"
            if (prefix, directory) in seen:
                continue
            seen.add((prefix, directory))
            groups.setdefault(key, set()).add((prefix, directory))
            if DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" ")):
                findings.add(Finding("device", (prefix,), "Rename the Windows device name."))
            if name.endswith((" ", ".")):
                findings.add(Finding("ending", (prefix,), "Remove trailing spaces or periods."))
            if FORBIDDEN.search(name):
                findings.add(Finding("character", (prefix,), "Replace Windows-incompatible characters."))
            if any(0xDC80 <= ord(c) <= 0xDCFF for c in name):
                findings.add(Finding("encoding", (prefix,), "Rename using valid UTF-8."))
    for entries in groups.values():
        if len(entries) < 2:
            continue
        names = tuple(sorted({name for name, _ in entries}))
        if len({directory for _, directory in entries}) > 1:
            findings.add(Finding("file-dir", names, "Separate the file and directory names."))
        elif len(names) > 1:
            findings.add(Finding("collision", names, "Use one spelling or distinct names."))
    return sorted(findings)


def git(root, *args):
    result = subprocess.run(["git", "-C", root, *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "Git failed")
    return result.stdout


def read_paths(root, ref=None):
    if ref is None:
        data = git(root, "ls-files", "--cached", "--full-name", "-z", "--", ":/")
    else:
        tree = git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{tree}")
        data = git(root, "ls-tree", "-rz", "--name-only", "--full-tree", tree.strip().decode("ascii"))
    return (p.decode("utf-8", "surrogateescape") for p in data.split(b"\0") if p)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".", help="path to any directory in a Git repo")
    parser.add_argument("--ref", help="scan this Git tree instead of the index")
    parser.add_argument("--base", help="ignore identical findings present in this revision")
    parser.add_argument("--json", action="store_true", help="emit a JSON array")
    args = parser.parse_args(argv)
    try:
        paths = set(read_paths(args.repo, args.ref))
        results = inspect(paths)
        if args.base is not None:
            baseline = set(inspect(read_paths(args.repo, args.base)))
            results = [item for item in results if item not in baseline]
    except (OSError, ValueError) as error:
        print("pathproof:", ascii(str(error)), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([asdict(item) for item in results], indent=2))
    else:
        for item in results:
            names = " <> ".join(map(ascii, item.paths))
            print(f"[{item.code}] {names}  {item.hint}")
        print(f"{len(paths)} tracked paths, {len(results)} findings")
    return int(bool(results))


if __name__ == "__main__":
    sys.exit(main())
