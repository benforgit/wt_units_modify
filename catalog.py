"""Classify exact War Thunder localization IDs. No remote code or credentials."""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import main

URL = ("https://raw.githubusercontent.com/gszabi99/War-Thunder-Datamine/"
       "master/char.vromfs.bin_u/config/unittags.blkx")
LIMIT = 20 * 1024 * 1024
SPECIAL = re.compile(r"(?:^|[_/-])(?:uav|ucav|drone|quadcopter|helicopter|airship|zeppelin)(?:$|[_/-])", re.I)
EXCLUDED = ("drone", "uav", "ucav", "helicopter", "airship", "quadcopter", "rotorcraft")
GAME_PLACES = {"aircraft", "heavy_aircraft", "hydroplane"}


@dataclass
class Snapshot:
    types: dict
    details: dict


def classify(key, entry):
    """'air', 'other' or None (unknown). Never infer a positive match from a prefix."""
    if SPECIAL.search(key):
        return "other"
    if not isinstance(entry, dict):
        return None
    kind = entry.get("type")
    if kind in ("helicopter", "tank", "ship", "human", "drone", "airship", "uav", "ucav"):
        return "other"
    if kind != "aircraft":
        return None
    tags = entry.get("tags")
    if not isinstance(tags, dict):
        return None
    if entry.get("hangar_place") == "airship" or any(
            flag and any(word in name.lower() for word in EXCLUDED)
            for name, flag in tags.items()):
        return "other"
    if tags.get("air") is True and entry.get("hangar_place") in GAME_PLACES:
        return "air"
    return None


def parse_tags(data, source):
    main.require(0 < len(data) <= LIMIT, "分类数据大小异常")
    raw = json.loads(data.decode("utf-8-sig"), object_pairs_hook=main.unique_object)
    main.require(isinstance(raw, dict), "分类数据格式异常")
    types = {k: classify(k, v) for k, v in raw.items()}
    # Reject HTML, truncated snapshots and incompatible upstream format changes.
    n_air = sum(v == "air" for v in types.values())
    n_other = sum(v == "other" for v in types.values())
    main.require(n_air >= 1000 and n_other >= 1000, "分类数据不完整")
    return Snapshot(types, {"status": "ok", "source": source,
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "air_entries": n_air, "other_entries": n_other})


def get_snapshot(path=None, *, opener=None, sleep=time.sleep):
    if path is not None:
        return parse_tags(Path(path).read_bytes(), "file")
    request = urllib.request.Request(URL, headers={"User-Agent": "wt-units-catalog/3"})
    error = ""
    for delay in (0, 2, 5):
        if delay:
            sleep(delay)
        try:
            with (opener or urllib.request.urlopen)(request, timeout=20) as stream:
                main.require(stream.geturl() == URL, "上游地址改变")
                data = stream.read(LIMIT+1)
            return parse_tags(data, URL)
        except (OSError, ValueError, EOFError, RecursionError, TypeError, http.client.HTTPException) as exc:
            error = type(exc).__name__
    return Snapshot({}, {"status": "fallback", "source": URL, "reason": error})


def checked_ids(value):
    main.require(isinstance(value, list) and all(main.visible(k) for k in value)
                 and len(value) == len(set(value)), "清单含空值或重复 ID")
    return set(value)


def rules(root):
    def read(name):
        return json.loads((root/name).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=main.unique_object)
    policy = read("catalog_rules.json")
    main.require(isinstance(policy, dict) and set(policy) == {"include", "exclude"},
                 "catalog_rules.json 需要 include 和 exclude")
    include, exclude = checked_ids(policy["include"]), checked_ids(policy["exclude"])
    main.require(not include & exclude, "例外清单存在相互冲突的 ID")
    pending = checked_ids(read("pending_ids.json"))
    return include, exclude, pending


def update(current, settings, prior, snapshot):
    cfg, old_air, baseline, aliases, custom = settings
    include, exclude, pending = prior
    groups = set(main.index_units(main.parse(current), aliases)[0])
    # A truncated but syntactically valid CSV must not erase a working catalog.
    main.require(len(groups & baseline) >= 0.90 * len(baseline),
                 "与基准清单重叠不足 90%，请核对是否上传了完整原版 units.csv")
    air, unknown, kept, rejected = set(), set(), set(), set()
    for k in sorted(groups):
        verdict = snapshot.types.get(k)
        if k in exclude or SPECIAL.search(k):
            rejected.add(k)
        elif k in include:
            air.add(k)
        elif verdict == "air":
            air.add(k)
        elif verdict == "other":
            rejected.add(k)
        elif k in old_air:
            air.add(k)
            kept.add(k)
        elif k in pending or k not in baseline:
            unknown.add(k)
    main.require(len(air) >= 0.90 * len(old_air),
                 "飞机清单缩减超过 10%，已停止写入，请检查分类数据及原文")
    main.require(air and air <= groups and not air & unknown, "飞机分类不一致")
    summary = {
        "source": snapshot.details,
        "input_sha256": hashlib.sha256(current).hexdigest(),
        "groups": len(groups), "aircraft": len(air),
        "added_aircraft": sorted(air-old_air), "removed_aircraft": sorted(old_air-air),
        "added_ids": sorted(groups-baseline), "removed_ids": sorted(baseline-groups),
        "excluded_new": sorted(rejected-baseline),
        "retained_from_previous": sorted(kept), "included_by_rule": sorted(air & include),
        "pending": sorted(unknown), "resolved": sorted((pending & groups)-unknown),
        "changed": air != old_air or baseline != groups or pending != unknown,
    }
    return (cfg, air, groups, aliases, custom), summary


def export(settings, report):
    def dump(obj):
        return (json.dumps(obj, indent=2, ensure_ascii=False)+"\n").encode("utf-8")
    return {"aircraft_ids.json": dump(sorted(settings[1])),
            "baseline_ids.json": dump(sorted(settings[2])),
            "pending_ids.json": dump(report["pending"]),
            "catalog-report.json": dump(report)}
