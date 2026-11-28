---
name: business-process-analysis
description: Analyze a codebase by business capability and produce human-readable business-context documents plus editable draw.io process diagrams. Covers project initialization (module/feature inventory and project-level overview), stock analysis (feature-level business flow grounded in code), and incremental analysis (update docs/diagrams from iteration specs and git diffs), with persistent status markers for resuming and preserving manual diagram edits. Use whenever the user asks to 梳理/分析项目业务、按功能总结项目、生成或更新业务流程图、做存量/增量分析、根据迭代文档更新业务文档，or mentions business-process docs, feature-level flowcharts, draw.io diagrams tied to code, project understanding, or resuming a partially analyzed repository—even if they don't explicitly mention a skill. For generic one-off diagrams not grounded in a codebase, prefer drawio-skill.
compatibility: 需要 Python 3.9+（仅标准库）；推荐安装 drawio-skill 以使用 validate.py、PNG/SVG 导出和 HTML 预览。无需 draw.io CLI 也能生成、同步和校验 .drawio 文件；手工编辑使用 draw.io 桌面版。
license: MIT
metadata: {"version":"0.1.0","category":"documentation","tags":["business-process","drawio","code-analysis","incremental","project-understanding"]}
---

# 业务流程分析（Business Process Analysis）

把代码库按**业务功能**而不是代码目录拆开：每个功能产出一份人能读、能改的业务上下文文档，以及一张能手动编辑的 draw.io 流程图；项目/模块级再产出一张总览图，负责导航和全局业务主线。

这个技能解决的是"项目太大、功能太多、每次迭代只改其中一两块，开发者说不清项目现在到底能做什么"的问题。因此产物必须能进 git、能增量更新、能断点续做，而不是一次性聊天输出。

## 何时使用 / 不使用

**使用：**
- 用户要理解一个已有项目/模块/功能"实际在做什么"，或为 onboarding、交接、评审整理业务上下文。
- 用户要根据代码生成项目/模块/功能级业务流程图，且希望后续能手动改、能随迭代更新。
- 用户给出迭代需求文档 + 代码变更范围，要求更新业务文档/流程图。
- 用户要接着上次没做完的业务分析继续做，或批量/定时梳理多个功能。
- 用户提到"业务上下文文档""功能级流程图""项目业务总结""存量分析""增量分析"等。

**不使用：**
- 只要一张与代码无关的通用示意图：直接用 `drawio-skill`。
- 代码架构图、部署图、ER 图、时序图：用 `drawio-skill` 的对应类型。
- 性能/安全审计、测试生成、BDD 验收标准：不在本技能范围；需要时再调用相应技能。
- 没有代码、只有需求文档：先确认代码库或让用户提供；不要凭需求臆造"现状"。

## 核心原则

1. **业务功能是单位，不是代码层。** `controller → service → repository` 是技术结构；`校验请求 → 判断资格 → 选择路径 → 执行 → 记账 → 返回` 才是业务结构。模块按业务域划分（订单、支付、库存），功能按可观察的业务结果划分（订单创建、退款、库存预占）。
2. **文档与图同源。** 功能文档末尾内嵌一段流程图模型 JSON，`render_flow.py` 由它生成 `.drawio`。不要手工维护两份互相矛盾的结构；改流程时先改文档/模型，再同步图。
3. **人可读、可手改。** 图是无压缩 drawio XML、稳定语义 ID、标准形状；用户手改节点位置/标签/样式后，下一次同步要保留，冲突要报告，而不是静默覆盖。
4. **持久化与断点续做。** 文档写在项目里、随 git 走；frontmatter 记录状态、分析时间、迭代、代码基线；索引脚本能列出待办/过期功能。
5. **证据与不确定性。** 每个关键步骤/规则尽量给 `path:line`；推断的内容标"推断/待确认"，不知道就写不知道。不要把注释当实现，不要把技术调用翻译成业务步骤。
6. **先确认再深挖。** 模块/功能边界是判断题；初始化只做盘点，存量分析先给候选清单，增量分析先给更新计划，用户确认后再写。
7. **安全边界。** 不修改业务代码，不自动 commit/push，不把 `.env`/密钥/令牌复制进文档或图，不联网上传代码。

## 输出位置与目录

默认根目录：`<repo>/docs/business-process/`。如果已有 `project.md` 且 `bpa_schema: bpa/project/v1`，就在原目录续做；用户指定了别的目录就按用户指定。不要覆盖已有非本技能格式的文档，先询问。

