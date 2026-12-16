"""Local and GitHub Actions build, using only the Python standard library and Git."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import main
import catalog
import version_diff as diff

ROOT = Path(__file__).resolve().parent


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True)
    return result.stdout


def version_at(root, rev):
    if not git(root, "ls-tree", "--name-only", rev, "--", "units.csv").strip():
        return None
    return git(root, "show", rev + ":units.csv")


def previous_version(root, current, before=None):
    """Prefer the pre-push tree, then the last different first-parent version."""
    head = git(root, "rev-parse", "HEAD").decode().strip()
    if git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise ValueError("历史不完整，请使用完整克隆或指定 --previous")
    if before and re.fullmatch(r"[0-9a-f]{40,64}", before) and set(before) != {"0"}:
        if not subprocess.run(["git", "cat-file", "-e", before+"^{commit}"], cwd=root,
                              stderr=subprocess.DEVNULL).returncode:
            data = version_at(root, before)
            if data is not None and data != current:
                return data, before, "以本次推送前或 PR 目标分支的原始文件为基准。"
    if (data := version_at(root, head)) is not None and data != current:
        return data, head, "以当前工作区修改前的 HEAD 为基准。"
    # Skip commits that only touched code, documentation or generated files.
    history = git(root, "rev-list", "--first-parent", "HEAD", "--", "units.csv").decode()
    for commit in history.splitlines():
        data = version_at(root, commit)
        if data is not None and data != current:
            return data, commit, "使用主线历史中最近一次内容不同的原始文件。"
    return None, None, "没有更早的不同版本，已建立首版快照。"


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2)+"\n").encode("utf-8")


def archive(csv_bytes):
    buf = io.BytesIO()
    # Fixed time and filename keep repeated runs reproducible.
    item = ZipInfo("units.csv", date_time=(1980, 1, 1, 0, 0, 0))
    item.external_attr = 0o100644 << 16
    with ZipFile(buf, "w") as z:
        z.writestr(item, csv_bytes, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(io.BytesIO(buf.getvalue())) as z:
        main.require(z.namelist() == ["units.csv"] and z.read("units.csv") == csv_bytes,
                     "ZIP 复核失败")
    return buf.getvalue()


def build(current, previous, settings, *, target, base, reason, sync=None):
    original = settings
    if sync is not None:
        settings, maintenance = catalog.update(current, original, *sync)
    out, report = main.process(current, settings)
    # IDs removed in the new version must retain the prior aircraft classification in the diff.
    cfg, air, baseline, aliases, custom = settings
    comparison = cfg, air | (original[1] - baseline), original[2], aliases, custom
    delta = diff.compare(current, previous, comparison, target=target, base=base, reason=reason)
    if sync is not None:
        delta["catalog"] = maintenance
        report["new_ids"] = maintenance["added_ids"]
        report["pending_ids"] = maintenance["pending"]
    files = {
        "units.csv": out,
        "units.zip": archive(out),
        "units.report.json": encode(report),
        "version-diff.json": encode(delta),
        "version-diff.md": diff.markdown(delta, report).encode("utf-8"),
        "release-notes.md": diff.summary(delta, report).encode("utf-8")
    }
    if sync is not None:
        files.update(catalog.export(settings, maintenance))
    files["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(content).hexdigest()}  {name}\n"
        for name, content in sorted(files.items())).encode("ascii")
    return files


def run(root, previous_path=None, use_git=False, before=None, refresh=False, tags_file=None):
    current = (root / "units.csv").read_bytes()
    target = hashlib.sha256(current).hexdigest()[:12]
    if previous_path is not None:
        previous, base, reason = previous_path.read_bytes(), previous_path.name, "本地指定旧版文件。"
    elif use_git:
        target = git(root, "rev-parse", "HEAD").decode().strip()
        if version_at(root, target) != current:
            target = "工作区 " + hashlib.sha256(current).hexdigest()[:12]
        previous, base, reason = previous_version(root, current, before)
    else:
        previous, base, reason = None, None, "本地单文件构建，没有指定旧版。"
    sync = None
    if refresh or tags_file is not None:
        sync = (catalog.rules(root), catalog.get_snapshot(tags_file))
    files = build(current, previous, main.load_settings(root), target=target, base=base, reason=reason, sync=sync)
    dest = root / "dist"
    main.require(not dest.is_symlink(), "dist 不应是符号链接")
    for name in files:
        p = dest / name
        main.require(not p.is_symlink() and not p.is_dir(), f"不安全的输出位置 {p}")
        if previous_path is not None:
            main.require(p.resolve() != previous_path.resolve(), "旧版输入不能与输出重合")
    for name, data in files.items():
        main.atomic_write(dest / name, data)
    return files["release-notes.md"].decode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成语言文件、压缩包和版本差异")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--previous", type=Path, help="上一版原始 CSV")
    sources.add_argument("--git", action="store_true", help="从 Git 主线历史查找先前版本")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true", help="从公开数据更新飞机清单，输出到 dist")
    mode.add_argument("--tags-file", type=Path, help="改用本地 unittags.blkx 快照")
    args = parser.parse_args()
    print(run(ROOT, args.previous, args.git, os.environ.get("WT_BEFORE"), args.refresh, args.tags_file))
