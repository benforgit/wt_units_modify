"""Independent audit of a default (full, aircraft, Chinese + English, no overrides) run."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parent


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";", strict=True))
    header = rows[0]
    check(all(len(r) == len(header) for r in rows), "字段数异常")
    id_col = next(i for i, h in enumerate(header) if h.startswith("<ID"))
    by_id = {r[id_col]: r[:] for r in rows[1:]}
    check(len(by_id) == len(rows)-1, "ID 重复")
    return header, by_id


def audit(src, result):
    aircraft = json.loads((BASE/"aircraft_ids.json").read_text(encoding="utf-8-sig"))
    alias = json.loads((BASE/"aliases.json").read_text(encoding="utf-8-sig"))
    header, original = read(src)
    after_header, actual = read(result)
    check(header == after_header and list(original) == list(actual), "表头、记录或顺序异常")
    lang = [header.index("<Chinese>"), header.index("<English>")]
    expected = {k: r.copy() for k, r in original.items()}
    by_target = {target: key for key, target in alias.items() if key in original and target not in original}
    changed_groups, modified, cols = set(), set(), Counter()
    checks = 0
    for base in aircraft:
        key = base + "_0"
        check(key in original, f"复核要求所有飞机有 _0，缺少 {key}")
        for suffix in ("_1", "_2"):
            target = base + suffix
            dest = by_target.get(target, target)
            check(dest in original, f"复核要求所有飞机档位存在，缺少 {dest}")
            for j in lang:
                value = original[key][j]
                check(value.strip(), f"复核要求有非空全称 {key}")
                expected[dest][j] = value
                checks += 1
                if value != original[dest][j]:
                    changed_groups.add(base)
                    modified.add(dest)
                    cols[header[j]] += 1
    for key in original:
        check(expected[key] == actual[key], f"不符合预期 {key}")
    for path in [src, result]:
        raw = path.read_bytes()
        print(path.name, hashlib.sha256(raw).hexdigest(), "CRLF", raw.count(b"\r\n"))
    print("逐字段核对通过", len(original), "条记录", len(original)*len(header), "个字段")
    print("飞机分组", len(aircraft), "档位及语言核对数", checks)
    print("实际修改", len(changed_groups), "组", len(modified), "条记录", dict(cols))
    print("原表含换行的字段", sum("\n" in x for row in original.values() for x in row))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="独立核对本版默认结果，需要原始附件与完整档位")
    cli.add_argument("source", type=Path)
    cli.add_argument("output", nargs="?", type=Path, default=BASE/"output"/"units.csv")
    args = cli.parse_args()
    audit(args.source, args.output)
