"""War Thunder units.csv localizer. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUFFIXES = ("shop", "0", "1", "2")
MODES = {"full": ("0", "shop", "1"), "compact": ("shop", "0", "1")}
SCOPES = ("aircraft", "all")
# Only locate spans AFTER the csv module has validated and delimited a record.
CELL = re.compile(r'("(?:[^"]|"")*"|[^";\r\n]*)(;|\r\n|\r|\n|\Z)')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def visible(value):
    return isinstance(value, str) and bool(value.translate(
        {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff"}).strip())


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, f"JSON 存在重复键 {k}")
        obj[k] = v
    return obj


def load_settings(folder, **options):
    def load(name):
        path = folder / (name + ".json")
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)

    def ids(name):
        values = load(name)
        require(isinstance(values, list) and values and all(map(visible, values))
                and len(set(values)) == len(values), f"{name}.json 必须为非空且无重复的 ID 列表")
        return set(values)

    cfg = load("config")
    require(isinstance(cfg, dict) and set(cfg) == {"scope", "languages", "name_mode"},
            "config.json 应包含 scope、languages 和 name_mode")
    cfg.update({k: v for k, v in options.items() if v is not None})
    require(cfg["scope"] in SCOPES and isinstance(cfg["name_mode"], str)
            and cfg["name_mode"] in MODES, "scope 或 name_mode 无效")
    langs = cfg["languages"]
    require(isinstance(langs, list) and langs and all(map(visible, langs))
            and len(set(langs)) == len(langs), "languages 必须为非空且无重复的语言列表")
    aliases, overrides = load("aliases"), load("overrides")
    require(isinstance(aliases, dict) and isinstance(overrides, dict), "别名和自定义文件须为 JSON 对象")
    for old, new in aliases.items():
        require(visible(old) and visible(new) and new not in aliases
                and new.endswith(("_1", "_2")) and new[:-2]
                and not old.endswith(("_shop", "_0", "_group")), f"无效别名 {old}")
    require(len(set(aliases.values())) == len(aliases), "多个别名指向同一个键")
    for base, names in overrides.items():
        require(visible(base) and isinstance(names, dict) and names, f"无效自定义项 {base}")
        for lang, val in names.items():
            require(visible(lang) and visible(val) and not any(c in val for c in "\0\r\n"),
                    f"无效自定义名称 {base} / {lang}")
    return cfg, ids("aircraft_ids"), ids("baseline_ids"), aliases, overrides


@dataclass
class Table:
    bom: bytes
    header: list[str]
    rows: list[list[str]]
    raw: list[str]
    id_col: int
    languages: dict[str, int]


def parse(data: bytes) -> Table:
    """Keep original record text, including quoting, BOM and physical line endings."""
    bom = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    text = data[len(bom):].decode("utf-8")
    require("\0" not in text, "CSV 含 NUL 字符")
    lines = io.StringIO(text, newline="").readlines()
    reader = csv.reader(lines, delimiter=";", quotechar='"', strict=True)
    rows, raw, start = [], [], 0
    for row in reader:
        raw.append("".join(lines[start:reader.line_num]))
        rows.append(row)
        start = reader.line_num
    require(len(rows) > 1, "CSV 没有数据记录")
    header = rows[0]
    require(len(header) == len(set(header)), "CSV 表头重复")
    id_cols = [i for i, h in enumerate(header) if h == "<ID>" or h.startswith("<ID|")]
    require(len(id_cols) == 1, "需要唯一的 <ID|...> 列")
    col = id_cols[0]
    langs = {h[1:-1]: i for i, h in enumerate(header)
             if i != col and h.startswith("<") and h.endswith(">")
             and h.lower() not in {"<comments>", "<max_chars>"}}
    seen = set()
    for n, row in enumerate(rows[1:], 2):
        require(len(row) == len(header), f"第 {n} 条记录列数错误，实际 {len(row)}，应为 {len(header)}")
        key = row[col]
        require(visible(key) and key not in seen, f"第 {n} 条记录 ID 为空或重复 {key!r}")
        seen.add(key)
    return Table(bom, header, rows, raw, col, langs)


def parts(record, width):
    """Yield exact field spelling and separator, including empty trailing cells."""
    pos = 0
    for j in range(width):
        m = CELL.match(record, pos)
        require(m is not None and (m[2] == ";") == (j < width - 1), "无法安全定位 CSV 字段")
        yield m[1], m[2]
        pos = m.end()
    require(pos == len(record), "CSV 记录含未识别的尾部内容")


def index_units(table, aliases):
    physical = {row[table.id_col]: n for n, row in enumerate(table.rows[1:], 1)}
    groups = defaultdict(dict)
    used, skipped = {}, {}
    for key, n in physical.items():
        target = aliases.get(key, key)
        if key != target:
            base = target[:-2]
            if target in physical:
                skipped[key] = "标准键同时存在，保留异常键"
                continue
            if not any(base + "_" + s in physical for s in ("shop", "0")):
                skipped[key] = "找不到同组 _0 或 _shop，保留异常键"
                continue
            used[key] = target
        base, sep, suffix = target.rpartition("_")
        if sep and base and suffix in SUFFIXES:
            require(suffix not in groups[base], f"分组冲突 {target}")
            groups[base][suffix] = n
    return dict(groups), used, skipped


def make_plan(table, settings):
    cfg, aircraft, baseline, aliases, overrides = settings
    groups, used, skipped = index_units(table, aliases)
    for lang in cfg["languages"]:
        require(lang in table.languages, f"找不到语言列 <{lang}>")
    for base, vals in overrides.items():
        require(set(vals) <= table.languages.keys(), f"{base} 的自定义语言列不存在")
    order = MODES[cfg["name_mode"]]
    selected = set(groups) if cfg["scope"] == "all" else aircraft.intersection(groups)
    require(selected, "没有匹配的单位，检查输入文件及分类清单")
    report = dict(settings=cfg, records=len(table.rows)-1, columns=len(table.header),
                  groups=len(groups), selected=len(selected),
                  aliases_used={k: v for k, v in used.items() if v[:-2] in selected},
                  aliases_skipped=skipped, new_ids=sorted(groups.keys()-baseline),
                  missing_aircraft=sorted(aircraft-groups.keys()),
                  inactive_overrides=sorted(overrides.keys()-selected),
                  missing_fields={}, fallbacks=[], no_source=[], overrides_used=[])
    edits = defaultdict(dict)
    counts, sources = Counter(), Counter()
    changed = set()
    for base in sorted(selected):
        group = groups[base]
        missing = [s for s in SUFFIXES if s not in group]
        if missing:
            report["missing_fields"][base] = missing
        for lang in cfg["languages"]:
            j = table.languages[lang]
            custom = overrides.get(base, {}).get(lang)
            if custom is not None:
                src, value = "override", custom
                report["overrides_used"].append([base, lang])
            else:
                src = next((s for s in order if s in group and
                            visible(table.rows[group[s]][j])), None)
                if src is None:
                    report["no_source"].append([base, lang])
                    continue
                value = table.rows[group[src]][j]
                if src != order[0]:
                    report["fallbacks"].append([base, lang, src])
            sources[src] += 1
            targets = ("0", "1", "2") if custom or cfg["name_mode"] == "full" else ("1", "2")
            for suffix in targets:
                n = group.get(suffix)
                if n is not None and table.rows[n][j] != value:
                    edits[n][j] = value
                    counts[lang] += 1
                    changed.add(base)
    report.update(changed_groups=len(changed), changed_records=len(edits),
                  changed_cells=sum(counts.values()), by_language=dict(counts),
                  source_counts=dict(sources))
    return dict(edits), report


def render(table, edits):
    records = table.raw.copy()
    for n, values in edits.items():
        fields = []
        for j, (token, sep) in enumerate(parts(records[n], len(table.header))):
            if j in values:
                token = '"' + values[j].replace('"', '""') + '"'
            fields.extend((token, sep))
        records[n] = "".join(fields)
    return table.bom + "".join(records).encode("utf-8")


def verify(original, result, edits, settings):
    """Reparse the staged bytes. Every non-target token must remain byte-identical."""
    after = parse(result)
    require(original.bom == after.bom and original.raw[0] == after.raw[0]
            and len(original.rows) == len(after.rows), "编码标记、表头或行数变化")
    cfg, aircraft, _, aliases, _ = settings
    allowed_cols = {original.languages[lang] for lang in cfg["languages"]}
    groups, _, _ = index_units(original, aliases)
    allowed_rows = {n for base, group in groups.items()
                    if cfg["scope"] == "all" or base in aircraft
                    for s, n in group.items() if s in ("0", "1", "2")}
    require(edits.keys() <= allowed_rows, "发现非目标记录")
    for n, row in enumerate(original.rows):
        if n not in edits:
            require(original.raw[n] == after.raw[n], f"第 {n+1} 条非目标记录变化")
            continue
        values = edits[n]
        require(values.keys() <= allowed_cols, "发现非目标列")
        before_tokens = list(parts(original.raw[n], len(row)))
        after_tokens = list(parts(after.raw[n], len(row)))
        for j, old in enumerate(row):
            require(after.rows[n][j] == values.get(j, old), f"字段校验失败 {n+1}/{j+1}")
            if j in values:
                require(visible(values[j]) and before_tokens[j][1] == after_tokens[j][1],
                        "验证失败，空名称或分隔符变化")
            else:
                require(before_tokens[j] == after_tokens[j], "非目标字段发生变化")
    # A second logical pass must be a no-op.
    require(not make_plan(after, settings)[0], "重复运行结果不一致")


def process(data, settings):
    table = parse(data)
    edits, report = make_plan(table, settings)
    out = render(table, edits)
    verify(table, out, edits, settings)
    report.update(input_sha256=hashlib.sha256(data).hexdigest(),
                  output_sha256=hashlib.sha256(out).hexdigest(), verified=True)
    return out, report


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(f.name)
    try:
        with f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        require(tmp.read_bytes() == data, "磁盘写入校验失败")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="战雷 units.csv 名称处理与校验")
    parser.add_argument("input", nargs="?", type=Path, help="原始 units.csv 所在路径")
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "output" / "units.csv")
    parser.add_argument("--scope", choices=SCOPES)
    parser.add_argument("--mode", choices=list(MODES))
    parser.add_argument("--languages", nargs="+", help="语言表头名，不含尖括号")
    parser.add_argument("--config-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    src = args.input
    if src is None:
        choices = [ROOT / n for n in ("units.csv", "units(1).csv") if (ROOT / n).is_file()]
        require(len(choices) == 1, "请在脚本目录放置一份原始 units.csv 或 units(1).csv，或明确指定输入路径")
        src = choices[0]
    out = args.output
    report_path = out.with_suffix(".report.json")
    require(out.suffix.lower() == ".csv", "输出扩展名必须是 .csv")
    for dest in (out, report_path):
        require(not dest.is_dir(), f"输出位置是目录 {dest}")
        require(dest.resolve() != src.resolve() and not (dest.exists() and dest.samefile(src)),
                "输出路径不能覆盖输入文件")
    settings = load_settings(args.config_dir, scope=args.scope, name_mode=args.mode, languages=args.languages)
    data, info = process(src.read_bytes(), settings)
    atomic_write(out, data)
    atomic_write(report_path, (json.dumps(info, indent=2, ensure_ascii=False)+"\n").encode("utf-8"))
    print(f"通过校验。选中 {info['selected']} 组，实际修改 {info['changed_groups']} 组、"
          f"{info['changed_records']} 条记录、{info['changed_cells']} 个字段。")
    print(f"基准外 ID {len(info['new_ids'])}，缺字段组 {len(info['missing_fields'])}，"
          f"缺少可用名称 {len(info['no_source'])}，未生效别名 {len(info['aliases_skipped'])}。")
    print(f"CSV  {out}\n报告  {report_path}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, csv.Error) as exc:
        sys.exit(f"处理失败 • {exc}")
