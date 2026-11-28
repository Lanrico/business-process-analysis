---
bpa_schema: bpa/feature/v1
bpa_feature: order-create
bpa_name: 订单创建
bpa_module: orders
bpa_status: diagrammed
bpa_last_started: 2026-11-20
bpa_last_analyzed: 2026-11-20
bpa_last_iteration: baseline
bpa_baseline: example-baseline
bpa_code_refs:
  - app/api/orders.py
  - app/services/order_service.py
  - app/services/inventory_service.py
  - app/models.py
bpa_diagram: example-feature.drawio
bpa_summary: 买家提交商品清单后，校验商品与库存、计算金额、预占库存并创建待支付订单
---

# 订单创建

> 示例说明：这是一个完整格式示例，代码路径来自 MiniShop 测试项目；实际使用时替换为你的项目路径和业务内容。配套文件：`example-feature.drawio`、`example-feature.preview.svg`。

> 买家提交商品清单；订单服务校验商品与库存、计算金额、预占库存，并创建一笔待支付订单。

## 1. 业务目标

- 解决的问题：把买家的购买意图固化成可支付、可履约的订单。
- 业务价值：交易入口；库存和支付都依赖它。
- 不包含的范围：支付扣款、发货/履约、优惠券（当前版本没有）。

## 2. 触发方式与入口

| 类型 | 入口 | 说明 |
|---|---|---|
| HTTP | `POST /orders` | 买家/前端提交 `customer_id` 和商品行 |
| 服务调用 | `order_service.create_order` | 其他内部流程复用 |

## 3. 参与角色

| 角色/系统 | 职责 | 是否外部 |
|---|---|---|
| 买家 | 提交商品与数量 | 是 |
| 订单服务 | 校验、计算、创建订单、预占库存 | 否 |
| 商品目录/库存 | 提供商品价格、有效性和库存 | 否 |
| 支付模块 | 后续支付（不在本功能内） | 否 |

## 4. 前置条件

- [ ] 请求包含至少一个商品行，数量为正整数。
- [ ] 商品存在且处于可售状态。
- [ ] 商品库存足够。
- [ ] 商品行数不超过 `settings.max_items_per_order`。

## 5. 主流程

1. **校验商品行**：非空、数量/商品 ID 合法、无重复商品（`app/services/order_service.py:58`）。
2. **加载商品**：按商品 ID 批量读取商品（`app/services/order_service.py:113`）。
3. **校验商品状态**：商品必须存在且 `active`（`app/services/order_service.py:118`）。
4. **校验库存**：每个商品库存 ≥ 购买数量（`app/services/order_service.py:126`）。
5. **计算金额**：按商品单价 × 数量求和，保留 2 位小数（`app/services/order_service.py:133`）。
6. **创建订单**：状态 `PENDING`，写入订单和订单行（`app/services/order_service.py:38`）。
7. **预占库存**：写 `StockReservation`，扣减 `Product.stock`（`app/services/order_service.py:44`）。
8. **提交事务并返回**：返回订单 ID、状态和金额（`app/api/orders.py:24`）。

## 6. 决策规则

| 条件 | 结果 | 依据 |
|---|---|---|
| 商品行为空 | 拒绝：order must contain at least one item | `order_service.py:59` |
| 商品行数超过 20 | 拒绝：order exceeds max items | `order_service.py:61` |
| 数量 ≤ 0 或商品 ID ≤ 0 | 拒绝：invalid product_id or quantity | `order_service.py:68` |
| 同一商品重复出现 | 拒绝：duplicate product in order | `order_service.py:70` |
| 商品不存在 | 拒绝：product not found | `order_service.py:120` |
| 商品未上架 | 拒绝：product is not active | `order_service.py:122` |
| 库存不足 | 拒绝：insufficient stock | `order_service.py:128` |

## 7. 异常与补偿

