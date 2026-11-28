---
bpa_schema: bpa/module/v1
bpa_module: <module-slug>
bpa_name: <模块名>
bpa_summary: <一句话职责>
bpa_status: active
bpa_last_analyzed: <YYYY-MM-DD>
bpa_baseline: <git-short-sha>
bpa_diagram: module-flow.drawio
---

# <模块名>

> 一句话说明这个模块对业务的价值。

## 1. 模块职责

- 负责：
- 不负责：
- 主要使用者/上游/下游：

## 2. 功能清单

<!-- bpa:inventory:start -->
<!-- 自动生成，请勿手工编辑；运行 scripts/index_status.py --update 刷新 -->
<!-- bpa:inventory:end -->

## 3. 模块内业务概览

用业务语言描述模块内的主要流程、状态和功能之间的关系。功能细节放到各自的 feature 文档，这里只留总览。

## 4. 与其他模块/外部系统的交互

| 对方 | 交互 | 触发/结果 |
|---|---|---|
| <模块/外部系统> | <调用/事件/数据> | <何时发生> |

## 5. 关键代码位置

| 位置 | 作用 |
|---|---|
| `<path>` | <入口/服务/模型/任务> |

## 6. 未确认问题

- [ ] <问题 1>
- [ ] <问题 2>

## 7. 流程图

[模块功能地图](module-flow.drawio)

<details>
<summary>流程图模型（脚本使用，通常无需手改）</summary>

<!-- bpa:flow-model:start -->
```json
{
  "schema": "bpa/flow/v1",
  "kind": "module",
  "title": "<模块名> 功能地图",
  "nodes": [
    {
      "id": "<feature-slug>",
      "label": "<功能名>",
      "type": "feature",
      "status": "todo"
    }
  ],
  "edges": []
}
```
<!-- bpa:flow-model:end -->

</details>
