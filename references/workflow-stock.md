# 存量分析：按功能梳理业务流程

目标：针对一个模块或功能，从代码中还原**业务上实际发生了什么**，写成可读文档和可编辑流程图，并留下可增量更新的状态。

## 何时读

用户说“分析某个功能/模块的业务流程”“给这个功能出个流程图”“把订单创建讲清楚”，或有一个 `todo`/`stale` 功能要处理。

## 前置

- 已完成初始化；至少有一份 `project.md` 和对应模块文档。
- 用户已选范围（整个项目/模块/功能）。整个项目不要一次深挖所有功能。
- 已确认功能边界（或在本步骤先确认）。

## 步骤

### 1. 选范围与续做检查

```bash
python scripts/index_status.py --root docs/business-process --json
python scripts/index_status.py --root docs/business-process --next --json [--check-git]
```

- 有 `analyzing` 的功能优先续做；读现有文档，不要从零重写。
- 已有 `diagrammed` 且 baseline 未变化的功能，不要重复分析；用户要求刷新时再进入“校验/刷新”。
- 一次只做一个功能（或用户明确指定的小批量），完成后更新状态再继续。

### 2. 找入口并确认功能边界

从这些地方找：

- HTTP 路由/控制器/视图（`app/api/`、`routes/`、`controllers/`）。
- 服务/领域层（业务规则通常在这里，不在 controller）。
- 定时任务/队列消费者/CLI 命令。
- 领域模型的状态/方法（状态机、校验、副作用）。
- 配置开关/特性开关（会改变业务行为）。

**确认边界**：这个功能从哪个触发开始，到哪里算结束？哪些是上游/下游，不在本次范围？把候选入口和边界发给用户确认，尤其是：

- 一个功能跨多个 endpoint（例如“退款”包含退款接口 + 回调 + 库存释放）。
- 多个功能共享一个入口（例如 `POST /orders` 同时涉及下单和优惠券）。
- 入口是内部调用/定时任务，没有明显 HTTP 路径。

### 3. 追业务流程（不是代码调用链）

从入口往后追，回答这些问题：

1. **谁触发**：用户/运营/外部系统/定时器？
2. **前置条件**：登录、权限、实体状态、库存、余额、配置？
3. **主流程**：按业务动作顺序，系统做了什么、产生什么结果？
4. **决策**：在哪些点分支？条件是什么？每个分支的结果？
5. **异常/补偿**：失败、超时、重复请求、并发、外部依赖失败时怎么处理？
6. **状态/数据**：哪些实体状态变了？写了什么、读了什么？
7. **外部依赖**：支付、短信、对象存储、仓库、第三方 API；失败时怎么办？
8. **边界/未知**：代码看不出来的业务约定，标“待确认”。

追踪时注意：

- 不要只读 controller；业务规则常在 service/domain/model 里。
- 检查异常处理器、中间件、装饰器、信号/钩子、后台任务。
- 检查配置开关和常量；同一个接口在不同配置下可能走不同分支。
- 检查幂等/重试/锁/事务；这些是业务语义。
- 不要假设注释和实现一致；以代码路径为准，注释只作线索。

### 4. 用业务语言写文档

从 `assets/templates/feature.md` 复制到：

```text
docs/business-process/modules/<m>/features/<feature-slug>.md
```

frontmatter 填：

```yaml
bpa_schema: bpa/feature/v1
bpa_feature: <slug>
bpa_name: <功能名>
bpa_module: <模块 slug>
bpa_status: analyzing        # 开始时；完成后改 documented/diagrammed
bpa_last_started: <今天>
bpa_last_analyzed: <今天>
bpa_last_iteration: <当前迭代标签或 baseline>
bpa_baseline: <git short SHA>
bpa_code_refs: [<入口>, <服务>, <模型>, <任务>]
bpa_diagram: <slug>.drawio
bpa_summary: <一句话>
```

写文档时：

- **主流程**用业务动作，不写 `controller -> service -> repo`。
- 每个关键步骤/规则给 `path:line`；行号会漂移，路径是主，行号是辅。
- **决策规则**用 if/then 表；写清楚“拒绝/通过/走另一分支”的结果。
- **异常与补偿**单独列；没有补偿就写“无”，不要省略。
- **状态与数据**写业务实体和状态，不写 SQL。
- **代码地图**给入口、服务、模型、外部调用、任务。
- **未确认问题**诚实写；不要为了完整而编造。
- **变更历史**记录本次分析；如果是续做/刷新，加一行。

