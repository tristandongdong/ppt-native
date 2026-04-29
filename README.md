# ppt-native

端到端生成**元素可编辑**的 PowerPoint `.pptx` 演示文稿。一条独立流水线，从需求访谈一路走到 PowerPoint 里逐元素可改的成品 deck。

## 它生成什么

打开生成的 `.pptx`：

- 标题 / 正文 / 列表是**真正的文本框**（点击进入光标编辑，不是图片）
- 图表是 PowerPoint 原生 chart（右键 → "Edit Data..." 弹 Excel 迷你窗格直接改数据）
- 表格是原生 table（单元格独立编辑）
- 图片是独立 image
- 装饰层（gradient blob / conic 背景 / glass 卡片）作为底图栅格化，前景内容叠在上面 — 装饰不可改，前景全可改

## 流水线（阶段 1–6）

| 阶段 | 名称 | 主要产物 |
|---|---|---|
| 1 | 需求访谈 | `interview.json` |
| 2 | 研究合成 | `research-synth.json` |
| 3 | 大纲 | `outline.json` |
| 4 | 风格锁定 | `style.json` |
| 5 | 单页生成（双轨） | `slides/slide-{N}.html` + `slides/slide-{N}.spec.json` + `decoration/decoration-{N}.png` |
| 6 | 装配 | `presentation.pptx` |

阶段 5 的双轨意味着：每页同时产出**视觉预览 HTML** 和**结构化 spec JSON**。前者用来人工看效果，后者用来组装可编辑 `.pptx`。

## 安装为 Claude Code Skill

```bash
git clone https://github.com/<your-handle>/ppt-native ~/.claude/skills/ppt-native
bash ~/.claude/skills/ppt-native/scripts-native/setup.sh
```

`setup.sh` 会装好：

- `pptxgenjs@3.12.0`（Node 库，装配 `.pptx` 的载体）
- `puppeteer`（装饰层抽取与 HTML 截图）
- `jsonschema`（spec 校验）

之后在 Claude Code 中说「做一份可编辑的 PPT 给非程序员同事改」即可触发。

## 直接 CLI 使用（不走 Claude Code）

```bash
RUN=ppt-output/runs/<timestamp>-<topic>
SKILL=~/.claude/skills/ppt-native

# 阶段 6.1：抽取装饰层为透明 PNG
python3 $SKILL/scripts-native/render_decoration.py "$RUN/slides" -o "$RUN/decoration"

# 阶段 6.2：全量校验每页 spec
for spec in "$RUN/slides"/slide-*.spec.json; do
  python3 $SKILL/scripts-native/slide_spec_validator.py \
    --spec "$spec" \
    --schema $SKILL/references/slide-spec-schema.json \
    --html "${spec%.spec.json}.html" \
    --asset-root "$RUN" \
    --report "$RUN/validators/$(basename "$spec").validator.json"
done

# 阶段 6.3：装配可编辑 .pptx
python3 $SKILL/scripts-native/pptx_build.py \
  --slides-dir "$RUN/slides" \
  --decoration-dir "$RUN/decoration" \
  --images-dir "$RUN/images" \
  --output "$RUN/presentation.pptx" \
  --schema $SKILL/references/slide-spec-schema.json \
  --report "$RUN/native-build-report.json"
```

完整阶段 1–6 命令速查：`references/cli-cheatsheet.md`。

## 冒烟测试

```bash
node ~/.claude/skills/ppt-native/scripts-native/pptx_smoke.js
```

用手写的 5 页 spec（cover / KPI / comparison-bar / table / thanks）装配一份 deck。退出码 0 = 生成器工作正常。

## 设计取舍

- **不允许 gradient 填充**：PptxGenJS 不支持 PowerPoint 原生 gradient，所以 gradient / conic / glass 等装饰统一渲染为透明 PNG 当背景。前景才是「可编辑层」。
- **字体白名单**：PowerPoint 不支持 web 字体；只用 Calibri / Cambria / Georgia / Trebuchet MS / Arial / Garamond / Consolas / Courier New。其它字体降级。
- **图表白名单**：`bar | bar3d | line | pie | doughnut | radar | scatter | area`。其它一律降级为 image。
- **颜色规则**：6 位 hex，不带 `#`（`1E2761` ✅、`#1e2761` ❌）。
- 完整踩坑清单：`references/pptxgenjs-cheatsheet.md`。

## 目录结构

```
ppt-native/
├── SKILL.md                       # 触发说明（Claude Code 入口）
├── dom-to-svg.bundle.js           # DOM→SVG 离线 bundle
├── references/
│   ├── slide-spec-schema.json     # JSON Schema（LOAD-BEARING）
│   ├── pptxgenjs-cheatsheet.md    # 踩坑 + 白名单
│   ├── cli-cheatsheet.md          # 阶段 1–6 命令速查
│   ├── prompts/                   # 各阶段 prompt 模板
│   ├── blocks/ charts/ layouts/   # 卡片 / 图表 / 布局库
│   ├── styles/                    # 4 个调色板
│   ├── page-templates/ playbooks/ # 页面模板 / 阶段 playbook
│   └── design-runtime/ principles/
├── scripts/                       # 阶段 1–4 共用脚本
└── scripts-native/                # 阶段 5 / 6 装配脚本
    ├── pptx_build.{js,py}         # PptxGenJS 调度器
    ├── pptx_smoke.js              # 5 页冒烟
    ├── render_decoration.py       # Puppeteer 抽装饰
    ├── slide_spec_validator.py    # spec 校验
    └── setup.sh                   # 一键安装依赖
```

## 许可

MIT
