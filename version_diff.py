"""Compare two original CSV versions using stable keys, never physical row numbers."""
from __future__ import annotations

import csv
import hashlib
import html
import re
from collections import Counter

import main

NAME_SLOTS = ("0", "shop", "1", "2")


def snapshot(data, settings):
    table = main.parse(data)
    groups, _, _ = main.index_units(table, settings[3])
    ids = {r[table.id_col]: r for r in table.rows[1:]}
    owners = {table.rows[n][table.id_col]: base
              for base, group in groups.items() for n in group.values()}
    return table, groups, ids, owners


def describe(data, label, table, groups):
    return {"version": label, "sha256": hashlib.sha256(data).hexdigest(),
            "rows": len(table.rows)-1, "groups": len(groups), "columns": table.header}


def names(table, group, languages):
    result = {}
    for lang in languages:
        j = table.languages.get(lang)
        if j is not None:
            result[lang] = next((table.rows[group[s]][j] for s in NAME_SLOTS
                                 if s in group and main.visible(table.rows[group[s]][j])), "")
    return result


def compare(current, previous, settings, *, target="local", base=None, reason=None):
    cfg, aircraft, baseline, _, _ = settings
    languages = cfg["languages"]
    now, ng, nr, owners = snapshot(current, settings)
    info = {"schema": 1, "current": describe(current, target, now, ng),
            "previous": None, "baseline_note": reason, "languages": languages,
            "not_in_catalog": sorted(ng.keys()-baseline)}
    if previous is None:
        info["status"] = "no_baseline"
        return info
    try:
        old, og, old_rows, old_owners = snapshot(previous, settings)
    except (ValueError, csv.Error) as exc:
        # A bad prior upload should not prevent a later corrected build.
        info.update(status="invalid_baseline", previous_ref=base,
                    baseline_note=f"旧文件未通过 CSV 校验，未统计增删。{exc}")
        return info
    info.update(status="compared", previous=describe(previous, base, old, og))

    def entry(k, table, groups):
        return {"id": k, "aircraft": k in aircraft,
                "names": names(table, groups[k], languages)}

    added = sorted(ng.keys()-og.keys())
    removed = sorted(og.keys()-ng.keys())
    added_groups = [entry(k, now, ng) for k in added]
    removed_groups = [entry(k, old, og) for k in removed]
    shared_cols = [(h, old.header.index(h), j) for j, h in enumerate(now.header)
                   if j != now.id_col and h in old.header]
    changes, counts = [], Counter()
    changed_groups, changed_keys = set(), set()
    for key in sorted(nr.keys() & old_rows.keys()):
        a, b = old_rows[key], nr[key]
        owner = owners.get(key, old_owners.get(key))
        for h, i, j in shared_cols:
            if a[i] == b[j]:
                continue
            counts[h] += 1
            if h in {f"<{lang}>" for lang in languages}:
                changed_keys.add(key)
                if owner in ng and owner in og:
                    changed_groups.add(owner)
            changes.append({"key": key, "column": h, "before": a[i], "after": b[j],
                            "group": owner, "aircraft": owner in aircraft})
    info.update(
        added_columns=[h for h in now.header if h not in old.header],
        removed_columns=[h for h in old.header if h not in now.header],
        added_groups=added_groups, removed_groups=removed_groups,
        added_keys=sorted(nr.keys()-old_rows.keys()), removed_keys=sorted(old_rows.keys()-nr.keys()),
        changed_cells=changes, changed_by_column=dict(sorted(counts.items())),
        name_changed_groups=sorted(changed_groups),
        summary={"added_groups": len(added), "removed_groups": len(removed),
                 "added_aircraft": len(set(added) & aircraft),
                 "removed_aircraft": len(set(removed) & aircraft),
                 "changed_name_keys": len(changed_keys),
                 "changed_name_groups": len(changed_groups),
                 "changed_aircraft_names": len(changed_groups & aircraft),
                 "changed_cells": len(changes)})
    return info


def safe(value):
    # User-provided strings stay inside table cells in GitHub Markdown.
    text = str(value).replace("\u200b", "").replace("\r\n", "↵").replace("\r", "↵").replace("\n", "↵")
    text = html.escape(text, quote=False)
    return re.sub(r"([\\\x60*_\[\]|~!@])", r"\\\1", text) or "（空）"


def table(lines, titles, rows):
    lines.extend(["", "| " + " | ".join(titles) + " |", "|" + "---|"*len(titles)])
    for row in rows:
        lines.append("| " + " | ".join(safe(v) for v in row) + " |")
    lines.append("")


