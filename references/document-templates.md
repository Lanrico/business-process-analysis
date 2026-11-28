# 文档、字段与命名约定

模板在 `assets/templates/`；本文件解释每个字段/章节的用途和易错点。写文档前先读一遍，避免“格式对但语义错”。

## 目录与文件

```text
docs/business-process/
├── README.md
├── project.md
├── project-flow.drawio
├── glossary.md
├── modules/<module-slug>/
│   ├── module.md
│   ├── module-flow.drawio
│   └── features/<feature-slug>.md
│       └── <feature-slug>.drawio
└── iterations/<YYYY-MM>-<slug>.md
```

- 目录/文件名用 ASCII 小写 + 连字符（英文或拼音）：`order-create`、`payment-refund`。
- 显示名（frontmatter `bpa_name`、图标签、表格）可用中文。
- `module-slug`/`feature-slug` 创建后不要随意改；链接、模型 ID、同步元数据都依赖它。必须改时同步改模型/链接/文档引用，并在变更历史记录。
- 一个功能一个目录层级：`modules/<m>/features/<f>.md`；不要把功能文档放在模块根目录。

## Frontmatter

### 项目 `project.md`

| 字段 | 必填 | 说明 |
|---|---|---|
| `bpa_schema` | 是 | 固定 `bpa/project/v1` |
| `bpa_root` | 是 | 文档根目录（默认 `docs/business-process`） |
| `bpa_language` | 是 | `zh-CN` / `en`；影响索引表头 |
| `bpa_status` | 是 | `inventory` / `active` / `deprecated` |
| `bpa_last_updated` | 是 | `YYYY-MM-DD` |
| `bpa_baseline` | 是 | git short SHA；无 git 写 `working-tree`/日期 |
| `bpa_diagram` | 是 | 默认 `project-flow.drawio` |

### 模块 `module.md`

| 字段 | 必填 | 说明 |
|---|---|---|
| `bpa_schema` | 是 | `bpa/module/v1` |
| `bpa_module` | 是 | 模块 slug，必须与目录名/模型节点 ID 一致 |
| `bpa_name` | 是 | 中文/英文显示名 |
| `bpa_summary` | 建议 | 一句话职责，索引表“职责”列 |
| `bpa_status` | 是 | `active` / `inventory` / `deprecated` |
| `bpa_last_analyzed` | 是 | 最后分析日期 |
| `bpa_baseline` | 是 | 最后分析对应的 git SHA |
| `bpa_diagram` | 是 | 默认 `module-flow.drawio` |

### 功能 `feature.md`

| 字段 | 必填 | 说明 |
|---|---|---|
| `bpa_schema` | 是 | `bpa/feature/v1` |
| `bpa_feature` | 是 | 功能 slug，必须与模块模型中的 feature 节点 ID 一致 |
| `bpa_name` | 是 | 显示名 |
| `bpa_module` | 是 | 所属模块 slug |
| `bpa_status` | 是 | 见下方状态表 |
| `bpa_last_started` | 是 | 最近一次开始分析日期；中断续做用 |
| `bpa_last_analyzed` | 是 | 最近一次完成分析日期 |
| `bpa_last_iteration` | 是 | 最近分析的迭代标签（`baseline`/`2026-11`/…） |
| `bpa_baseline` | 是 | 分析对应的 git short SHA |
| `bpa_code_refs` | 是 | 入口/服务/模型/任务路径列表；增量映射和 stale 检测用 |
| `bpa_diagram` | 是 | 默认 `<slug>.drawio` |
| `bpa_summary` | 建议 | 一句话说明 |

**状态值**：

| 状态 | 含义 | 典型下一步 |
|---|---|---|
| `todo` | 已列入清单，未分析 | 开始分析 |
| `analyzing` | 正在分析，可能中断 | 续做 |
| `documented` | 文档完成，图未完成/未校验 | 出图/校验 |
| `diagrammed` | 文档 + 图完成 | 评审/增量更新 |
| `needs_review` | 有未确认问题 | 等用户确认 |
| `stale` | 代码基线后有变化 | 刷新 |
| `deprecated` | 功能已废弃 | 保留历史 |

状态更新规则：

