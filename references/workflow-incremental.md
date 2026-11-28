# 增量分析：迭代文档 + git diff

目标：在新的迭代里，只更新受影响的功能文档/流程图，保留已有分析和用户手工编辑，留下可追溯的迭代记录。

## 何时读

用户给了一份迭代需求文档 + 代码变更范围（`base..head`、PR/MR、工作区改动），或说“这次迭代改了订单和退款，更新一下业务文档”。

## 输入

至少要有：

- **迭代需求文档**：`docs/iterations/...md`、PRD、issue、PR 描述、会议纪要。非 Markdown（PDF/DOCX）先用运行时文档工具读取/转换；不可读就请用户给关键需求。
- **代码变更范围**：`git diff <base>..<head>`、`git diff <base>...<head>`、PR/MR、或用户指定的文件列表。
- 已有分析文档/图（先跑 `index_status.py --json`）。

缺一个就停下来问；不要用“最近改动”猜。

## 步骤

### 1. 读现有分析索引

```bash
python scripts/index_status.py --root docs/business-process --json
python scripts/index_status.py --root docs/business-process --check-git --json
```

看：

- 哪些功能已有文档/图，状态是什么；
- `bpa_last_analyzed` / `bpa_last_iteration` 是否已经是本次迭代；
- `--check-git` 标出的 stale 功能；
- 现有 `bpa_code_refs`，作为变更文件映射的起点。

### 2. 取变更清单与 diff

```bash
git -C <repo> diff --name-status <base>..<head>
git -C <repo> diff --stat <base>..<head>
git -C <repo> diff <base>..<head> -- <relevant files>
```

- 先看文件清单，再按功能读相关 hunk；不要一上来读整个 diff。
- 纯格式化/重命名/依赖升级不等于业务变化；但可能影响代码引用，需要更新路径。
- 新增文件可能是新功能/新服务；删除文件可能是废弃功能；重命名要更新 `bpa_code_refs` 和代码地图。

### 3. 把变更映射到功能

按优先级：

1. **精确路径**：变更文件命中功能 frontmatter 的 `bpa_code_refs` 或文档“代码地图”里的路径。
2. **目录/模块**：变更在 `app/services/order_service.py`，看哪些功能引用该文件/该目录。
3. **符号/路由/任务名**：diff 里出现 `create_order`、`/orders`、`expire_unpaid_orders` 等，搜文档里的同名/近名。
4. **需求关键词**：迭代文档里的业务词（优惠券、退款窗口、库存）匹配功能名/章节。
5. **调用关系**：新增文件被现有功能 import/调用；或现有功能调用了变化的外部接口。

产出两张表：

**受影响功能**

| 功能 | 变更类型 | 依据（文件/需求） | 文档更新 | 流程图更新 | 待确认 |
|---|---|---|---|---|---|
| orders/order-create | 修改 | `order_service.py`, 迭代文档 §1 | 决策规则、数据变化 | 加“优惠券校验/折扣”节点 | 0 元单是否允许 |
| payments/payment-refund | 修改 | `config.py`, 迭代文档 §2 | 前置条件、决策规则 | 窗口 7→14 天 | 退款后券是否退回 |

**未覆盖变更**

- 改了代码但没匹配到功能/文档的文件；
- 可能是新功能、纯技术改动、或文档缺失。逐条问用户/确认，不要静默忽略。

**明确不改的功能**

- 列出你判断不受影响的功能，说明依据；防止用户以为你漏了。

### 4. 生成增量更新计划（必须先确认）

```markdown
## 增量更新计划

- 迭代：2026-11 优惠券/退款窗口
- 需求文档：`docs/iterations/2026-11-coupon.md`
- 代码范围：`5d8abcd..8e4a095`（8 files）
- 现有分析：10 个功能，2 个已出图

### 受影响功能
| 功能 | 变更类型 | 依据 | 文档更新 | 流程图更新 | 待确认 |
...

### 未覆盖变更
...

### 明确不改
...

### 风险/问题
...
```

发给用户确认。**确认前不要改文件**。用户可能调整范围/优先级/是否拆新功能。

### 5. 执行更新

按功能逐个做：

#### 5.1 新功能

走 `workflow-stock.md` 的完整流程：建 feature 文档、写流程模型、渲染、加入模块/项目模型和清单。

#### 5.2 已有功能

1. **先读现有文档**（不要覆盖用户改过的内容）。
2. 更新受影响章节：业务目标、主流程、决策规则、异常、状态/数据、外部依赖、代码地图。
3. 更新流程模型：加/删/改节点和边；决策分支标签；异常边。
4. 重新渲染或同步图：

