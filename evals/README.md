# Evals（开发期）

这些用例用于验证 `business-process-analysis` 是否真的产出可用结果；`evals/` 不进入最终 `.skill` 包。

## 目录

- `evals.json`：3 条任务 prompt + 可验证断言。
- `../bpa-workspace/fixtures/`：独立的迷你电商仓库（init / stock / incremental）。
- `../bpa-workspace/tests/prepare_runs.py`：为每条用例复制 with-skill / without-skill 两套独立项目。
- `../bpa-workspace/tests/grade.py`：读取 outputs/ 并写 `grading.json`。
- `../bpa-workspace/iteration-1/`：运行结果（每个 eval 一个目录）。

## 运行

```bash
# 1. 准备独立项目副本
python bpa-workspace/tests/prepare_runs.py

# 2. 对每条用例启动 with-skill 和 without-skill
#    每个 subagent 在自己的 project/ 工作，完成后把 docs/business-process
#    和 update-plan.md 复制到 outputs/。

# 3. 评分
python bpa-workspace/tests/grade.py --iteration bpa-workspace/iteration-1

# 4. 聚合 benchmark（需要 skill-creator 的 aggregate_benchmark.py）
python <skill-creator>/scripts/aggregate_benchmark.py bpa-workspace/iteration-1 --skill-name business-process-analysis

# 5. 打开评审 viewer
python <skill-creator>/eval-viewer/generate_review.py bpa-workspace/iteration-1 \
  --skill-name business-process-analysis \
  --benchmark bpa-workspace/iteration-1/benchmark.json
```

没有图形环境时给 viewer 加 `--static bpa-workspace/iteration-1/review.html`，直接打开 HTML。

## 用例

| id | 名称 | 验证重点 |
|---|---|---|
| 0 | init-mini-shop | 只盘点、不深挖；项目/模块/图/清单/链接 |
| 1 | stock-order-create | 功能文档完整、图有起止/判断/异常、索引更新 |
| 2 | incremental-coupon | 计划、受影响功能、手工图保留、迭代记录、基线更新 |

## 注意

- with-skill 的 prompt 要带技能路径；without-skill 明确不要读技能。
- 每个 run 都用独立 `project/`，避免并行互相覆盖。
- 评分只看 `outputs/`，不要依赖 transcript；所以 agent 必须把产物复制到 `outputs/`。
- 增量用例必须保留 fixture 里对 `order-create.drawio` 的手工修改（移动节点、改标签、加备注）；这是核心断言。
