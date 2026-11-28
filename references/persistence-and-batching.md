# 持久化、断点续做、批量与定时

这个技能的价值很大一部分在“可持续”：文档在仓库里、状态可查、中断能续、增量只改受影响部分。本文件说明这些机制怎么用。

## 文档放哪、怎么进 git

默认 `docs/business-process/`，跟代码一起提交。

- 一个仓库一套；monorepo 每个包/服务一套（不要把所有包塞进一个 project.md）。
- 提交信息建议：
  ```text
  docs(business): initialize feature map
  docs(business): analyze order-create
  docs(business): update order-create and payment-refund for 2026-11
  ```
- 不自动 commit/push；交付时给建议，由用户决定。
- 业务文档可能含内部逻辑/敏感信息；提交/分享前确认团队约定。不要把 `.env`/密钥/令牌写进文档或图。
- 文档变更和图变更放同一个提交，方便回滚。

## 状态与时间标记

每个功能 frontmatter：

- `bpa_status`：`todo`/`analyzing`/`documented`/`diagrammed`/`needs_review`/`stale`/`deprecated`。
- `bpa_last_started`：开始分析日期；中断续做用。
- `bpa_last_analyzed`：完成分析日期。
- `bpa_last_iteration`：`baseline`/`2026-11`/团队迭代名。
- `bpa_baseline`：分析对应的 git short SHA。

用途：

- **识别当月/过往迭代**：`bpa_last_iteration` 与当前迭代对比；`index_status.py --json` 的 `by_iteration` 直接给出分布。
- **识别过期**：`bpa_baseline` + `bpa_code_refs` + `git diff`；`--check-git` 输出 stale 列表。
- **断点续做**：`analyzing` + `bpa_last_started`；下一次优先续做。
- **避免重复**：已有 `diagrammed` 且 baseline 未变，不要重分析。

## 断点续做

开始前：

```bash
python scripts/index_status.py --root docs/business-process --json
python scripts/index_status.py --root docs/business-process --next --json [--check-git]
```

`--next` 的优先级：

1. `analyzing`（续做上次未完成）；
2. `stale`（代码有变，需刷新）；
3. `todo`/`inventory`；
4. `documented` 但缺图。

每个功能完成就更新状态/索引，形成检查点。不要一口气分析十个功能再统一更新；中断会丢进度。

如果中途被打断：

- 文档里可能只有部分章节；读现有内容，从缺口继续，不要整篇重写。
- 流程图模型可能还没写；先补模型/图，再更新状态。
- 把 `bpa_last_started` 保留，`bpa_last_analyzed` 等完成再写。

## 批量模式

适合“项目很大，先把核心功能过一遍”：

- 一次 1 个功能（或用户明确指定的小批量，如 3 个）。
- 每个功能完成后：更新 frontmatter、模块/项目模型、`index_status.py --update --check`。
- 达到时间/token 预算就停；下次从 `--next` 继续。
- 批量前先和用户确认优先级（资金/库存/权限/核心链路优先）。
- 独立功能可以交给子 agent 调研，但主 agent 统一写文档/图，避免风格不一致。

## 定时任务适配

如果运行时支持定时任务（DSH 的 `schedule_create` 等），可以让模型在闲时一次做一个功能。prompt 模板：

```text
继续 <repo> 的业务流程分析（business-process-analysis 技能）：
1. 在 <repo> 运行 python <SKILL_DIR>/scripts/index_status.py --root docs/business-process --next --json --check-git
2. 如果返回 task，按技能执行该功能的存量分析（status=stale 时做刷新）；一次只处理这一个功能。
3. 完成后更新 frontmatter、模块/项目模型，运行 index_status.py --update --check，并写一条简短交付摘要。
4. 如果没有 task，结束并说明“没有待办”。
不要修改业务代码；不要自动 commit/push；不要处理 task 之外的功能。
```

建议：

- 每天/每周一次，或在迭代结束后触发；不要在代码大改当天跑全量。
- 每次运行只做一个功能，失败不影响其他；状态标记会保留。
- 定时任务的结果可能没人看；让它把摘要写进 `iterations/` 或输出到会话，便于回溯。
- token 预算有限时，先做 `stale` 和核心功能。

## token 控制

- **先索引后文档**：`index_status.py --json` 拿清单，不要读所有 md。
- **只读相关代码**：从入口/代码地图/grep 定位；不要全仓 `cat`。
- **一次一个功能**：上下文小、错误少、断点清晰。
- **跳过未变图**：`render_flow.py sync --if-changed` / `render --if-changed`。
- **复用模型**：改文档模型后 sync，不要重新手写 XML。
- **不要重复初始化**：已有 `project.md` 就续做。
- **增量只读 diff**：`git diff --name-status` → 相关 hunk；不要读整份 diff。
- **子 agent 只做调研**：返回结构化发现，主 agent 写文件；避免多个 agent 同时改同一文档。

## 多人协作

- 一人一个功能；开始前看 `bpa_status: analyzing` 和 `bpa_last_started`，避免撞车。
- 文档/图放 git；合并冲突时：
  1. 先解 frontmatter/正文；
  2. 再解流程图模型 JSON（保持合法 JSON）；
  3. 最后跑 `render_flow.py check` + `index_status.py --update --check` 重新生成索引/图。
- 自动生成的清单表冲突：保留任意一版，跑 `index_status.py --update` 会重算。
- 图冲突：不要盲目取一边；用 `drawiodiff.py` 看差异，或重新 sync 后手工调。
- 评审：资金/库存/权限/核心链路优先；未确认问题必须在文档里。

## 代码基线

- 新分析：`git rev-parse --short HEAD` 写入 `bpa_baseline`。
- 增量：分析对应的 head（不是 base）写入。
- 没有 git：写 `working-tree` 或日期；无法自动 stale，交付时说明。
- baseline 不是祖先/已 rebase：`--check-git` 会警告；用 `git merge-base` 或重新记录当前 HEAD。

## 与 CI/评审结合（可选）

- CI 可以跑：
  ```bash
  python scripts/render_flow.py check docs/business-process/project.md
  python scripts/index_status.py --root docs/business-process --check --strict
  ```
- 改了业务代码但没更新文档：`index_status.py --check-git` 可输出 stale 列表，作为提醒（不自动失败）。
- 文档图变更可用 `drawio-skill` 的 `prdiff.py` 生成 PR 对比图（需要 draw.io CLI）。

## 清理/归档

- 废弃功能：`bpa_status: deprecated`，保留文档/图；不要删。
- 长期不用的模块：项目清单标 `deprecated`；图保留或移到 `modules/_archive/`（同时改链接）。
- 删除文件前确认没有链接/引用；`index_status.py --check` 会报断链。
