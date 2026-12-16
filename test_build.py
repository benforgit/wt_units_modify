import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import build
import main
import version_diff
from test_main import sheet, settings


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.old = sheet(("x_0", "旧", "old"), ("x_1", "短", "short"),
                         ("old_0", "去", "gone"))
        self.new = sheet(("x_1", "短", "short"), ("new_0", "新", "add"),
                         ("x_0", "新", "old"), ("x_2", "远", "far"))

    def test_diff_uses_original_values_and_keys(self):
        d = version_diff.compare(self.new, self.old, settings(), base="old")
        self.assertEqual([x["id"] for x in d["removed_groups"]], ["old"])
        self.assertEqual([x["id"] for x in d["added_groups"]], ["new"])
        self.assertEqual(d["added_keys"], ["new_0", "x_2"])
        self.assertEqual(d["removed_keys"], ["old_0"])
        self.assertEqual(d["summary"]["changed_cells"], 1)
        self.assertEqual(d["summary"]["changed_aircraft_names"], 1)
        self.assertEqual(d["changed_cells"][0]["before"], "旧")
        self.assertEqual(d["changed_cells"][0]["after"], "新")

    def test_column_reorder_and_added_language(self):
        prev = b'<ID>;<English>;<Chinese>;<French>\nx_0;A;B;C\nx_1;D;E;F\n'
        src = b'<English>;<Chinese>;<ID>;<German>\nD;E;x_1;G\nA;B;x_0;H\n'
        d = version_diff.compare(src, prev, settings())
        self.assertEqual(d["changed_cells"], [])
        self.assertEqual(d["added_columns"], ["<German>"])
        self.assertEqual(d["removed_columns"], ["<French>"])

    def test_new_snapshot_and_unreadable_prior(self):
        for old, status in [(None,"no_baseline"), (b"bad CSV","invalid_baseline")]:
            files = build.build(self.new, old, settings(), target="cur", base=None, reason=None)
            data = json.loads(files["version-diff.json"])
            self.assertEqual(data["status"], status)
            self.assertNotIn("added_groups", data)
            self.assertTrue(json.loads(files["units.report.json"])["verified"])

    def test_cell_escaping(self):
        raw = '<script>foo|bar\r\n@name'
        safe = version_diff.safe(raw)
        self.assertNotIn("<script>", safe)
        self.assertNotIn("\n", safe)
        self.assertIn("\\|", safe)

    def test_alias_repair_is_not_a_new_unit(self):
        old = sheet(("x_0", "甲", "a"), ("X_2", "乙", "b"))
        new = sheet(("x_0", "甲", "a"), ("x_2", "乙", "b"))
        d = version_diff.compare(new, old, settings(aliases={"X_2": "x_2"}))
        self.assertFalse(d["added_groups"] or d["removed_groups"])
        self.assertEqual(d["added_keys"], ["x_2"])

    def test_invalid_current_aborts(self):
        with self.assertRaises(ValueError):
            build.build(b"bad", self.old, settings(), target="new", base="old", reason=None)

    def test_packaging(self):
        def generate():
            return build.build(self.new, self.old, settings(), target="new", base="old", reason=None)
        files = generate()
        self.assertEqual(files, generate())
        self.assertEqual(files["units.csv"], main.process(self.new, settings())[0])
        with zipfile.ZipFile(io.BytesIO(files["units.zip"])) as z:
            self.assertEqual(z.namelist(), ["units.csv"])
            self.assertEqual(z.read("units.csv"), files["units.csv"])
        for record in files["SHA256SUMS.txt"].decode().splitlines():
            digest, name = record.split("  ")
            self.assertEqual(digest, hashlib.sha256(files[name]).hexdigest())


@unittest.skipUnless(shutil.which("git"), "Git required for history tests")
class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root/"units.csv"
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "WT test")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgSign", "false")
        self.initial = self.commit(b"A")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def commit(self, content):
        self.source.write_bytes(content)
        self.git("add", "units.csv")
        self.git("commit", "-q", "-m", "source update")
        return self.git("rev-parse", "HEAD")

    def test_first_version(self):
        self.assertIsNone(build.previous_version(self.root, b"A", "0"*40)[0])

    def test_previous_distinct_version_survives_code_commits(self):
        self.commit(b"B")
        self.git("commit", "--allow-empty", "-q", "-m", "update config")
        self.assertEqual(build.previous_version(self.root, b"B")[0], b"A")

    def test_batch_push_uses_before(self):
        self.commit(b"B")
        self.commit(b"C")
        self.assertEqual(build.previous_version(self.root, b"C", self.initial)[0], b"A")
        self.assertEqual(build.previous_version(self.root, b"C")[0], b"B")

    def test_working_tree(self):
        self.assertEqual(build.previous_version(self.root, b"local")[0], b"A")

    def test_force_push_missing_commit(self):
        self.commit(b"B")
        self.assertEqual(build.previous_version(self.root, b"B", "f"*40)[0], b"A")


if __name__ == "__main__":
    unittest.main()
