# 初始化：项目业务盘点

目标：不深挖单个功能，先建立一套能持续维护的骨架——项目文档、模块文档、术语表、项目总览图和模块功能图，让后续存量/增量分析有地方落。

## 何时读

用户说“初始化/盘点这个项目”“先看看有哪些业务模块/功能”“建立项目业务文档”，或 `docs/business-process/project.md` 不存在时。

## 前置

- 确认要分析的仓库根目录；monorepo 先确认包/服务范围。
- 检查是否已有 `docs/business-process/`：
  - 有 `project.md` 且 `bpa_schema: bpa/project/v1` → 续做，不要重建。
  - 有目录但格式不同 → 停下来问用户：迁移、另选目录，还是只读参考。
- Python 3、可选 git/drawio-skill。

## 步骤

### 1. 扫描仓库（只收集证据）

```bash
python scripts/scan_project.py --root <repo> --json
# 需要人读摘要时：
python scripts/scan_project.py --root <repo> --markdown
```

输出里有：manifest、语言统计、一级目录、README 摘录、git 分支/HEAD、候选入口（HTTP/CLI/job/event/model）及置信度。

**注意：脚本不替你做业务判断。** 候选入口只是证据；一个功能可能对应多个入口，也可能没有明显 HTTP 入口（定时任务、消息消费者、管理命令）。

### 2. 读项目背景

- README、`docs/`、`CONTRIBUTING`、部署/架构说明。
- manifest 里的项目名、依赖（框架/数据库/队列/支付 SDK）。
- 目录名和路由前缀，交叉验证业务域。

用 3-5 句话写清楚：项目为谁、解决什么问题、当前阶段、分析范围。

### 3. 识别业务模块

模块 = **业务域**，不是代码目录。判断标准：

- 有独立的业务目标和生命周期（订单、支付、库存、会员、结算）。
- 有自己的核心实体/状态（Order、Payment、StockReservation）。
- 有相对清晰的边界；跨模块通过接口/事件交互。
- 代码目录通常能提示，但不能直接照搬（`controllers/`、`services/`、`utils/` 不是模块）。

常见映射：

| 证据 | 可能是模块 |
|---|---|
| 路由前缀 `/orders`、`/payments` | 订单、支付 |
| 领域模型 `Order`、`Payment`、`Product` | 对应业务域 |
| 定时任务 `expire_orders`、`sync_inventory` | 订单/库存 |
| 后台 `/admin/orders` | 运营/订单，不是独立“admin 模块” |
| 外部 SDK `gateway`、`sms` | 集成点，通常归到使用它的业务模块 |

模块粒度控制在 3-10 个；太多说明拆细了，太少说明没拆开。不确定的标“待确认”，不要硬造。

### 4. 识别功能候选

功能 = 用户/系统可观察的**业务结果**，不是单个 endpoint，也不是一个 controller。

好的功能例子：

- 订单创建（可能跨 `POST /orders` + 库存预占 + 金额计算）
- 退款（跨退款接口 + 网关调用 + 库存释放）
- 仓库库存同步（定时任务）
- 支付回调入账（webhook + 幂等更新）

不好的例子：

- “OrderController”（技术层）
- “GET /orders/{id}”（单个接口，除非它本身就是业务能力）
- “数据库访问”（技术动作）

判断方法：

- 从入口追到业务结果：谁触发 → 系统做什么 → 产生什么可观察结果。
- 看状态变化/资金/库存/通知；这些通常是功能的核心。
- 同一实体的 CRUD 如果共享生命周期，可以合成一个功能；如果业务结果差异大（创建 vs 退款），拆开。
- 纯技术工具（日志、监控、健康检查）不列为业务功能。

给每个候选记录：模块、功能名、入口证据（`path:line`）、置信度、备注。置信度低或边界不清的，列给用户确认。

### 5. 建目录和文档

默认根目录 `docs/business-process/`。从模板复制：

