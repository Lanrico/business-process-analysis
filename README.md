# business-process-analysis

按**业务功能**分析代码库，产出人类可读的业务上下文文档和可手动编辑的 draw.io 流程图；支持项目初始化、存量分析、增量迭代更新、断点续做与批量执行。

## 它产出什么

```text
docs/business-process/
├── README.md
├── project.md                 # 项目背景、技术栈、模块/功能清单
├── project-flow.drawio        # 项目/模块总览图（可点击跳转）
├── glossary.md
├── modules/<m>/
│   ├── module.md
│   ├── module-flow.drawio     # 模块内功能地图
│   └── features/
│       ├── <f>.md             # 单个功能的业务上下文
│       └── <f>.drawio         # 可手动编辑的流程图
└── iterations/<yyyy-mm>-<slug>.md
```

## 第一次使用

把整个目录放到技能目录（例如 `%USERPROFILE%\.dsh\skills\business-process-analysis`），然后对 agent 说：

> 用 business-process-analysis 初始化这个项目的业务流程分析，只做模块/功能盘点，不深入分析。

初始化完成后：

> 分析“订单创建”这个功能，输出功能文档和可编辑流程图。

迭代后：

> 根据 `docs/iterations/2026-11-coupon.md` 和 `git diff HEAD~1..HEAD` 做增量分析，先给更新计划。

## 依赖

- Python 3.9+（脚本只用标准库）。
- git（增量分析强烈建议；没有时可用人工指定变更文件）。
- [drawio-skill](../drawio-skill/SKILL.md)（推荐，不是硬依赖）：用于 `.drawio` 结构校验、PNG/SVG 导出、HTML 预览、图差异。
- draw.io 桌面版：用于人工编辑；没有 CLI 也能生成和更新 `.drawio`。

## 脚本

```bash
python scripts/scan_project.py --root <repo> --json
python scripts/index_status.py --root docs/business-process --json --check
python scripts/index_status.py --root docs/business-process --next --json
python scripts/render_flow.py check <doc.md>
python scripts/render_flow.py render <doc.md> -o <out.drawio> --svg-preview <out.svg>
python scripts/render_flow.py sync <doc.md> <existing.drawio> -o <out.updated.drawio> --report <report.json>
```

## 目录说明

- `SKILL.md`：给 agent 的主流程与路由。
- `references/`：初始化、存量、增量、模板、模型、drawio、持久化七份深入说明。
- `assets/templates/`：项目/模块/功能/迭代/README/术语模板。
- `assets/examples/`：一个完整的“订单创建”示例。
- `scripts/`：扫描、索引、流程图生成/同步/校验。
- `evals/`：开发期评测用例（不进入 `.skill` 包）。

## 设计原则

- 业务功能是单位，不是 controller/service 目录。
- 文档里的流程图模型是图的确定性来源；改结构先改模型。
- 图同步保留手工几何、样式、标签；删除步骤默认淡显，冲突写报告。
- 状态和代码基线写在 frontmatter，支持断点续做和过期检测。
- 不修改业务代码、不自动提交/推送、不复制密钥。

## 许可与归属

MIT。流程图样式与工具链参考了 [drawio-skill](https://github.com/Agents365-ai/drawio-skill)（MIT），分析工作流参考了 [reverse-engineering-skill](https://github.com/meirm/reverse-engineering-skill)（MIT）。详见 `NOTICE.md`。
