# WT Units Modify

将固定翼飞机的详细名称同步到其他显示档位。默认覆盖简体中文与英文，优先使用 `_0`。程序只修改本地化文本，显示距离与名称键的选择取决于游戏客户端。

**下载成品**　[最新 units.csv](https://github.com/benforgit/wt_units_modify/releases/latest/download/units.csv) · [仅含 units.csv 的 ZIP](https://github.com/benforgit/wt_units_modify/releases/latest/download/units.zip) · [版本差异](https://github.com/benforgit/wt_units_modify/releases/latest/download/version-diff.md) · [历史版本](https://github.com/benforgit/wt_units_modify/releases)

上述下载链接在首次成功发布后生效。请备份原文件，退出游戏后将成品放入已启用自定义语言的 `lang` 目录。**仓库根目录的 units.csv 是游戏原文。** 请从 Releases 的 Assets 下载成品，解压 GitHub 自动提供的 Source code 会得到源文件。

## 更新语言文件

维护者在 main 根目录选择 **Add file → Upload files**，上传游戏最新的原始 `units.csv` 并提交。请保留原始文件名，避免上传已修改的成品。其余步骤由 [Build WT units](https://github.com/benforgit/wt_units_modify/actions/workflows/main.yml) 完成。

1. 运行测试，读取本次 CSV 与公开的 [War Thunder 单位标签数据](https://github.com/gszabi99/War-Thunder-Datamine/blob/master/char.vromfs.bin_u/config/unittags.blkx)。
2. 根据实际存在的完整 ID 更新分类。新确认的飞机在同一轮构建里生效。生成语言文件、差异报告、清单与 SHA-256，校验通过后保存 Actions 产物。
3. 仅当三份自动清单有差异时，机器人把变更合并为一次普通提交并推送至 main。原始 CSV 保持不变。发布任务将成品与报告附到最终提交对应的 Release。
4. 上游可能晚于游戏版本。北京时间每天 11:27 计划复查，GitHub 可能延迟执行。补齐分类后会重新生成并发布成品。没有变化且同一提交已发布时跳过发布。

## 自动维护的清单

| 文件 | 内容 |
|---|---|
| aircraft_ids.json | 当前输入中确认的固定翼飞机 ID。通过上游精确匹配、历史记录和例外规则确定 |
| baseline_ids.json | 本次 CSV 中全部可分组的单位，含非飞机和暂未分类的 ID。相对上版增加与删除的 ID 单独记录 |
| pending_ids.json | 缺少可靠分类的新增 ID。保留原文并在后续任务重试，进入基准清单不会使它们被遗忘 |

默认飞机模式要求上游类型、机库分类及标签一致。直升机、无人机、飞艇与占位条目被排除。无法确定的 ID 不用近似拼写推断。未收录的单位可能长期保留原文。资料源不可用时重试三次以内，失败后沿用旧分类，未知项目继续排队。手动例外仅在确有需要时修改 `catalog_rules.json`。名称自定义见 [CONFIG.txt](CONFIG.txt)。

## 权限和故障处理

- 仅 main 的发布任务请求 `contents: write`。它使用 GitHub 内置令牌执行普通快进推送、创建标签和发布 Release。PR 和其他分支的预览保持只读，不能更新 main。工作流不会强制推送或修改分支保护。
- 若分支规则不允许机器人写入，清单发生变化时同步会失败。已验证的产物仍可从本次 Actions 的 Artifacts 下载。检查分支和标签规则后可从 main 手动运行。
- 清单减少异常时暂停发布。新 CSV 需保留至少 90% 的原基准分组，飞机清单数量不得低于原值的 90%。请先确认上传的是完整原版。重复 ID、列数错误、缺少所选语言或校验失败均停止发布。
- 若发布时 main 已前进，旧任务跳过，不覆盖新提交。已有正式版本不会重复上传。出现同名草稿时先核实资产及校验和。每天的定时任务也会检查上次提交是否已发布。
- GitHub 可能在公开仓库连续 60 天无活动后停用定时任务。可在 Actions 页面重新启用。文件变更和手动触发也会重新分类。
- 排查上游延迟时查看最新一次 Actions 产物中的 catalog-report.json。若只改变上游状态而清单与提交均未变，旧 Release 的报告仍对应当时的构建。

## 从 P2 通过网页升级

从 main 新建 upgrade-p3 分支。将网页增量包 01-upload 中的八个文件上传至仓库根目录。将 02-copy 里的 main.yml.txt 全文粘贴到此分支已有的 .github/workflows/main.yml，文件名不变。两步都完成后再创建 PR。检查预览通过后合并至 main。原始语言文件、原有名称设置和已知清单都可以保留。

## 构建与报告

| 发布文件 | 内容 |
|---|---|
| units.csv | 修改后的游戏语言文件 |
| units.zip | 解压后根目录只有 units.csv |
| version-diff.md | 中文差异报告，含单位增删、所选语言前后对照、所有列变化数和待核对 ID |
| version-diff.json | 两版来源、原始哈希、分组与记录键增删、共同列每个变更字段的前后值 |
| units.report.json | 原文到本次成品的修改计数、校验、异常、回退、别名和哈希 |
| release-notes.md | 本次发布摘要 |
| aircraft_ids.json、baseline_ids.json、pending_ids.json | 本版实际使用的三份清单 |
| catalog-report.json | 分类来源指纹、清单变化、例外与待分类项 |
| SHA256SUMS.txt | 其余十个发布文件的 SHA-256 |

**版本对照口径**　正常推送使用推送前版本，PR 使用目标分支的基准提交。批量推送按整次推送统计。只改配置或手动重跑时，若输入相同，会沿第一父提交历史寻找最近一份不同的原文。找不到之前的不同原文时只生成快照。旧文件损坏会明确标记缺少有效基准，当前输入错误则停止发布。对比时按精确的键及表头名匹配，文件重新排序不会被统计为改名。分组口径使用当前别名。已从本版删除的飞机保留先前的分类用于版本差异。

**触发范围**　main 推送与面向 main 的 PR 会在根目录 units.csv、Python 程序、JSON 配置、.gitattributes 或工作流本身变化时触发。也可以在 Actions 页面选择 Run workflow。PR 与非 main 手动任务只有只读构建。构建记录保留 30 天或受仓库策略限制。Release 保留在 Releases 页面。

## 本地运行

使用 Python 3.10 或以上版本。程序没有第三方 Python 依赖。请在仓库根目录执行。

```bash
python -m unittest discover -v
python build.py --git --refresh
```

完整 Git 克隆使用上面的命令。浅克隆可以改用指定旧版文件的方式。

```bash
python build.py --refresh --previous "../previous-units.csv"
```

使用 `--tags-file unittags.blkx` 可替代 `--refresh` 离线重放。构建在 dist 下生成新清单，由 Actions 发布步骤负责写回。省略这两个选项时仅使用现有清单。直接执行 `python build.py` 生成无历史的首版快照。发布文件保存在 `dist/`。只需生成成品时运行 `python main.py`，或在安装好 Python 的 Windows 上双击 `run_windows.bat`，结果在 `output/`。两个目录都不会提交。构建失败后请勿把上次的文件当作本次结果。

[GitHub 触发与权限说明](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [GitHub CLI 发布说明](https://cli.github.com/manual/gh_release_create) · [最新下载链接说明](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)