### 5. 写流程图模型

在文档末尾 `<!-- bpa:flow-model:start -->` 块里：

- `kind: feature`；必须有 `start` 和 `end`。
- 主流程节点用 `process`；判断用 `decision`；输入/输出用 `io`；子流程用 `subprocess`；异常结束用 `end` + `status: exception`。
- 2 个以上角色/系统时用 `lanes`；否则不用。
- 决策出边必须有标签（是/否、成功/失败）。
- 异常路径用 `kind: exception`（红色虚线）。
- 节点控制在 15-20 个以内；超过就拆子流程或拆功能。
- 用 `row`/`col` 控制布局；复杂回边可用 `x`/`y` 或 `points`。
- 图里的步骤要和文档“主流程”一致；不要图上一套、文档一套。

最小示例见 `references/flow-model-schema.md` 或 `assets/templates/feature.md`。

### 6. 渲染与校验

```bash
python scripts/render_flow.py check docs/business-process/modules/<m>/features/<f>.md
python scripts/render_flow.py render docs/business-process/modules/<m>/features/<f>.md \
  --svg-preview docs/business-process/modules/<m>/features/<f>.preview.svg
```

- `check` 报错先修模型；warning 逐条判断（孤立节点、判断缺标签、链接不存在）。
- 装了 drawio-skill：`python <drawio-skill>/scripts/validate.py <f>.drawio`。
- 有 draw.io CLI：导出草稿 PNG 目检；重点看重叠、线穿节点、文字截断、决策分支。两轮修不好就交给用户/手工调，不要无限循环。
- 没有 CLI：看 SVG 预览或请用户用 draw.io 打开；不要因为无法目检就跳过结构校验。

### 7. 更新模块/项目

1. 模块流程模型里给该功能加 `link: features/<f>.drawio`，状态改 `diagrammed`（或 `documented` 如果图暂缺）。
2. 如果新增了功能节点，加入模块模型；如果是新模块，加入项目模型。
3. 更新项目/模块文档的“业务主线/模块概览”（只写必要的一句，不要复制功能文档）。
4. 更新 frontmatter 状态/日期/迭代/基线。
5. 跑：

```bash
python scripts/index_status.py --root docs/business-process --update --check
```

### 8. 交付与评审

给用户：

- 功能文档链接、流程图链接、SVG 预览（如有）。
- 3-5 条关键业务结论（不是文件清单）。
- 未确认问题/假设。
- 建议的下一步（继续哪个功能/模块）。
- 建议的 git 提交信息（不自动提交）。

请用户评审或直接编辑。用户改完后：

- 只改相关文档/模型；
- 改结构后 `sync` 图，不要直接覆盖手改；
- 重新跑 `index_status.py --update --check`。

## 分析质量准则

### 业务 vs 技术

| 技术写法 | 业务写法 |
|---|---|
| `create_order` 调 `reserve_stock` | 下单时先预占库存，防止超卖 |
| `raise OrderError` | 库存不足时拒绝下单，返回缺货提示 |
| `status = PAID` | 支付成功后订单变为已支付 |
| `retry(3)` | 外部调用失败重试 3 次，仍失败则... |

### 证据

- 关键步骤/规则有 `path:line` 或函数名。
- 推断的内容标“推断”；代码与注释冲突时以代码为准并记录冲突。
- 不知道的分支写“未确认”，不要猜。

### 完整性

- 主流程、决策、异常、状态、数据、外部依赖都要有。
- 只读接口也要写清权限/过滤条件/空结果。
- 后台任务要写触发频率、幂等、失败处理。
- 有资金/库存/权限的功能，优先分析。

### 常见坑

- 把 controller 的每个方法当一个功能。
- 只写 happy path，漏异常/补偿/并发。
- 把技术调用翻译成业务步骤（“调用 X 服务”不是业务结果）。
- 漏掉配置开关导致的另一条业务分支。
- 把注释/文档当实现，没读代码。
- 为了图好看编造不存在的步骤。

## 交付前检查

- [ ] 功能边界和用户确认过。
- [ ] 文档章节完整，关键处有代码引用。
- [ ] 流程图有开始/结束/判断/异常；决策边有标签。
- [ ] 图和文档主流程一致。
- [ ] `render_flow.py check` 通过；drawio 校验无 error。
- [ ] 模块/项目模型链接和状态已更新。
- [ ] `index_status.py --update --check` 无断链。
- [ ] 变更历史/日期/基线已更新。
- [ ] 未确认问题已列出。