| 异常/失败 | 系统行为 | 补偿/后续 |
|---|---|---|
| 任一校验失败 | 抛 `OrderError`，HTTP 400；不创建订单、不预占库存 | 无 |
| 数据库写入失败 | 事务未提交，订单/订单行/预占不落库 | 依赖事务回滚 |
| 并发下单导致超卖 | 当前只在内存中比较库存，没有行锁/条件更新 | ⚠ 待确认（见未确认问题） |

## 8. 状态与数据变化

| 实体 | 变化前 | 变化后 | 触发点 |
|---|---|---|---|
| Order | 不存在 | `PENDING` | 创建订单 |
| StockReservation | 不存在 | 新增未释放记录 | 预占库存 |
| Product.stock | 原库存 | 原库存 − 购买数量 | 预占库存 |

**写入：** Order、OrderItem、StockReservation、Product.stock  
**读取：** Product（价格/状态/库存）、settings.max_items_per_order

## 9. 外部依赖

| 依赖 | 用途 | 失败时 |
|---|---|---|
| 无（支付在后续流程） | — | — |

## 10. 代码地图

| 位置 | 作用 |
|---|---|
| `app/api/orders.py:22-40` | `POST /orders` 入口 |
| `app/services/order_service.py:26-56` | `create_order` 主流程 |
| `app/services/order_service.py:58-75` | 商品行校验 |
| `app/services/order_service.py:112-135` | 商品/库存/金额 |
| `app/models.py:35-75` | Order/OrderItem |
| `app/models.py:91-99` | StockReservation |

## 11. 未确认问题与假设

- [ ] 是否校验 `customer_id` 真实存在？当前代码没有查询用户表。
- [ ] 并发下单如何防止超卖？当前是“读库存 → 比较 → 扣减”，没有行锁/乐观锁，存在竞态。
- [ ] 下单是否要求幂等键？当前同一个请求重复提交会创建多笔订单。
- [ ] 商品价格为 0 时是否允许下单？当前没有显式拒绝。
- [ ] 订单过期时间 `order_expire_minutes=30` 是否对所有订单生效？

## 12. 变更历史

| 迭代 | 日期 | 变更 |
|---|---|---|
| baseline | 2026-11-20 | 首次分析：基础下单、库存预占、金额计算 |

## 13. 流程图

[订单创建流程图](example-feature.drawio)

<details>
<summary>流程图模型（脚本使用，通常无需手改）</summary>

<!-- bpa:flow-model:start -->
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
    {"id": "load", "label": "加载商品/校验状态", "type": "process", "lane": "order", "row": 2},
    {"id": "stock_ok", "label": "库存充足？", "type": "decision", "lane": "order", "row": 3},
    {"id": "calc", "label": "计算订单金额", "type": "process", "lane": "order", "row": 4},
    {"id": "create", "label": "创建 PENDING 订单", "type": "process", "lane": "order", "row": 5},
    {"id": "reserve", "label": "预占库存/扣减库存", "type": "process", "lane": "inventory", "row": 6},
    {"id": "success", "label": "订单创建成功", "type": "end", "lane": "customer", "row": 7},
    {"id": "reject", "label": "拒绝下单", "type": "end", "lane": "customer", "row": 5, "status": "exception"}
  ],
  "edges": [
    {"id": "e1", "from": "start", "to": "validate"},
    {"id": "e2", "from": "validate", "to": "load"},
    {"id": "e3", "from": "load", "to": "stock_ok"},
    {"id": "e4", "from": "stock_ok", "to": "calc", "label": "是"},
    {"id": "e5", "from": "stock_ok", "to": "reject", "label": "否", "kind": "exception"},
    {"id": "e6", "from": "calc", "to": "create"},
    {"id": "e7", "from": "create", "to": "reserve"},
    {"id": "e8", "from": "reserve", "to": "success"}
  ]
}
```
<!-- bpa:flow-model:end -->

</details>

## 14. 关联

- 所属模块：[订单](../module.md)
- 相关功能：[订单取消](order-cancel.md)（待分析）、[超时订单过期](order-expire.md)（待分析）
- 相关迭代：baseline
