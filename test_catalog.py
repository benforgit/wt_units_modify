"""Automated catalog tests. All fixtures are local and the tests use no network."""
import hashlib
import io
import json
import unittest
from unittest.mock import Mock

import build
import catalog
from test_main import sheet, settings, by_id

NONE = (set(), set(), set())
EMPTY = catalog.Snapshot({}, {"status": "fallback"})


def snapshot(**types):
    return catalog.Snapshot(types, {"status": "ok"})


def csv_for(*groups):
    return sheet(*[(k+"_"+s, k+zh, k+en) for k in groups
                   for s, zh, en in [("0","全","full"), ("1","中","mid"), ("2","远","far")]])


class CatalogTest(unittest.TestCase):
    def test_normal_and_exclusions(self):
        data = {"type": "aircraft", "hangar_place": "aircraft", "tags": {"air": True}}
        for place in ["aircraft", "hydroplane", "heavy_aircraft"]:
            self.assertEqual(catalog.classify("unit", dict(data, hangar_place=place)), "air")
        for kind in ("helicopter", "ship", "tank", "human"):
            self.assertEqual(catalog.classify("unit", dict(data, type=kind)), "other")
        for key in ("uav_quadcopter", "ucav_something", "unit_drone", "zeppelin"):
            self.assertEqual(catalog.classify(key, data), "other")
        for flag in ("type_strike_ucav", "type_drone", "type_helicopter"):
            self.assertEqual(catalog.classify("unit", dict(data, tags={"air": True, flag: True})), "other")
        self.assertIsNone(catalog.classify("unknown", {"type": "aircraft"}))
        self.assertIsNone(catalog.classify("x", dict(data, hangar_place="future")))

    def test_new_aircraft_changes_same_build(self):
        files = build.build(csv_for("x", "ground", "new", "future", "other"), csv_for("x","ground"),
                            settings(), target="a", base="b", reason=None,
                            sync=(NONE, snapshot(new="air", other="other")))
        data = by_id(files["units.csv"])
        self.assertEqual(data["new_2"], data["new_0"])
        self.assertEqual(data["future_2"][1], "futurefar")
        self.assertEqual(data["other_2"][1], "otherfar")
        self.assertEqual(json.loads(files["aircraft_ids.json"]), ["new","x"])
        self.assertEqual(json.loads(files["pending_ids.json"]), ["future"])
        self.assertEqual(json.loads(files["baseline_ids.json"]), ["future","ground","new","other","x"])
        self.assertEqual(json.loads(files["version-diff.json"])["summary"]["added_aircraft"],1)
        for rec in files["SHA256SUMS.txt"].decode().splitlines():
            sha, key = rec.split("  ")
            self.assertEqual(sha,hashlib.sha256(files[key]).hexdigest())

    def test_outage_daily_retry_and_recovery(self):
        source = csv_for("x", "ground", "next")
        old, first = catalog.update(source, settings(), NONE, EMPTY)
        self.assertEqual(first["pending"], ["next"])
        self.assertEqual(old[1], {"x"})
        retry = (set(), set(), {"next"})
        same, second = catalog.update(source, old, retry, EMPTY)
        self.assertFalse(second["changed"])
        self.assertEqual(second["pending"], ["next"])
        updated, third = catalog.update(source, same, retry, snapshot(next="air"))
        self.assertEqual(updated[1], {"x","next"})
        self.assertEqual(third["resolved"], ["next"])
        self.assertEqual(third["pending"], [])
        _, fourth = catalog.update(source, updated, NONE, snapshot(next="air"))
        self.assertFalse(fourth["changed"])

    def test_exact_id_only(self):
        cfg, report = catalog.update(csv_for("x","ground","plane-A"),settings(),NONE,snapshot(plane_a="air"))
        self.assertEqual(report["pending"], ["plane-A"])
        self.assertNotIn("plane-A",cfg[1])

    def test_unlisted_unit_does_not_block_catalog(self):
        cfg, r = catalog.update(csv_for("x", "ground", "new"),settings(),NONE,snapshot(new="other"))
        self.assertIn("new", cfg[2])
        self.assertNotIn("new", cfg[1])
        self.assertFalse(r["pending"])

    def test_explicit_exceptions(self):
        cfg, r = catalog.update(csv_for("x", "ground", "extra", "exclude"), settings(),
                                ({"extra"},{"exclude"},set()),snapshot(exclude="air"))
        self.assertEqual(cfg[1], {"extra","x"})
        self.assertEqual(r["pending"], [])

    def test_removals_and_previous_aircraft_label(self):
        ids = [f"p{n}" for n in range(12)]
        config = (settings()[0], set(ids), set(ids), {}, {})
        files = build.build(csv_for(*ids[1:]),csv_for(*ids),config, target="a",
                            base="b", reason=None, sync=(NONE,EMPTY))
        self.assertEqual(json.loads(files["version-diff.json"])["summary"]["removed_aircraft"],1)
        self.assertNotIn("p0",json.loads(files["baseline_ids.json"]))
        self.assertNotIn("p0",json.loads(files["aircraft_ids.json"]))

    def test_incomplete_input_fails_closed(self):
        with self.assertRaises(ValueError):
            catalog.update(csv_for("x"),settings(),NONE,EMPTY)
        with self.assertRaises(ValueError):
            catalog.update(csv_for("x","ground"),settings(),NONE,snapshot(x="other"))

    def test_bad_source_retries_and_falls_back(self):
        sleep = Mock()
        opener = Mock(side_effect=TimeoutError)
        self.assertEqual(catalog.get_snapshot(opener=opener,sleep=sleep).details["status"],"fallback")
        self.assertEqual(opener.call_count,3)
        self.assertEqual(sleep.call_count,2)
        for bad in (b'<html>', b'{}', b'{"x":1,"x":2}'):
            with self.assertRaises(ValueError):
                catalog.parse_tags(bad,"test")

    def test_public_source_success(self):
        fixture = {f"p{n}":{"type":"aircraft","hangar_place":"aircraft","tags":{"air":True}}
                   for n in range(1000)}
        fixture.update({f"v{n}":{"type":"tank"} for n in range(1000)})
        raw = json.dumps(fixture).encode()
        stream = io.BytesIO(raw)
        stream.geturl = lambda: catalog.URL
        opener = Mock(return_value=stream)
        result = catalog.get_snapshot(opener=opener)
        self.assertEqual(result.types["p0"], "air")
        self.assertEqual(result.types["v1"], "other")
        self.assertEqual(result.details["sha256"],hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    unittest.main()