```text
docs/business-process/
├── README.md                 # 文档区入口、结构、状态图例、如何更新
├── project.md                # 项目背景、技术栈、模块/功能清单、业务主线
├── project-flow.drawio       # 项目/模块级总览图（模块节点跳转模块图）
├── glossary.md               # 业务术语
├── modules/
│   └── <module-slug>/
│       ├── module.md         # 模块职责、功能清单、跨模块交互
│       ├── module-flow.drawio# 模块内功能地图（功能节点跳转功能图）
│       └── features/
│           ├── <feature-slug>.md
│           └── <feature-slug>.drawio
└── iterations/
    └── <YYYY-MM>-<slug>.md   # 每次增量分析的计划/结论/未覆盖项
```

状态值（写在文档 frontmatter 的 `bpa_status`）：

- 项目/模块：`inventory`（已盘点）、`active`（持续维护）、`deprecated`。
- 功能：`todo`、`analyzing`、`documented`、`diagrammed`、`needs_review`、`stale`、`deprecated`。

详细字段、章节和命名规则见 `references/document-templates.md`。

## 任务路由

先判断用户要哪件事，再读对应 reference；不要一上来全读。

| 用户意图 | 先读 |
|---|---|
| 初始化项目业务盘点、识别模块/功能 | `references/workflow-init.md` |
| 分析某个模块/功能的业务流程、出功能图 | `references/workflow-stock.md` |
| 根据迭代文档 + git diff 更新文档/图 | `references/workflow-incremental.md` |
| 写/改文档、确认章节/字段/命名 | `references/document-templates.md` + `assets/templates/` |
| 写/改流程图模型、同步、保留手改 | `references/flow-model-schema.md` |
| 发现/校验/导出 drawio、和 drawio-skill 配合 | `references/drawio-integration.md` |
| 断点续做、批量、定时任务、token 控制 | `references/persistence-and-batching.md` |

## 工作流 0：定位或建立文档区

1. 确认仓库根目录（默认当前工作目录）。若是 monorepo，先确认要分析哪个包/服务，每个根目录独立一套 `docs/business-process/`。
2. 查找 `docs/business-process/project.md`：
   - 存在且 `bpa_schema` 匹配 → 读 `project.md`、`index_status.py --json`，续做。
   - 存在但格式不同 → 停止，询问是否迁移/另选目录。
   - 不存在 → 走初始化。
3. 检查工具：Python 3、git（可选但强烈建议）、drawio-skill（可选）。
   - Windows 下用 `python`，Unix 用 `python3`；中文输出建议加 `-X utf8` 或设置 `PYTHONUTF8=1`。
4. 所有脚本从本技能目录运行（或写绝对路径）；不要假设当前目录是技能目录。

## 工作流 1：初始化（只盘点，不深挖）

目标：建立项目级文档、模块文档、术语表、项目总览图和模块功能图，让后续功能分析有地方落。

1. 跑 `scripts/scan_project.py --root <repo> --json`，读 README/manifest/目录/候选入口；它只给证据，不替你做业务判断。
2. 识别项目背景、技术栈、运行形态（Web/CLI/批处理/定时/事件驱动），写 `project.md`。
3. 识别业务模块和功能候选：
   - 模块 = 业务域（订单、支付、库存、会员），优先从路由前缀、领域名词、README、目录名交叉判断。
   - 功能 = 用户/系统可观察的业务结果（创建订单、取消订单、退款），不是单个 CRUD endpoint，也不是一个 controller。
   - 每个候选给出证据（文件/路由/任务）和置信度；不确定的标"待确认"。
4. 生成 `project.md`、`modules/<m>/module.md`、`glossary.md`、`README.md`；功能先列清单，状态 `todo`，不写深度分析。
5. 生成初版流程图模型并渲染：
   - `project-flow.drawio`：模块节点 + 已知跨模块业务主线；模块节点链接模块图。
   - `module-flow.drawio`：模块内功能节点 + 已知道关系；功能节点在分析后链接功能图，未分析的可不链接或用灰色。
6. 跑 `scripts/index_status.py --root <docs-root> --update --check`，确认无断链。
7. 把模块/功能清单和粒度判断发给用户确认；用户改完后更新清单，再进入存量分析。
8. 不自动 commit；在交付里给建议的提交信息。

详细步骤、扫描启发式、确认格式见 `references/workflow-init.md`。

## 工作流 2：存量分析

