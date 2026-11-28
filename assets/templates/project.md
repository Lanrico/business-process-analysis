---
bpa_schema: bpa/project/v1
bpa_root: docs/business-process
bpa_language: zh-CN
bpa_status: inventory
bpa_last_updated: <YYYY-MM-DD>
bpa_baseline: <git-short-sha>
bpa_diagram: project-flow.drawio
---

# <项目名> 业务全景

> 一句话说明：这个项目为谁、解决什么业务问题。

## 1. 项目背景

- 业务定位：
- 主要用户/客户：
- 当前阶段（新项目/成长期/维护期）：
- 代码库范围（单仓/多包，分析的包/服务）：

## 2. 技术栈与运行形态

| 项 | 内容 |
|---|---|
| 语言/框架 | <例如 Python/FastAPI、TypeScript/NestJS> |
| 数据存储 | <数据库/缓存/搜索> |
| 异步/定时 | <队列/worker/cron> |
| 外部依赖 | <支付、短信、对象存储等> |
| 部署形态 | <单体/多服务/Serverless> |

## 3. 业务模块与功能清单

<!-- bpa:inventory:start -->
<!-- 自动生成，请勿手工编辑；运行 scripts/index_status.py --update 刷新 -->
<!-- bpa:inventory:end -->

## 4. 业务主线

用业务语言描述跨模块的主流程（例如：下单 → 支付 → 履约 → 售后），标出关键状态和跨模块交接点。不要写代码调用链。

1. <主线步骤 1>
2. <主线步骤 2>
3. <主线步骤 3>

## 5. 外部系统与边界

| 外部系统/角色 | 交互内容 | 边界/假设 |
|---|---|---|
| <支付网关> | <扣款/退款回调> | <不在本项目实现> |

## 6. 分析约定

- 模块按业务域划分，不按代码目录。
- 功能按可观察的业务结果划分，不按单个 endpoint。
- 关键结论给代码位置；推断内容标“推断/待确认”。
- 本项目文档根目录：`docs/business-process/`；默认中文。

## 7. 变更记录

| 日期 | 迭代 | 变更 |
|---|---|---|
| <YYYY-MM-DD> | baseline | 初始化项目/模块/功能清单 |

## 8. 流程图

[项目业务总览图](project-flow.drawio)

<details>
<summary>流程图模型（脚本使用，通常无需手改）</summary>

<!-- bpa:flow-model:start -->
```json
{
  "schema": "bpa/flow/v1",
  "kind": "project",
  "title": "<项目名> 业务总览",
  "nodes": [
    {
      "id": "<module-slug>",
      "label": "<模块名>",
      "type": "module",
      "status": "active",
      "link": "modules/<module-slug>/module-flow.drawio",
      "description": "<模块一句话职责>"
    }
  ],
  "edges": []
}
```
<!-- bpa:flow-model:end -->

</details>
