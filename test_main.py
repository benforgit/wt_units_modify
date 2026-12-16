"""Run from the program directory with python -m unittest -v."""
import codecs
import csv
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main as m


def sheet(*rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_ALL)
    # Deliberately move the ID, English and Chinese columns.
    writer.writerow(["<Chinese>", "<Comments>", "<ID|readonly|noverify>", "<English>", "<French>"])
    for key, zh, en in rows:
        writer.writerow([zh, 'note; "foo"\r\nbar', key, en, "fr\u200b"])
    return codecs.BOM_UTF8 + buf.getvalue().encode("utf-8")


def by_id(data):
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
    return {r[2]: (r[0], r[3]) for r in list(rows)[1:]}


def settings(*, scope="aircraft", mode="full", languages=None, custom=None, aliases=None):
    cfg = dict(scope=scope, name_mode=mode, languages=languages or ["English", "Chinese"])
    return cfg, {"x"}, {"x", "ground"}, aliases or {}, custom or {}


class Tests(unittest.TestCase):
    def setUp(self):
        self.data = sheet(("x_shop", "店", "store"), ("ground_0", "其他", "other"),
                          ("ground_1", "短", "short"), ("ground_2", "略", "tiny"),
                          ("x_2", "远", "far"), ("x_0", '全;"名"\n第2行', "full"),
                          ("x_1", "中", "mid"), ("x_group", "组", "group"))

    def test_shuffled_columns_multiline_and_unrelated_units(self):
        out, r = m.process(self.data, settings())
        a, b = by_id(self.data), by_id(out)
        self.assertTrue(out.startswith(codecs.BOM_UTF8))
        self.assertEqual(list(a), list(b))
        self.assertEqual(r["changed_cells"], 4)
        for k in a:
            self.assertEqual(b[k], a["x_0"] if k in ("x_1", "x_2") else a[k])
        self.assertEqual(out.count(b'note; ""foo""\r\nbar'), len(a))
        self.assertEqual(m.process(out, settings())[0], out)

    def test_full_without_shop_and_missing_row(self):
        src = sheet(("x_0", "全", "full"), ("x_2", "略", "tiny"))
        out, report = m.process(src, settings())
        self.assertEqual(by_id(out)["x_2"], ("全", "full"))
        self.assertEqual(report["missing_fields"]["x"], ["shop", "1"])
        self.assertNotIn("x_1", by_id(out))

    def test_fallbacks_per_language(self):
        src = sheet(("x_0", "\u200b", ""), ("x_shop", "店", ""), ("x_1", "中", "mid"),
                    ("x_2", "远", "far"))
        out, _ = m.process(src, settings())
        self.assertEqual(by_id(out)["x_2"], ("店", "mid"))
        self.assertEqual(by_id(out)["x_0"], ("店", "mid"))

    def test_no_empty_overwrite(self):
        src = sheet(("x_0", "", " "), ("x_1", "", ""), ("x_2", "留", "keep"))
        out, report = m.process(src, settings())
        self.assertEqual(src, out)
        self.assertEqual(len(report["no_source"]), 2)

    def test_alias_preserves_id(self):
        src = sheet(("x_0", "全", "full"), ("X_2", "远", "far"))
        out, _ = m.process(src, settings(aliases={"X_2": "x_2"}))
        self.assertEqual(by_id(out)["X_2"], ("全", "full"))
        self.assertNotIn("x_2", by_id(out))

    def test_bare_and_misspelled_keys(self):
        src = sheet(("x", "短", "tiny"), ("mistyped_1", "中", "mid"), ("x_0", "全", "full"))
        out, report = m.process(src, settings(aliases={"x": "x_2", "mistyped_1": "x_1"}))
        self.assertEqual(by_id(out)["x"], ("全", "full"))
        self.assertEqual(by_id(out)["mistyped_1"], ("全", "full"))
        self.assertEqual(len(report["aliases_used"]), 2)

    def test_missing_alias_anchor(self):
        src = sheet(("X_2", "短", "tiny"), ("x_1", "中", "mid"))
        out, report = m.process(src, settings(aliases={"X_2": "x_2"}))
        self.assertEqual(out, src)
        self.assertIn("X_2", report["aliases_skipped"])

    def test_alias_conflict_after_update(self):
        src = sheet(("x_0", "全", "full"), ("X_2", "留", "keep"), ("x_2", "远", "far"))
        out, report = m.process(src, settings(aliases={"X_2": "x_2"}))
        self.assertEqual(by_id(out)["X_2"], ("留", "keep"))
        self.assertEqual(by_id(out)["x_2"], ("全", "full"))
        self.assertIn("X_2", report["aliases_skipped"])

    def test_override_with_quotes_and_one_language(self):
        custom = {"x": {"Chinese": '自定;"甲"'}}
        out, _ = m.process(self.data, settings(custom=custom, languages=["Chinese"]))
        result = by_id(out)
        for s in "012":
            self.assertEqual(result["x_"+s], ('自定;"甲"', by_id(self.data)["x_"+s][1]))
        self.assertEqual(result["x_shop"], ("店", "store"))

    def test_compact_keeps_zero(self):
        out, _ = m.process(self.data, settings(mode="compact"))
        self.assertEqual(by_id(out)["x_2"], ("店", "store"))
        self.assertEqual(by_id(out)["x_0"], by_id(self.data)["x_0"])

    def test_all_and_new_id(self):
        src = sheet(("x_0", "全", "full"), ("new_0", "其他", "other"), ("new_2", "略", "tiny"))
        out, report = m.process(src, settings())
        self.assertEqual(out, src)
        self.assertEqual(report["new_ids"], ["new"])
        self.assertEqual(by_id(m.process(src, settings(scope="all"))[0])["new_2"], ("其他", "other"))

    def test_reject_invalid_inputs(self):
        for data in [sheet(("x_0", "a", "b"), ("x_0", "a", "c")),
                     self.data + b"short;row\n", self.data + b'"unclosed',
                     self.data.replace(b"<English>", b"<Chinese>")]:
            with self.subTest(data=data[-22:]), self.assertRaises((ValueError, csv.Error)):
                m.process(data, settings())
        for col in ["Comments", "ID", "Unknown"]:
            with self.assertRaises(ValueError):
                m.process(self.data, settings(languages=[col]))

    def test_no_bom_no_final_newline_empty_trailer(self):
        data = b'"<ID>";"<English>";"<Comments>"\nx_0;"a;b";\nx_2;x;'
        out, _ = m.process(data, settings(languages=["English"]))
        self.assertEqual(out, data.replace(b'x_2;x;', b'x_2;"a;b";'))

    def test_tampering(self):
        tab = m.parse(self.data)
        plan, _ = m.make_plan(tab, settings())
        result = m.render(tab, plan)
        for src in [result.replace(b"fr", b"xx"), result.replace(b"x_1", b"z_1"),
                    result.replace(b"full", b"bad"), result.rstrip()]:
            with self.assertRaises(ValueError):
                m.verify(tab, src, plan, settings())

    def test_config_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ["config", "aircraft_ids", "baseline_ids", "aliases", "overrides"]:
                file = name + ".json"
                (directory/file).write_bytes((m.ROOT/file).read_bytes())
            for bad in ['{"x":{"English":" "}}', '{"x":{"Chinese":"a","Chinese":"b"}}']:
                (directory/"overrides.json").write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    m.load_settings(directory)

    def test_input_protected_and_failed_run_preserves_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp)/"a.csv", Path(tmp)/"out.csv"
            src.write_bytes(self.data)
            dest.write_bytes(b"saved")
            for p in [src, dest]:
                with patch.object(sys, "argv", ["main.py", str(src), "-o", str(p)]):
                    with self.assertRaises(ValueError):
                        m.main()
            self.assertEqual(src.read_bytes(), self.data)
            self.assertEqual(dest.read_bytes(), b"saved")


if __name__ == "__main__":
    unittest.main()