1. 若未初始化，先走初始化。
2. 让用户选范围：整个项目 / 某模块 / 某功能。整个项目默认按模块分批，不要一次深挖所有功能。
3. 扫描范围内代码，列出候选功能（含入口证据、相关文件），发给用户确认。确认前不要写深度文档。
4. 对选中的一个功能：
   - 从入口（HTTP/CLI/job/event/UI）追到 service/domain/DB/外部依赖；
   - 提取业务目标、角色、前置条件、主流程、决策规则、异常与补偿、状态/数据变化、外部依赖、代码地图、未确认问题；
   - 用业务语言写 `features/<feature>.md`，关键处给 `path:line`。
5. 在文档末尾写流程图模型；跑 `scripts/render_flow.py check` 和 `render`；可用时跑 drawio-skill `validate.py`，有 draw.io CLI 就导出草稿 PNG 目检，否则看 SVG 预览或让用户打开。
6. 更新模块功能模型（链接、状态）、项目/模块清单、frontmatter 的 `bpa_status/bpa_last_analyzed/bpa_baseline/bpa_last_iteration`；跑 `index_status.py --update --check`。
7. 交付：文档、图、预览、关键结论、未确认问题、建议的下一步。请用户评审或直接编辑。
8. 若用户改图/改文档：读当前版本再改，不要覆盖无关内容；改流程结构时同步更新模型，再 `sync`。

详细分析步骤、质量准则、交付格式见 `references/workflow-stock.md`。

## 工作流 3：增量分析

1. 收集输入：迭代文档路径 + 代码变更范围（`base..head`、PR/MR 或工作区改动）。缺一个就问；非 Markdown 文档先用运行时文档工具读取/转换。
2. 读现有索引和相关文档；用 `bpa_code_refs`、代码地图、功能名/关键词把变更文件映射到功能。列出"未覆盖变更"（改了代码但没匹配到功能）。
3. 只读相关 diff 和必要上下文；识别业务规则、流程、状态、数据变化；不要把纯重构当成业务变化。
4. 产出"增量更新计划"表（功能、变更类型、依据、文档更新点、流程图更新点、待确认问题、明确不改的功能），发给用户确认。
5. 确认后执行：
   - 新功能 → 走存量流程；
   - 已存在功能 → 先改文档和流程模型，再 `render_flow.py sync` 生成 `*.updated.drawio`，检查冲突和手工编辑，确认后替换；
   - 废弃功能 → 标 `deprecated`，保留文档/图，不删除。
6. 更新 frontmatter（状态/日期/迭代/基线）、模块/项目模型和清单；写 `iterations/<YYYY-MM>-<slug>.md` 记录输入/影响/决策/未覆盖项。
7. 跑 `index_status.py --update --check`；交付变更摘要、受影响文件、同步冲突、验证结果、未覆盖项；请用户评审。
8. 默认写新图文件供确认；用户确认后再替换。批量/无人值守场景可在计划已确认时直接 `--in-place`。

详细 diff 命令、映射算法、计划模板、同步协议见 `references/workflow-incremental.md`。

## 工作流 4：断点续做、批量与定时

- 开始前检查 `bpa_status: analyzing`；有则优先续做，避免重复劳动。
- 每完成一个功能就更新状态和索引，形成检查点；中断后从 `index_status.py --next` 继续。
- 批量模式一次只处理一个功能（或用户明确指定的小批量），完成即停；token/时间不足时保留下一次任务。
- 定时任务：用 `index_status.py --next --json` 取下一个任务，每次只做一个功能，完成后更新状态；没有任务就结束。prompt 模板见 `references/persistence-and-batching.md`。
- token 控制：先索引后文档；只读相关代码；`render_flow.py --if-changed` 跳过未变化图；不重复全仓扫描；独立功能可交给子 agent 调研，但由主 agent 统一写文档/图。

## 流程图规范（摘要）

- 功能图：一个功能一页；开始/结束、主流程、判断分支（是/否）、异常路径；超过约 20 个节点就拆子流程或拆功能。
- 2 个以上角色/系统时用泳道；否则用普通纵向流程。
- 颜色：绿=开始/结束，蓝=业务步骤，黄=判断，橙=输入/输出，紫=子流程，红虚线=异常，灰=待分析/外部。
- 项目图：模块节点 + 跨模块业务主线，模块节点链接模块图；模块图：功能节点 + 功能间关系，功能节点链接功能图。
- 图必须是无压缩 `.drawio`；不要用图片代替；手工编辑保留规则见 `references/flow-model-schema.md`。
- 生成/校验/导出命令见 `references/drawio-integration.md`。