```text
assets/templates/readme.md      -> docs/business-process/README.md
assets/templates/project.md     -> docs/business-process/project.md
assets/templates/module.md      -> docs/business-process/modules/<m>/module.md
assets/templates/glossary.md    -> docs/business-process/glossary.md
```

填 frontmatter：

- 项目：`bpa_schema`、`bpa_root`、`bpa_language`、`bpa_status: inventory`、`bpa_last_updated`、`bpa_baseline`（git short SHA；没有 git 就写日期/`working-tree`）。
- 模块：`bpa_module`、`bpa_name`、`bpa_summary`、`bpa_status: active`、`bpa_last_analyzed`、`bpa_baseline`、`bpa_diagram: module-flow.drawio`。
- 功能先不建 feature 文档；在模块流程模型里加 `type: feature` 节点，状态 `todo`。

### 6. 写项目/模块流程图模型

在 `project.md` 末尾 `<!-- bpa:flow-model:start -->` 块里写项目总览模型：

- `kind: project`；
- 模块节点 `type: module`，`link` 指向 `modules/<m>/module-flow.drawio`（相对 project.md）；
- 可加 `actor`/`external` 节点和跨模块主线边；
- 不要塞每个功能；功能在模块图里。

在 `module.md` 末尾写模块功能地图：

- `kind: module`；
- 每个功能一个 `type: feature` 节点；已分析的加 `link: features/<f>.drawio`，未分析的 `status: todo`；
- 可选功能间关系边（不要为了画图硬造）。

布局提示：给 `row`/`col` 能显著改善可读性；模块图/项目图通常 1-2 行就够。

### 7. 渲染、刷新索引、校验

```bash
python scripts/render_flow.py render docs/business-process/project.md
python scripts/render_flow.py render docs/business-process/modules/<m>/module.md
python scripts/index_status.py --root docs/business-process --update --check
```

- 若装了 drawio-skill：`python <drawio-skill>/scripts/validate.py <file.drawio>`。
- 若装了 draw.io CLI：导出草稿 PNG 目检（见 `drawio-integration.md`）；没有就看 SVG 预览或请用户打开。
- `index_status.py --check` 应无 error；warning 逐条处理。

### 8. 交给用户确认

不要直接进入深挖。给一张清单：

```text
模块（4）
- orders / 订单：订单创建、订单取消、订单查询、超时订单过期
- payments / 支付：支付发起、支付回调入账、退款
- inventory / 库存：库存查询、仓库库存同步
- catalog / 商品目录：商品列表/库存查询

功能（10）：2 个已分析，8 个待分析
待确认：
1. “支付发起”和“支付回调入账”是否算两个功能，还是合成“支付”？
2. “库存预占/释放”归订单还是库存模块？
```

请用户确认/调整：模块边界、功能粒度、优先级、先分析哪个。确认后更新模型和清单，再进入存量分析。

## 常见问题

- **项目很大**：初始化只做模块 + 功能候选，不要求每个功能都有文档；用 `todo` 标记，分批做。
- **没有明显路由**：从 CLI/定时任务/消息消费者/领域模型找入口；仍找不到就问用户核心业务是什么。
- **目录很技术化**：按路由前缀、领域模型、README 业务描述聚类，不要按 `controllers/services` 分模块。
- **一个模块只有 1 个功能**：可以接受；但如果大量模块只有一个功能，考虑合并模块。
- **重复/废弃代码**：在候选清单备注“疑似废弃”，让用户确认；不要直接写进正式清单。
- **没有 git**：`bpa_baseline` 写 `working-tree` 或日期；增量分析时要求用户给变更文件。

## 质量检查

- [ ] 每个模块有明确业务职责和边界，不是技术层。
- [ ] 每个功能是业务结果，不是单个 endpoint/controller。
- [ ] 每个功能至少有一个入口/证据；不确定的标“待确认”。
- [ ] 项目/模块文档 frontmatter 完整，索引表已生成。
- [ ] 项目图/模块图能解析，链接指向存在的文件。
- [ ] 初始化没有写深度功能分析（避免和后续存量分析重复）。
