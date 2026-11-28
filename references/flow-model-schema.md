# 流程图模型（flow-model）规范

流程图模型是文档里的结构化 JSON，`render_flow.py` 用它生成/同步 `.drawio`。它只描述**业务结构**（步骤、判断、角色、异常），不描述像素。

## 位置

项目/模块/功能文档末尾：

```markdown
<details>
<summary>流程图模型（脚本使用，通常无需手改）</summary>

<!-- bpa:flow-model:start -->
```json
{ ... }
```
<!-- bpa:flow-model:end -->

</details>
```

- 一个文档只放一个模型。
- 必须是合法 JSON（无注释、无尾逗号、双引号）。
- 独立调试时可把模型存成 `.json`，`render_flow.py` 也接受。

## 顶层字段

```json
{
  "schema": "bpa/flow/v1",
  "kind": "feature",
  "title": "订单创建",
  "subtitle": "功能流程 · 2026-11",
  "direction": "TB",
  "lanes": [],
  "nodes": [],
  "edges": []
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema` | 是 | 固定 `bpa/flow/v1` |
| `kind` | 是 | `feature` / `module` / `project` |
| `title` | 是 | 图标题 |
| `subtitle` | 否 | 副标题（迭代/状态） |
| `direction` | 否 | `TB`（默认）/`LR`；当前布局以 TB 为主 |
| `lanes` | 否 | 泳道；2+ 角色/系统时用 |
| `nodes` | 是 | 节点 |
| `edges` | 否 | 边 |

- `feature`：必须有 `start` 和 `end`。
- `module`：功能地图，节点通常是 `feature`；不要求 start/end。
- `project`：模块总览，节点通常是 `module`/`actor`/`external`；不要求 start/end。

## lanes