def summary(diff, report):
    lines = ["## 战雷语言文件更新", "",
             f"本次选中 **{report['selected']:,}** 个单位分组，修改 **{report['changed_records']:,}** 条记录、"
             f"**{report['changed_cells']:,}** 个字段。完整性检查已通过。", ""]
    if diff["status"] == "compared":
        s = diff["summary"]
        lines += [f"原始文件新增 **{s['added_groups']}** 组，移除 **{s['removed_groups']}** 组。"
                  f"其中飞机清单内新增 **{s['added_aircraft']}** 组，移除 **{s['removed_aircraft']}** 组。",
                  "", f"已有分组中，所选语言的名称发生变化的有 **{s['changed_name_groups']}** 组。"]
    else:
        lines += ["本次仅记录快照，没有可用的旧版对照。详见差异报告。"]
    if "catalog" in diff:
        cat = diff["catalog"]
        lines += ["", f"本次清单含 **{cat['aircraft']:,}** 个飞机 ID。新增 {len(cat['added_aircraft'])} 个，"
                  f"移除 {len(cat['removed_aircraft'])} 个，待分类 **{len(cat['pending'])}** 个。"]
        if cat["source"]["status"] == "fallback":
            lines += ["", "**上游数据暂时不可用。** 已沿用已知分类，后续任务会重试。"]
    lines += ["", f"缺少名称字段的选中组有 **{len(report['missing_fields'])}** 个。",
              "", "游戏文件请下载 units.csv 或解压 units.zip。更新前请备份原文件。"]
    return "\n".join(lines) + "\n"


def markdown(diff, report):
    lines = ["# 战雷语言文件版本差异", "", summary(diff, report),
             "## 原始版本", "",
             "版本对比使用两版原始文件。清单分类与异常键映射对两版使用同一套配置。"
             "分组按语言 ID 统计，可能包含同机型的不同变体。"]
    versions = [("上版", diff["previous"]), ("本版", diff["current"])]
    table(lines, ["版本", "来源", "记录数", "分组数", "SHA-256 前 12 位"],
          [(label, v["version"], v["rows"], v["groups"], v["sha256"][:12])
           for label, v in versions if v])
    if diff.get("baseline_note"):
        lines += [safe(diff["baseline_note"]), ""]
    langs = diff["languages"]
    if diff["status"] == "compared":
        lines += ["## 原始文件变化", "",
                  f"记录键新增 {len(diff['added_keys'])} 个，移除 {len(diff['removed_keys'])} 个。"
                  f"同名键与同名列交集内有 {len(diff['changed_cells'])} 个字段发生变化。"
                  "行或列重新排序不计为改名。"]
        for title, key in (("新增列", "added_columns"), ("移除列", "removed_columns")):
            if diff[key]:
                lines += ["", title + "　" + "、".join(map(safe, diff[key]))]
        for title, key in (("新增单位", "added_groups"), ("移除单位", "removed_groups")):
            items = diff[key]
            lines += ["", f"### {title}（{len(items)}）"]
            if items:
                table(lines, ["分组 ID", "飞机清单"] + list(map(safe, langs)),
                      [[item["id"], "是" if item["aircraft"] else "未列入"]
                       + [item["names"].get(lang, "缺列") for lang in langs]
                       for item in sorted(items, key=lambda item: not item["aircraft"])])
        selected = {f"<{lang}>" for lang in langs}
        changes = [c for c in diff["changed_cells"] if c["column"] in selected]
        lines += ["", f"### 同名记录的原文变化（所选语言共 {len(changes)} 个字段）"]
        if changes:
            table(lines, ["原始键", "语言", "上版", "本版"],
                  [(c["key"], c["column"][1:-1], c["before"], c["after"])
                   for c in sorted(changes, key=lambda c: not c["aircraft"])])
        if diff["changed_by_column"]:
            lines += ["", "### 全部列的变化统计"]
            table(lines, ["列名", "变化字段数"], list(diff["changed_by_column"].items()))
        lines += ["", "完整增删键和所有共同列的逐字段变化见 version-diff.json。"
                  "表中隐藏零宽空格，字段内换行显示为 ↵。JSON 保留原文。"]
    if "catalog" in diff:
        cat = diff["catalog"]
        lines += ["", "## 清单自动维护", "",
                  "本节比较构建前后的分类清单。即使游戏原文未变，上游补全分类时也可能有新增飞机。"
                  "默认飞机模式保留待分类单位的原文，后续自动重试。"]
        for title, field in [("新增飞机", "added_aircraft"), ("移除飞机", "removed_aircraft"),
                             ("本次已解决", "resolved"), ("待分类", "pending")]:
            items = cat[field]
            lines += ["", f"### {title}（{len(items)}）", ""]
            lines += ["- " + safe(k) for k in items] or ["无。"]
        lines += ["", "上游状态、数据指纹及完整清单变更见 catalog-report.json。"]
    else:
        lines += ["", "## 相对本地基准新增的 ID", ""]
        lines += ["- " + safe(k) for k in diff["not_in_catalog"]] or ["无。"]
    if report["missing_fields"]:
        lines += ["", "### 缺少原始字段的选中单位"]
        table(lines, ["分组 ID", "缺少字段"],
              [(k, "、".join("_"+s for s in slots)) for k, slots in report["missing_fields"].items()])
    if report["aliases_skipped"] or report["no_source"] or report["inactive_overrides"]:
        lines += ["", "存在未匹配的别名、无可用名称的条目或未生效的覆盖配置，请检查 units.report.json。"]
    lines += ["", "## 生成结果", "",
              "以下数字统计本版原文到成品的变更，独立于两版原文对比。"]
    table(lines, ["语言", "修改字段数"], [(l, report["by_language"].get(l, 0)) for l in langs])
    lines += ["成品 SHA-256　" + report["output_sha256"], ""]
    return "\n".join(lines)
