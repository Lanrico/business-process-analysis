# 业务上下文文档（Business Process Docs）

本目录由 **business-process-analysis** 技能生成和维护，按“项目 → 模块 → 功能”组织。

## 怎么读

1. 先看 [project.md](project.md) 和 [project-flow.drawio](project-flow.drawio)：项目做什么、有哪些模块、模块之间怎么串。
2. 再看某个模块的 `modules/<模块>/module.md` 和 `module-flow.drawio`：模块内有哪些功能、功能之间怎么配合。
3. 最后看 `modules/<模块>/features/<功能>.md` 和同名 `.drawio`：单个功能的业务目标、主流程、决策、异常和代码位置。

## 状态图例

| 状态 | 含义 |
|---|---|
| 待分析 `todo` | 已列入清单，尚未分析 |
| 分析中 `analyzing` | 正在分析；中断后可从这里续做 |
| 已建档 `documented` | 文档已写，图可能还没生成 |
| 已出图 `diagrammed` | 文档和流程图都已完成 |
| 待确认 `needs_review` | 有未确认问题，等业务/产品确认 |
| 已过期 `stale` | 分析后代码有变化，需要刷新 |
| 已废弃 `deprecated` | 功能已下线/移除，保留作历史参考 |

## 怎么更新

- **改文档**：直接编辑 `.md`，保留 frontmatter 中的 `bpa_*` 字段；更新 `bpa_last_analyzed` 和变更历史。
- **改流程图**：用 draw.io 打开 `.drawio` 直接改。再次同步时，脚本会保留你改过的节点位置、样式、标签和手工新增元素；被删掉的模型节点会淡显而不是丢失。
- **改业务结构**（增删步骤/分支/角色）：请同时更新文档末尾的流程图模型 JSON，或让 agent 帮你改；只改图不改模型，下次同步可能把模型里的旧结构带回来。
- **刷新索引**：`python scripts/index_status.py --root docs/business-process --update --check`。
- **校验图**：`python scripts/render_flow.py check <doc.md>`；装了 drawio-skill 时再跑它的 `validate.py`。

## 文件约定

```text
docs/business-process/
├── README.md
├── project.md
├── project-flow.drawio
├── glossary.md
├── modules/<m>/
│   ├── module.md
│   ├── module-flow.drawio
│   └── features/<f>.md + <f>.drawio
└── iterations/<yyyy-mm>-<slug>.md
```

- 文件名/ID 用 ASCII 小写连字符；显示名可用中文。
- 文档内链接用相对路径。
- 自动生成的清单表在 `<!-- bpa:inventory:start -->` / `end` 之间，不要手工编辑；其他内容可自由编辑。
- 流程图模型在 `<!-- bpa:flow-model:start -->` / `end` 之间，通常折叠在 `<details>` 里。

## 维护建议

- 每个功能一个人分析一次即可；开始前先看 `index_status.py --next`，避免重复。
- 一次迭代只更新受影响的功能；在 `iterations/` 留一条记录。
- 业务文档可能包含内部逻辑，提交/分享前确认团队约定；不要把密钥写进文档或图。