```bash
python scripts/render_flow.py sync <feature.md> <existing.drawio> \
  -o <feature>.updated.drawio --report <iteration>/sync-<feature>.json
```

- 默认写 `*.updated.drawio`，先校验/预览，再让用户确认替换；批量/已确认场景可 `--in-place`。
- **保留手工编辑**：同 ID 节点的位置/样式/手工标签会保留；新节点放在相邻/画布下方；移除节点默认淡显，`--prune` 才删。
- **读冲突报告**：`conflicts` 里是“手工值和模型值不一致”。不要静默选一个；在交付里说明，让用户确认。
- 如果用户手工加了节点/边，`sync` 会保留；要把它纳入文档，跑 `render_flow.py export <drawio>` 导出模型骨架，合并到文档模型。

5. 更新 frontmatter：
   - `bpa_status: diagrammed`（或 `needs_review` 如有未确认问题）；
   - `bpa_last_started`/`bpa_last_analyzed` = 今天；
   - `bpa_last_iteration` = 本次迭代标签（如 `2026-11`）；
   - `bpa_baseline` = 本次分析对应的 head commit；
   - `bpa_code_refs` 加入新文件，移除已删除文件。

6. 在“变更历史”表加一行：迭代/日期/变更摘要。

#### 5.3 废弃功能

- 不删除文档/图；`bpa_status: deprecated`，在模块/项目清单显示“已废弃”。
- 在文档里写废弃迭代、替代功能、迁移/兼容说明。
- 图可以保留，或在节点上标“（已废弃）”；不要静默删节点。

#### 5.4 更新模块/项目

- 模块模型：新功能加节点/链接；废弃功能改状态；关系变化改边。
- 项目模型：模块增删/跨模块主线变化才改。
- 项目/模块文档的“业务主线/模块概览”只写本次影响到的部分。
- `index_status.py --update --check`。

### 6. 写迭代记录

从 `assets/templates/iteration.md` 复制到：

```text
docs/business-process/iterations/<YYYY-MM>-<slug>.md
```

记录：输入、diff 范围、受影响功能与结论、未覆盖变更、决策/风险、后续待办。这是“当月迭代/过往迭代”判断和审计的依据。

### 7. 交付

给用户：

- 更新计划（已确认版）和实际执行结果；
- 受影响文件清单（文档/图/迭代记录）；
- sync 报告里的 added/updated/removed/conflicts；
- 未覆盖变更和未确认问题；
- 建议的 git 提交信息（不自动提交）。

请用户评审，尤其是冲突项和需要手工调布局的新节点。

## 无 git 时的降级

- 让用户给“改了哪些文件 + 迭代文档”；用文件列表代替 `git diff`。
- 不能自动算 stale；在交付里说明。
- `bpa_baseline` 保持原值或写日期/`working-tree`；下次有 git 再补。

## Diff 阅读技巧

- 先 `--name-status` 看增删改；再按功能读 `-- <files>`。
- 关注：路由/参数、校验条件、状态赋值、金额/库存计算、外部调用、异常处理、配置默认值、任务调度。
- 纯重命名：更新代码引用，业务文档通常不用改。
- 依赖升级：除非改变行为/默认值，否则不算业务变化。
- 测试变化：可作为业务规则的证据，但不要只根据测试写文档；读实现。

## 同步与手工编辑语义（重要）

`render_flow.py sync` 的约定：

- 按 `data-model-id` 匹配节点/边；匹配上的保留几何、样式。
- 标签：如果当前值 == 上次生成值，更新为新模型值；如果用户改过且模型也改，保留用户值并记 conflict。
- 样式：用户改过且类型没变，保留；类型变了，更新形状并记 conflict。
- 新节点：放在同 lane/画布下方；需要用户调布局。
- 删除节点/边：默认淡显（`data-status=removed`），不删；`--prune` 才删。
- 手工新增的 cell（无 `data-model-id`）保留。
- 模型没变时 `--if-changed` 可跳过。

如果用户删掉了模型里的节点但模型没删，sync 会把它当“新节点”加回来；要永久删除请先在模型里删掉，再 `--prune`。

## 检查清单

- [ ] 迭代文档和 diff 范围明确；没有用猜测代替输入。
- [ ] 受影响功能、未覆盖变更、明确不改的功能都列了。
- [ ] 计划经用户确认后才改文件。
- [ ] 只改受影响功能；无关文档没有被格式化/重写。
- [ ] 手工图编辑保留；冲突已报告。
- [ ] frontmatter 状态/日期/迭代/基线/代码引用已更新。
- [ ] 迭代记录已写。
- [ ] `index_status.py --update --check` 无断链。
- [ ] 交付说明包含未覆盖/未确认项。
