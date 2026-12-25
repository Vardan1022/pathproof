import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import pathproof as pp


def codes(*paths):
    return [item.code for item in pp.inspect(paths)]


class Rules(unittest.TestCase):
    def test_ordinary_paths(self):
        self.assertEqual(codes("src/A.py", "test/a.py", "a/.env", "LPT10", "CONTEXT"), [])

    def test_case(self):
        self.assertEqual(codes("doc/Readme", "doc/README"), ["collision"])

    def test_unicode(self):
        self.assertEqual(codes("café", "cafe\u0301"), ["collision"])

    def test_deduplicate_parent(self):
        self.assertEqual(codes("SRC/a", "src/b", "SRC/c", "src/d"), ["collision"])

    def test_file_directory(self):
        self.assertEqual(codes("docs", "Docs/logo.svg"), ["file-dir"])

    def test_devices(self):
        for device in ("com1.csv", "aux", "PRN .out", "lpt²", "NUL.a.b", "CONIN$"):
            with self.subTest(device):
                self.assertEqual(codes(device), ["device"])

    def test_trailing(self):
        self.assertEqual(codes("a. /src", "a/test"), ["collision", "ending"])

    def test_characters(self):
        for char in '<>:"\\|?*\t\x01':
            self.assertEqual(codes("a" + char + "b"), ["character"])

    def test_duplicate(self):
        self.assertEqual(codes("aux", "aux"), ["device"])

    def test_deterministic(self):
        items = ["ABC", "abc", "ABC/readme", "nul", "a.", "A"]
        self.assertEqual(pp.inspect(items), pp.inspect(reversed(items)))


class GitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "core.ignoreCase", "false")
        self.git("config", "core.protectNTFS", "false")
        self.blob = self.git("hash-object", "-w", "--stdin").strip()
        self.stage(b"src/main.py", b"README")
        self.base = self.git("write-tree").decode().strip()

    def git(self, *args, data=b""):
        return subprocess.run(["git", *args], cwd=self.root, input=data,
                              stdout=subprocess.PIPE, check=True).stdout

    def stage(self, *names):
        # Only write the index. Even a case-insensitive disk can run these tests.
        data = b"".join(b"100644 " + self.blob + b"\t" + name + b"\0" for name in names)
        self.git("update-index", "-z", "--index-info", data=data)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = pp.main([str(self.root), *args])
        return status, out.getvalue(), err.getvalue()

    def test_index_and_tree(self):
        self.stage(b"readme")
        self.assertEqual(self.run_cli()[0], 1)
        self.assertEqual(self.run_cli("--ref", self.base, "--json"), (0, "[]\n", ""))

    def test_baseline_still_checks_old_names(self):
        self.stage(b"readme")
        tree = self.git("write-tree").decode().strip()
        self.assertEqual(self.run_cli("--base", tree)[0], 0)
        self.stage(b"SRC/other.py")
        status, out, _ = self.run_cli("--base", tree, "--json")
        self.assertEqual(status, 1)
        self.assertEqual([x["paths"] for x in json.loads(out)], [["SRC", "src"]])

    def test_from_subdirectory(self):
        sub = self.root / "src"
        sub.mkdir()
        self.assertEqual(set(pp.read_paths(sub)), {"src/main.py", "README"})

    def test_invalid_ref(self):
        self.assertEqual(self.run_cli("--ref=--help")[0], 2)

    def test_unusual_bytes(self):
        self.stage(b"hello\nworld", b"binary\xff")
        status, out, _ = self.run_cli("--json")
        self.assertEqual(status, 1)
        self.assertEqual([x["code"] for x in json.loads(out)], ["character", "encoding"])
        self.assertIn(r"hello\nworld", self.run_cli()[1])

    def test_untracked(self):
        (self.root / "docs").touch()
        self.assertEqual(self.run_cli()[0], 0)


if __name__ == "__main__":
    unittest.main()