## 脚本速查

```bash
# 扫描仓库（初始化用）
python scripts/scan_project.py --root <repo> --json

# 文档/索引状态
python scripts/index_status.py --root <docs-root> --json --check
python scripts/index_status.py --root <docs-root> --update
python scripts/index_status.py --root <docs-root> --next --json [--check-git]

# 流程图
python scripts/render_flow.py check <doc.md|model.json>
python scripts/render_flow.py render <doc.md> -o <out.drawio> [--svg-preview <out.svg>] [--if-changed]
python scripts/render_flow.py sync <doc.md> <existing.drawio> -o <out.drawio> [--report <json>] [--prune] [--if-changed]
python scripts/render_flow.py export <existing.drawio> -o <model.json>
```

脚本只用 Python 标准库；没有交互输入；`--help` 可查全部参数。Windows 下如果中文输出乱码，加 `-X utf8` 或设置 `PYTHONUTF8=1`。

## 质量检查清单

交付前逐项确认：

- [ ] 范围已和用户确认；功能边界是业务能力，不是代码层。
- [ ] 功能文档包含：业务目标、触发/入口、角色、前置条件、主流程、决策规则、异常/补偿、状态与数据、外部依赖、代码地图、未确认问题、变更历史、流程图。
- [ ] 关键步骤/规则有代码引用；推断内容明确标注；没有把"不知道"写成事实。
- [ ] 流程模型通过 `render_flow.py check`；图有开始/结束/判断/异常；链接可解析。
- [ ] `index_status.py --update --check` 无断链、无状态不一致。
- [ ] frontmatter 的状态、日期、迭代、基线已更新。
- [ ] 增量更新只改受影响功能；迭代记录已写；手工图修改已保留；冲突已报告。
- [ ] 没有复制密钥；没有修改业务代码；没有自动 commit/push。

## 交付格式

每次交付用一张小表说清楚：

| 文件 | 类型 | 状态 | 说明 |
|---|---|---|---|
| `docs/business-process/project.md` | 项目文档 | 已更新 | 模块/功能清单 |
| `.../features/order-create.md` | 功能文档 | diagrammed | 订单创建 |
| `.../features/order-create.drawio` | 流程图 | 已校验 | 可手动编辑 |

再补充：关键业务结论、未确认问题、下一步建议、建议的 git 提交信息。不要只丢文件路径；用几句话说明这次分析发现了什么。

## 常见失败处理

- **没 git**：用用户指定的变更文件 + 迭代文档；不能自动 stale，明确说明。
- **没 drawio-skill**：核心生成/同步仍可用；跳过 `validate.py`/导出/HTML 预览，用自带 `check` 和 SVG 预览。
- **没 draw.io CLI**：交付 `.drawio` + SVG 预览；请用户用 draw.io 打开；不要因此阻塞。
- **仓库太大**：初始化只做清单；按模块/功能分批；扫描脚本会截断并提示。
- **已有非本技能文档**：不覆盖；先读、询问迁移/续做。
- **同功能已有分析**：读后增量更新；`analyzing` 视为未完成；不重复从零生成。
- **手工编辑冲突**：保留手工几何/样式/标签；冲突写报告；默认不删除节点；`--prune` 需明确要求。
- **业务边界不清/动态代码**：写入"未确认问题/假设"，请用户确认；不臆造。
- **迭代文档非文本**：先用运行时文档工具读取/转换；不可读则请用户给关键需求。
- **monorepo**：每个包/服务独立 docs root；跨项目组合索引不在本技能范围。
- **多人协作**：一人一功能；生成块可重跑；合并冲突后先解 frontmatter/文档，再 `index_status.py --update`。

## References

| 文件 | 何时读 |
|---|---|
| `references/workflow-init.md` | 初始化、项目扫描、模块/功能识别、确认 |
| `references/workflow-stock.md` | 单功能/模块存量分析、质量准则、交付 |
| `references/workflow-incremental.md` | 迭代文档 + git diff、计划、同步、迭代记录 |
| `references/document-templates.md` | 文档章节、frontmatter 字段、状态、命名 |
| `references/flow-model-schema.md` | 流程图模型字段、布局、同步元数据 |
| `references/drawio-integration.md` | drawio-skill 发现、校验、导出、预览、XML 规则 |
| `references/persistence-and-batching.md` | 断点续做、批量、定时、token、协作 |

模板在 `assets/templates/`；完整示例在 `assets/examples/example-feature.md` 和同名 `.drawio`。
