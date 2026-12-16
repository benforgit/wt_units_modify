# WT Units Modify

将固定翼飞机的详细名称同步到其他显示档位。默认覆盖简体中文与英文，优先使用 `_0`。程序只修改本地化文本，显示距离与名称键的选择取决于游戏客户端。

**下载成品**　[最新 units.csv](https://github.com/benforgit/wt_units_modify/releases/latest/download/units.csv) · [仅含 units.csv 的 ZIP](https://github.com/benforgit/wt_units_modify/releases/latest/download/units.zip) · [版本差异](https://github.com/benforgit/wt_units_modify/releases/latest/download/version-diff.md) · [历史版本](https://github.com/benforgit/wt_units_modify/releases)

上述下载链接在首次成功发布后生效。请备份原文件，退出游戏后将成品放入已启用自定义语言的 `lang` 目录。**仓库根目录的 units.csv 是游戏原文。** 请从 Releases 的 Assets 下载成品，解压 GitHub 自动提供的 Source code 会得到源文件。

## 维护者每次更新

1. 获取游戏新版本的原始语言文件，文件名保持为 `units.csv`。在仓库根目录使用 **Add file → Upload files** 上传同名文件，提交到 main，或通过 PR 合并到 main。
2. 打开 [Build WT units](https://github.com/benforgit/wt_units_modify/actions/workflows/main.yml)。测试和校验完成后，运行摘要会列出变更数字。Artifacts 提供本次完整构建包。
3. main 上的发布任务会创建与提交对应的 GitHub Release。下载成品时请选择 Assets 下的 `units.csv` 或 `units.zip`。不需要手动改名或提交输出。
4. 在 `version-diff.md` 中检查新增名称和未分类 ID。新飞机需要把准确 ID 主体加入 `aircraft_ids.json` 才会被修改。将已复核的 ID 同步到 `baseline_ids.json` 可消除长期提示。提交清单更新会再次生成成品。

程序不会用相似拼写自动推测飞机。完整配置、异常键依据、机型清单来源以及自定义名称示例见 [CONFIG.txt](CONFIG.txt) 和 [overrides.example.json](overrides.example.json)。

## 首次从旧版迁移

保留原仓库的 Git 历史，建议从干净的本地克隆开始。

1. 将本版所有文件直接合并到克隆根目录，包含隐藏的 `.github/workflows/main.yml`、`.gitattributes` 和 `.gitignore`。覆盖旧的同名程序及工作流。不要把 ZIP 或整个子目录上传到仓库。
2. 从版本控制中移除旧产物 `units_originchange.csv` 和 `units_mod.csv`。旧版 README 或收藏的下载地址请改用上方的 Release 链接。
3. 检查根目录 `units.csv` 为要发布的原始版本。分发包包含本次用于测试的原版 CSV。如果本地已经有更晚的原始文件，请保留更晚的一份。
4. 将迁移变更放入同一次提交。推荐在新分支提交后通过 PR 预览，确认差异与构建结果再合并。请勿单独先推送原始 CSV 触发旧版自动回写脚本。
5. 确认仓库允许 GitHub Actions 和所用 GitHub 官方 Actions。工作流仅在发布任务请求 `contents: write`。普通仓库使用自动令牌即可，无须配置个人访问令牌。请勿为了本工具打开全仓库的默认写权限。
6. 若仓库用自定义规则限制标签，请确认允许工作流为当前 main 创建 `units-<完整提交 SHA>` 形式的标签与 Release。若 main 受保护，按原仓库的 PR 流程合并即可。

## 构建与报告

| 发布文件 | 内容 |
|---|---|
| units.csv | 修改后的游戏语言文件 |
| units.zip | 解压后根目录只有 units.csv |
| version-diff.md | 中文差异报告，含单位增删、所选语言前后对照、所有列变化数和待核对 ID |
| version-diff.json | 两版来源、原始哈希、分组与记录键增删、共同列每个变更字段的前后值 |
| units.report.json | 原文到本次成品的修改计数、校验、异常、回退、别名和哈希 |
| release-notes.md | 本次发布摘要 |
| SHA256SUMS.txt | 上述六个文件的 SHA-256 |

**版本对照口径**　正常推送使用推送前版本，PR 使用目标分支的基准提交。批量推送按整次推送统计。只改配置或手动重跑时，若输入相同，会沿第一父提交历史寻找最近一份不同的原文。找不到之前的不同原文时只生成快照。旧文件损坏会明确标记缺少有效基准，当前输入错误则停止发布。对比时按精确的键及表头名匹配，文件重新排序不会被统计为改名。分组口径使用当前别名与飞机清单，两版保持一致。

**触发范围**　main 推送与面向 main 的 PR 会在根目录 units.csv、Python 程序、JSON 配置、.gitattributes 或工作流本身变化时触发。也可以在 Actions 页面选择 Run workflow。PR 与非 main 手动任务只有只读构建。构建记录保留 30 天或受仓库策略限制。Release 保留在 Releases 页面。

**发布保护**　发布任务只下载本次构建产物并校验，不运行仓库脚本。相同提交已发布时跳过，不覆盖旧资产。若 main 在构建期间已前进，旧提交保留 Actions 产物，跳过发布。若此时最新提交只是文档等未触发构建的内容，请手动运行 main。若有同名未完成草稿，检查草稿资产与校验和后再决定完成或撤销该草稿。工作流不向 main 写入文件。

## 本地运行

使用 Python 3.10 或以上版本。程序没有第三方 Python 依赖。请在仓库根目录执行。

```bash
python -m unittest discover -v
python build.py --git
```

完整 Git 克隆使用上面的命令。浅克隆可以改用指定旧版文件的方式。

```bash
python build.py --previous "../previous-units.csv"
```

直接执行 `python build.py` 生成无历史的首版快照。发布文件保存在 `dist/`。只需生成成品时运行 `python main.py`，或在安装好 Python 的 Windows 上双击 `run_windows.bat`，结果在 `output/`。两个目录都不会提交。构建失败后请勿把上次的文件当作本次结果。

[GitHub 触发与权限说明](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [GitHub CLI 发布说明](https://cli.github.com/manual/gh_release_create) · [最新下载链接说明](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)
