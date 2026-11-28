---
bpa_schema: bpa/iteration/v1
bpa_iteration: <YYYY-MM>
bpa_date: <YYYY-MM-DD>
bpa_base: <base-sha>
bpa_head: <head-sha>
bpa_features:
  - <feature-slug>
---

# <YYYY-MM> 迭代：<迭代主题>

## 1. 输入

- 迭代需求文档：`<path>`
- 代码变更范围：`<base>..<head>` / `<PR/MR 链接>`
- 其他上下文：<设计稿/工单/会议结论>

## 2. 变更范围

```text
<git diff --stat 摘要>
```

## 3. 受影响功能与结论

| 功能 | 变更类型 | 依据（需求/代码） | 文档更新 | 流程图更新 | 结论 |
|---|---|---|---|---|---|
| <module/feature> | 新增/修改/废弃 | <path:line / 需求章节> | <章节> | <节点/边> | <已更新/待确认> |

## 4. 未覆盖变更

- <改了代码但未匹配到功能/文档的点>
- <需要后续确认的点>

## 5. 决策与风险

- 决策：
- 风险/兼容性：
- 回滚/补偿：

## 6. 后续

- [ ] <待确认问题>
- [ ] <需要补分析的功能>
