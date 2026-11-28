---
bpa_schema: bpa/feature/v1
bpa_feature: <feature-slug>
bpa_name: <功能名>
bpa_module: <module-slug>
bpa_status: todo
bpa_last_started: <YYYY-MM-DD>
bpa_last_analyzed: <YYYY-MM-DD>
bpa_last_iteration: baseline
bpa_baseline: <git-short-sha>
bpa_code_refs:
  - <path/to/entry.py>
  - <path/to/service.py>
bpa_diagram: <feature-slug>.drawio
bpa_summary: <一句话说明这个功能做什么>
---

# <功能名>

> 一句话说明：谁在什么场景下，通过这个功能得到什么业务结果。

## 1. 业务目标

- 解决的问题：
- 业务价值：
- 不包含的范围：

## 2. 触发方式与入口

| 类型 | 入口 | 说明 |
|---|---|---|
| HTTP | `<METHOD> <path>` | <谁调用> |
| 事件/消息 | <topic/event> | <何时触发> |
| 定时任务 | <task/command> | <频率> |
| CLI/管理后台 | <command/route> | <谁使用> |

## 3. 参与角色

| 角色/系统 | 职责 | 是否外部 |
|---|---|---|
| <客户/运营/订单系统/支付网关> | <做什么> | 是/否 |

## 4. 前置条件

- [ ] <必须已登录/已存在某实体/满足某状态>
- [ ] <外部依赖可用>
- [ ] <配置/开关已开启>

## 5. 主流程

用业务语言按顺序写，不要写代码调用链；关键步骤后给 `path:line`。

1. **<步骤名>**：<业务动作与结果>（`path:line`）
2. **<步骤名>**：<业务动作与结果>（`path:line`）
3. **<步骤名>**：<业务动作与结果>（`path:line`）

## 6. 决策规则

| 条件 | 结果 | 依据 |
|---|---|---|
| <条件 1> | <通过/拒绝/走另一分支> | `path:line` |
| <条件 2> | <...> | `path:line` |

## 7. 异常与补偿

| 异常/失败 | 系统行为 | 补偿/后续 |
|---|---|---|
| <校验失败> | <拒绝并返回什么> | <无/重试/人工> |
| <外部调用超时> | <重试/降级/失败> | <回滚/补偿> |
| <并发冲突> | <加锁/幂等/拒绝> | <...> |

## 8. 状态与数据变化

| 实体 | 变化前 | 变化后 | 触发点 |
|---|---|---|---|
| <Order> | <PENDING> | <PAID> | <支付回调> |

**写入：**

- <Order/OrderItem/库存/流水/审计日志>

**读取：**

- <商品/价格/库存/配置/用户>

## 9. 外部依赖

| 依赖 | 用途 | 失败时 |
|---|---|---|
| <支付网关/短信/对象存储> | <做什么> | <重试/降级/报错> |

## 10. 代码地图

| 位置 | 作用 |
|---|---|
| `<path:line>` | 入口/路由 |
| `<path:line>` | 业务服务 |
| `<path:line>` | 领域模型/状态 |
| `<path:line>` | 外部调用/任务 |

## 11. 未确认问题与假设

- [ ] <代码里看不出来的业务约定>
- [ ] <文档与实现可能不一致的点>
- [ ] <动态配置/反射导致无法静态确认的分支>

## 12. 变更历史

| 迭代 | 日期 | 变更 |
|---|---|---|
| baseline | <YYYY-MM-DD> | 首次分析 |

## 13. 流程图

[<功能名>流程图](<feature-slug>.drawio)

<details>
<summary>流程图模型（脚本使用，通常无需手改）</summary>

<!-- bpa:flow-model:start -->
```json
{
  "schema": "bpa/flow/v1",
  "kind": "feature",
  "title": "<功能名>",
  "lanes": [
    {"id": "actor", "label": "<角色>"}
  ],
  "nodes": [
    {"id": "start", "label": "<触发动作>", "type": "start", "lane": "actor", "row": 0},
    {"id": "step1", "label": "<业务步骤>", "type": "process", "row": 1},
    {"id": "decision1", "label": "<判断条件>？", "type": "decision", "row": 2},
    {"id": "success", "label": "<成功结果>", "type": "end", "row": 3},
    {"id": "reject", "label": "<失败/异常结果>", "type": "end", "row": 3, "status": "exception"}
  ],
  "edges": [
    {"id": "e1", "from": "start", "to": "step1"},
    {"id": "e2", "from": "step1", "to": "decision1"},
    {"id": "e3", "from": "decision1", "to": "success", "label": "是"},
    {"id": "e4", "from": "decision1", "to": "reject", "label": "否", "kind": "exception"}
  ]
}
```
<!-- bpa:flow-model:end -->

</details>

## 14. 关联

- 所属模块：[<模块名>](../module.md)
- 相关功能：<链接到相关 feature 文档/图>
- 相关迭代：<iterations/...>