```json
"lanes": [
  {"id": "customer", "label": "买家"},
  {"id": "order", "label": "订单服务"}
]
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | ASCII ID；节点用 `lane` 引用 |
| `label` | 是 | 显示名 |
| `width` | 否 | 最小宽度（像素） |

没有 lanes 时，节点按普通流程纵向排列；有 lanes 时，节点放进对应泳道。

## nodes

```json
{
  "id": "stock_ok",
  "label": "库存充足？",
  "type": "decision",
  "lane": "order",
  "row": 3,
  "col": 0,
  "status": "normal",
  "description": "检查每个商品的可用库存"
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 稳定 ID，唯一；不能是 `0`/`1`；只允许字母/数字/`_`/`.`/`-` |
| `label` | 是 | 显示文本；可用 `\n` |
| `type` | 是 | 见下方类型表 |
| `lane` | 否 | 泳道 ID；有 lanes 时用 |
| `row` | 否 | 行（布局提示） |
| `col` | 否 | 列（布局提示） |
| `x` / `y` | 否 | 绝对坐标；优先级高于 row/col；会忽略 lane 父级 |
| `width` / `height` | 否 | 像素；默认按类型 |
| `status` | 否 | `normal`/`exception`/`todo`/`analyzing`/`stale`/`needs_review`/`deprecated`/`diagrammed`/`active`；影响颜色/虚线/后缀 |
| `link` | 否 | 相对**当前文档目录**的链接（项目图→模块图，模块图→功能图） |
| `description` | 否 | 鼠标悬停提示 |
| `style` | 否 | 原始 drawio style 覆盖（高级用法，尽量不用） |

### 节点类型

| type | 形状/用途 | 默认颜色 |
|---|---|---|
| `start` | 开始（椭圆） | 绿 |
| `end` | 结束（椭圆） | 绿；异常结束加 `status: exception` |
| `process` | 业务步骤（矩形） | 蓝 |
| `decision` | 判断（菱形） | 黄 |
| `io` | 输入/输出（平行四边形） | 橙 |
| `subprocess` | 子流程（矩形） | 紫 |
| `note` | 备注（note 形状） | 灰 |
| `module` | 模块（大圆角框，项目图用） | 蓝 |
| `feature` | 功能（小框，模块图用） | 白/蓝 |
| `actor` | 角色（圆角框） | 灰 |
| `external` | 外部系统（虚线框） | 灰 |

`module`/`feature` 节点会根据 `status` 自动加后缀（“（待分析）”“（已过期）”等），并把颜色改成灰/橙/淡出。不要在 `label` 里重复加这些后缀。

## edges

```json
{
  "id": "e4",
  "from": "stock_ok",
  "to": "reject",
  "label": "否",
  "kind": "exception",
  "points": [[420, 520], [420, 560]]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 否 | 稳定 ID；不写会自动生成；同步按它匹配 |
| `from` / `to` | 是 | 节点 ID；必须存在 |
| `label` | 否 | 边标签；判断出边必须有（是/否、成功/失败） |
| `kind` | 否 | `normal`（实线）/`exception`（红虚线）/`async`（灰虚线） |
| `points` | 否 | 手工拐点 `[x, y]` 列表（页面坐标）；复杂回边用 |

- 判断节点的出边：至少 2 条，带标签；`否/失败/异常` 建议 `kind: exception`。
- 自环会警告；尽量避免。
- 回边（目标在源上方）会自动绕右侧；可用 `points` 调整。

## 布局优先级

1. `x`/`y`：绝对坐标，完全手动。
2. `row`/`col`：网格提示；`row` 控制纵向层，`col` 控制横向位置。
3. 自动：按拓扑 rank 排行，按模型顺序分列。

建议：

- 功能图：显式给 `row`（主流程每步一行），`col` 用于判断分支左右。
- 模块图/项目图：1-2 行，显式 `row`/`col` 比自动好看。
- 2+ 角色用 lanes；lane 内节点 `row` 对齐业务阶段。
- 不要超过 15-20 个节点；超了拆子流程/拆功能。

## 渲染/同步元数据（脚本用）

生成的 `.drawio` 会带：

- `data-model-id`：模型 ID；同步匹配用。
- `data-model-type`：节点/边类型。
- `data-source-label`：上次生成的标签；用于检测手工改标签。
- `data-source-style`：上次生成的样式；用于检测手工改样式。
- `data-status`：状态（含 `removed`）。
- `data-bpa-model-hash`：模型哈希；`--if-changed` 用。
- 节点 cell ID：`n-<id>`；边：`e-<id>`；泳道：`lane-<id>`。

不要手工改这些属性；要改结构请改文档模型再 `sync`。

## 同步语义

`python scripts/render_flow.py sync <doc> <drawio> [-o out] [--prune]`：

| 情况 | 行为 |
|---|---|
| 模型/图节点同 ID | 保留图的位置/样式；标签按“上次生成值”判断是否手工改 |
| 用户改了标签，模型没改 | 保留用户标签 |
| 用户改了标签，模型也改 | 保留用户标签 + 报告 conflict |
| 用户改了样式，类型没变 | 保留用户样式 |
| 类型变了 | 更新形状 + 报告 type conflict |
| 模型新增节点 | 加到同 lane/画布下方；可能需要手工调布局 |
| 模型删除节点 | 默认淡显（`data-status=removed`）；`--prune` 才删 |
| 用户手工新增 cell | 保留，不纳入模型（除非 `export` 吸收） |
| 模型未变 | `--if-changed` 可跳过写文件 |

**默认输出** `<existing>.updated.drawio`，先校验/预览再替换；`--in-place` 只在用户确认后使用。

## 校验

```bash
python scripts/render_flow.py check <doc.md|model.json>
python scripts/render_flow.py check <diagram.drawio>
```

会检查：schema/kind/title、ID 唯一/合法、边端点存在、feature 有 start/end、判断出边/标签、孤立节点、lane 引用、link 目标、drawio XML 结构/悬空边/几何。

`check` 的 warning 不一定是错，但交付前逐条判断；`--strict` 让 warning 也失败。

## 完整示例

```json
{
  "schema": "bpa/flow/v1",
  "kind": "feature",
  "title": "订单创建",
  "subtitle": "功能流程 · baseline",
  "lanes": [
    {"id": "customer", "label": "买家"},
    {"id": "order", "label": "订单服务"},
    {"id": "inventory", "label": "库存"}
  ],
  "nodes": [
    {"id": "start", "label": "提交订单", "type": "start", "lane": "customer", "row": 0},
    {"id": "validate", "label": "校验商品行", "type": "process", "lane": "order", "row": 1},
    {"id": "stock_ok", "label": "库存充足？", "type": "decision", "lane": "order", "row": 2},
    {"id": "reserve", "label": "预占库存", "type": "process", "lane": "inventory", "row": 3},
    {"id": "success", "label": "订单创建成功", "type": "end", "lane": "customer", "row": 4},
    {"id": "reject", "label": "拒绝下单", "type": "end", "lane": "customer", "row": 3, "status": "exception"}
  ],
  "edges": [
    {"id": "e1", "from": "start", "to": "validate"},
    {"id": "e2", "from": "validate", "to": "stock_ok"},
    {"id": "e3", "from": "stock_ok", "to": "reserve", "label": "是"},
    {"id": "e4", "from": "stock_ok", "to": "reject", "label": "否", "kind": "exception"},
    {"id": "e5", "from": "reserve", "to": "success"}
  ]
}
```

## 反模式

- 用图描述代码调用链（controller → service → repo）。
- 一个功能塞 30+ 节点；应该拆子流程/拆功能。
- 判断节点只有一个出边，或出边没标签。
- 只画 happy path，没有异常。
- 用 `x`/`y` 把所有节点钉死，导致后续无法自动布局；优先 `row`/`col`。
- 模型和正文主流程不一致。
- 手工改 `.drawio` 结构但不改模型，下次同步又回来。
