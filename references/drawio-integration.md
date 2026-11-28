# 与 drawio-skill / draw.io 配合

本技能自带 `render_flow.py`，不依赖 drawio-skill 也能生成、同步、校验 `.drawio`。装了 drawio-skill 后，额外获得更强的结构校验、PNG/SVG 导出、HTML 预览、图差异和边端口修复。

## 先找 drawio-skill

按顺序找，找到一个即可：

1. 环境变量 `DRAWIO_SKILL_DIR`。
2. 与本技能同级的 `drawio-skill/` 目录。
3. 已安装技能目录：`~/.dsh/skills/drawio-skill/`（Windows：`%USERPROFILE%\.dsh\skills\drawio-skill\`）。
4. 在当前工作区搜索 `drawio-skill/SKILL.md`。

找不到就跳过 drawio-skill 的额外步骤，不要因此阻塞交付。

## 校验

```bash
python <drawio-skill>/scripts/validate.py <file.drawio>
python <drawio-skill>/scripts/validate.py <file.drawio> --strict --json
```

- 先跑本技能的 `render_flow.py check`，再跑 drawio-skill 的 `validate.py`。
- `validate.py` 能发现悬空边、重复 ID、父级错误，以及重叠/走线告警。
- warning 不一定是错；重叠可能是手工布局，走线告警可能是自动路由。交付前判断/修。

## 导出 PNG/SVG/PDF

draw.io CLI 名称：

- macOS/Linux：`drawio`
- Windows：`draw.io.exe`（没有 `drawio`；`subprocess` 不能直接跑 `.cmd/.bat`）
- macOS app：`/Applications/draw.io.app/Contents/MacOS/draw.io`
- Windows 安装目录：`%ProgramFiles%\draw.io\draw.io.exe`、`%LOCALAPPDATA%\Programs\draw.io\draw.io.exe`

drawio-skill 的 `scripts/drawio_cli.py` 会解析绝对路径；也可以用 `diagramctl.py doctor` 查看。

```bash
# 草稿（不要加 -e，方便目检）
drawio -x -f png --width 2000 -o diagram.png diagram.drawio

# 正式可编辑 PNG
drawio -x -f png -e -s 2 -o diagram.drawio.png diagram.drawio
python <drawio-skill>/scripts/repair_png.py diagram.drawio.png

# 正式 SVG/PDF
drawio -x -f svg -e --embed-svg-images -o diagram.svg diagram.drawio
drawio -x -f pdf -e -o diagram.pdf diagram.drawio
```

- 不要同时用 `--width` 和 `-s`。
- `-e` 导出的 PNG 需要 `repair_png.py`；草稿 PNG 不要 `-e`。
- 没有 CLI 时：用 `render_flow.py --svg-preview` 生成静态 SVG；或交付 `.drawio` 让用户打开。不要为了导出阻塞分析。

## HTML 预览 / 差异 / 修边

```bash
# 自包含 HTML 查看器（无需 draw.io）
python <drawio-skill>/scripts/drawiohtml.py diagram.drawio -o diagram.html

# 新旧图差异（颜色标记增删改）
python <drawio-skill>/scripts/drawiodiff.py old.drawio new.drawio -o diff.json
python <drawio-skill>/scripts/autolayout.py diff.json -o diff.drawio  # 需要 Graphviz

# 多条边挤在同一侧时，分散端口
python <drawio-skill>/scripts/edgeports.py diagram.drawio
```

- `drawiohtml.py` 适合给评审者快速看；不替代 `.drawio` 源文件。
- `drawiodiff.py` 适合增量更新时给用户看“图变了什么”；本技能的 sync 报告给语义变化。
- `edgeports.py` 只改端口，不改节点位置；适合手工调图后整理。

## 形状/配色约定

本技能 `render_flow.py` 已实现，手工改图时保持一致：

| 元素 | 样式 |
|---|---|
| 开始/结束 | `ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;` |
| 业务步骤 | `rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;` |
| 判断 | `rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;` |
| 输入/输出 | `shape=parallelogram;perimeter=parallelogramPerimeter;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00;` |
| 子流程 | `rounded=0;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;` |
| 异常边 | 正交边 + `dashed=1;strokeColor=#b85450;fontColor=#b85450;` |
| 泳道 | `swimlane;html=1;startSize=36;horizontal=1;collapsible=0;fillColor=none;strokeColor=#999999;rounded=0;fontStyle=1;` |

布局：

- 网格 10px；节点间距 50-80px；行距 54px。
- 决策分支从菱形下缘 0.25/0.75 出发，目标顶部 0.5；不要在菱形内部拐弯。
- 回边绕右侧；长边加 waypoints，避免穿节点。
- 3+ 颜色时加图例文字；本技能自动加图例/页脚。

## 链接（跳转）

- 节点用 `<UserObject label="..." link="..." tooltip="..." id="..."><mxCell .../></UserObject>` 包装。
- `link` 用相对当前 `.drawio` 的路径；模型里的 `link` 相对源文档目录，渲染时自动转换。
- 项目图模块节点 → `modules/<m>/module-flow.drawio`；模块图功能节点 → `features/<f>.drawio`。
- 链接在 draw.io 桌面版可点击；导出 SVG/HTML 后是否可点击取决于导出方式，不保证。
- 不要把密钥/敏感 URL 放进 link/tooltip/properties（会嵌入导出文件）。

## drawio XML 规则（手工改图时）

- 无压缩 `<mxfile><diagram><mxGraphModel><root>`；不要用压缩页，`sync` 会报错。
- 根 cell `0`/`1` 必须有；用户 cell 不要用这两个 ID。
- 每条边必须有 `<mxGeometry relative="1" as="geometry"/>`；自闭合边是无效的。
- 文本 `html=1`；多行用 `&#xa;`；XML 特殊字符转义。
- 子节点坐标相对父容器；边是页面坐标（parent=1）。
- 手工调布局可以，但不要改 `data-model-*`/cell ID，否则同步会当成新元素。

## 手工编辑与同步

- 用 draw.io 打开 `.drawio` 直接改：移动、缩放、改标签、改颜色、加备注。
- 再次 `sync`：
  - 同 ID 节点保留位置/样式/手工标签；
  - 模型新增节点放同 lane/画布下方；
  - 模型删除节点默认淡显，`--prune` 才删；
  - 手工新增 cell 保留；
  - 冲突写 `conflicts`。
- 只改图不改模型：下次同步可能把模型里的旧结构带回来；要长期生效请改模型或 `export` 吸收。
- 替换原图前先看 `*.updated.drawio` 和 sync 报告；确认后再 `--in-place`/移动文件。

## 故障处理

| 问题 | 处理 |
|---|---|
| `drawio` 命令不存在 | Windows 用 `draw.io.exe` 绝对路径；或跳过导出 |
| CLI 崩溃/沙箱 | 不要反复启动；改用 SVG 预览/HTML 查看器，交付 `.drawio` |
| 边穿过节点 | 加 waypoints、增大间距、跑 `edgeports.py`；不要用不存在的 `libavoid` CLI 参数 |
| 文字截断 | 加宽节点/缩短标签/换行 `\n` |
| 图打不开 | 检查是否压缩页/XML 非法；`render_flow.py check` + `validate.py` |
| sync 报压缩页 | 在 draw.io 里关闭压缩另存，或重新 render |
| 链接点不开 | 检查相对路径是否指向存在的文件；从当前 `.drawio` 目录算 |
| 手工改被覆盖 | 检查是否改了 `data-source-label`/`data-model-id`；看 sync 报告 conflicts |