- 开始分析前设 `analyzing` + `bpa_last_started`；完成后设 `documented`/`diagrammed` + `bpa_last_analyzed`。
- `stale` 可以由 `index_status.py --check-git` 检测；确认后手工改 frontmatter。
- 不确定是否有未确认问题时，用 `needs_review`，不要硬写 `diagrammed`。

### 迭代 `iterations/<...>.md`

| 字段 | 必填 | 说明 |
|---|---|---|
| `bpa_schema` | 是 | `bpa/iteration/v1` |
| `bpa_iteration` | 是 | `YYYY-MM` 或团队迭代名 |
| `bpa_date` | 是 | 记录日期 |
| `bpa_base` | 是 | diff 起点 SHA/标签 |
| `bpa_head` | 是 | diff 终点 SHA/标签 |
| `bpa_features` | 是 | 受影响功能 slug 列表 |

## 章节语义（功能文档）

1. **业务目标**：为什么做、给谁、不包含什么。不要写实现方案。
2. **触发方式与入口**：HTTP/事件/定时/CLI；这是后续追踪的起点。
3. **参与角色**：人/系统；标注是否外部。
4. **前置条件**：状态/权限/数据/外部依赖；缺一不可。
5. **主流程**：业务动作顺序；每步给 `path:line`。
6. **决策规则**：if/then 表；写清拒绝/通过/另一分支。
7. **异常与补偿**：失败、超时、重复、并发；没有补偿写“无”。
8. **状态与数据变化**：业务实体状态；写入/读取。
9. **外部依赖**：支付/短信/仓库/第三方；失败行为。
10. **代码地图**：入口/服务/模型/任务/外部调用；路径比行号重要。
11. **未确认问题与假设**：诚实列出；这是后续评审的重点。
12. **变更历史**：每次分析/迭代加一行。
13. **流程图**：链接 + 折叠的模型。
14. **关联**：所属模块、相关功能、相关迭代。

## 生成块（不要手改）

### 清单表

```markdown
<!-- bpa:inventory:start -->
... 自动生成 ...
<!-- bpa:inventory:end -->
```

- `index_status.py --update` 只替换标记之间的内容；标记外随便改。
- 表头/状态标签由 `bpa_language` 决定。
- 不要在标记块里手工加行；会被覆盖。

### 流程图模型

```markdown
<!-- bpa:flow-model:start -->
```json
{ ... }
```
<!-- bpa:flow-model:end -->
```

- 放在 `<details>` 里折叠；正文里用 `[流程图](xxx.drawio)` 链接。
- `render_flow.py` 只读这段 JSON；不要用注释/尾逗号（不是合法 JSON）。
- 模型与正文主流程不一致时，以模型为图的结构来源，但必须把正文也改到一致。

## 链接

- 文档内链接用**相对当前文档**的路径，`/` 分隔：`../../orders/features/order-create.md`。
- 流程模型里的 `link` 也相对**当前文档所在目录**：模块文档写 `features/<f>.drawio`；项目文档写 `modules/<m>/module-flow.drawio`。
- 链接目标优先 `.drawio`（可跳转的图），文档链接放在表格/正文。
- `index_status.py --check` 会检查链接/图/模型；不要留断链。

## 命名与 slug

- 用业务能力命名，不用代码类名：`order-create` 而不是 `order-viewset-create`。
- 英文或拼音；避免中文文件名（跨平台/链接更稳）。
- 长度 ≤ 48；冲突时加 `-2`/业务前缀。
- 一个功能一个 slug；不要把“模块 + 功能”拼进 slug（模块已经在路径里）。
- 模块 slug 与目录名一致；功能 slug 与文件名/stem 一致。

## 语言与风格

- 默认中文；如果项目/团队主要用英文，把 `bpa_language` 设为 `en` 并整篇英文。
- 业务词优先；代码类名放“代码别名”或代码地图。
- 句子短、结论先行；表格用于对比/规则，不要把所有内容都塞表格。
- 时间用 `YYYY-MM-DD`；迭代用 `YYYY-MM` 或团队约定。
- 不写“TODO: 验证一下”这种空话；要么写结论，要么写进未确认问题。
