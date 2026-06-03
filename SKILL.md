---
name: ppt-native
description: 端到端生成元素可编辑的 PowerPoint .pptx 演示文稿——文本是真正的文本框（点击改字）、图表是 PowerPoint 原生 chart（右键编辑数据）、表格是原生 table、图片独立。覆盖从需求访谈、研究合成、大纲、风格锁定、单页双轨生成（HTML 视觉预览 + 结构化 slide-spec.json），到最终装配 .pptx 的完整流水线。当用户说「做一份 PPT 但要能在 PowerPoint 里改字/改图/改数据」「不要图片版的 PPT」「要可编辑的 PowerPoint」时触发。也适用于英文："make an editable .pptx", "PowerPoint-native, not flattened", "deck that non-coders can edit", "presentation with editable text and charts"。
---

# ppt-native — 端到端可编辑 PPT 生成

## 1. 这个 skill 做什么

`ppt-native` 是一条**完整、独立**的 PPT 生成流水线，从用户需求一路走到可在 PowerPoint 中元素级编辑的 `.pptx` 文件。研究 / 大纲 / 风格 / 单页生成 / 装配六个阶段全部内置。

最终产物的可编辑性：

- 文本是真正的文本框（点击进入编辑光标，**不是图片**）
- 图表是 PowerPoint 原生 chart（右键 → "Edit Data..." 直接改数据）
- 表格是原生 table（单元格独立可编辑）
- 图片是独立 image
- 装饰层（gradient blob / conic 背景 / glass 卡片）作为底图被栅格化，前景内容叠在上面 —— 装饰不可改但前景全部可改

## 2. 前置依赖（LOAD-BEARING）

### 阶段 0 — 运行前自检（每次执行本 skill 的第一步，由助手自动完成，无需用户手动操作）

**在进入阶段 1 之前，先无条件跑一次依赖自检**（幂等、已装好则秒回）：

```bash
bash ~/.claude/skills/ppt-native/scripts-native/setup.sh --no-test
```

这一步由助手在执行 skill 时自动运行——**用户不需要、也不应被要求自己敲任何命令**。
`setup.sh` 会确保下列依赖就位（缺啥装啥）：

```bash
npm install -g pptxgenjs@3.12.0                      # PptxGenJS 载体（--no-template 回退路径）
node -e "require('puppeteer')" || npm install -g puppeteer  # 装饰层抽取 / HTML 截图
pip install jsonschema                               # spec 校验
pip install python-pptx                              # 默认的模板承载路径所需
```

若某项安装失败（如无网络/无 npm 权限），向用户报告具体缺失项与手动安装命令，再继续。

## 3. PptxGenJS 踩坑清单（LOAD-BEARING）

下列规则由 `slide_spec_validator.py` 强制执行 —— 违反要么校验失败、要么直接产出损坏的 `.pptx`：

- 颜色是 **6 位 hex 且不带 `#`**。`1E2761` ✅、`#1e2761` ❌、`FFAA1188` ❌。
- **不允许 gradient 填充**。背景统一来自单独渲染的 PNG（`render_decoration.py`）。
- **shadow 偏移不可为负数**。schema 也根本不暴露这个字段。
- **绝不复用 PptxGenJS 的 options 对象**（它会原地 mutate）。Node 生成器对每一次调用都深拷贝 options。
- **roundRect 不能配 accent 边框**。二选一。
- **PowerPoint 不支持 web 字体**。从 `references/pptxgenjs-cheatsheet.md` §4 的字体白名单中选（Calibri / Cambria / Georgia / Trebuchet MS / Arial / Garamond / Consolas / Courier New 等）。
- **原生图表白名单**：`bar | bar3d | line | pie | doughnut | radar | scatter | area`。其它一律降级为 image。

完整清单：`references/pptxgenjs-cheatsheet.md`。

## 4. 标准流程图（阶段 1–6）

```
阶段 1   需求访谈        — interview.json（含 delivery_format ∈ html_only|editable_pptx|both）
阶段 2   研究合成        — research-synth.json，可选 branch.json
阶段 3   大纲            — outline.json（每页密度 / 节奏 / 锚点）
阶段 4   风格锁定        — style.json（含 css_variables、design_soul、可选 pptx_font_pair；
                          缺失时回退默认 Calibri / Calibri / Consolas）
阶段 5   单页生成（双轨）— 每页一组三件 artifact：
                          • slides/slide-{N}.html         视觉预览
                          • slides/slide-{N}.spec.json    PptxGenJS 装配契约
                          • decoration/decoration-{N}.png 透明装饰底图
阶段 6   装配            — 把所有 spec 全量校验后装配为可编辑 .pptx：
         6.1  补齐所有 decoration-{N}.png（render_decoration.py）
         6.2  全量校验 spec + decoration（slide_spec_validator.py）
         6.3  pptx_build.py → presentation.pptx（LOAD-BEARING）
         6.4  soffice 转 PDF + pdftoppm 截图，PowerPoint 兼容自检
```

`delivery_format == html_only`：阶段 5 完成后只装订 preview.html，跳过阶段 6。
`delivery_format == editable_pptx`：默认。跑完阶段 6，产出 `.pptx`。
`delivery_format == both`：阶段 6 之后额外生成 preview.html。

### 阶段 6 默认行为 —— 用内置模板承载（开箱即用）

本 skill **内置了一份默认承载模板** `assets/template.pptx`。只要它存在，阶段 6.3 的
`pptx_build.py` **默认就用它承载内容**——无需任何额外参数，调用 skill 即产出「套用该模板的可编辑 PPT」。

模板约定：**页 1 = 封面 / 页 2 = 内容母版（克隆复用）/ 页 3 = 尾页**。

- 装配走 `scripts-native/template_carrier.py`（python-pptx），因为 PptxGenJS 无法打开现成 `.pptx`。
- **spec 契约与校验完全不变**（阶段 1–5 一字不改）；只是忽略每页 `background` 与装饰 PNG，让模板背景透出（默认模板路径下可跳过阶段 6.1 渲染装饰）。
- 封面 = 模板第 1 页（标题写进其标题文本框）；尾页 = 模板第 3 页原样；其余页 = 克隆模板第 2 页（标题写进占位符，正文元素按原坐标叠上）。
- 文字/原生图表/原生表格/图片的**可编辑性照常保留**；视觉骨架来自模板。
- 依赖 `python-pptx`（`setup.sh` 会装）。冒烟：`python3 scripts-native/pptx_template_smoke.py --template assets/template.pptx`。

覆写选项：
- `--template /path/to/other.pptx`：临时换用另一份模板（同样需满足页1/页2/页3 约定）。
- `--no-template`：强制回退到 PptxGenJS 从零装配（每页用 skill 自己生成的背景/装饰，不套模板）。
- 想永久更换默认模板：替换 `assets/template.pptx` 即可。

## 5. skill 目录结构

```
ppt-native/
├── SKILL.md                                         # 本文件
├── assets/
│   └── template.pptx                               # 内置默认承载模板（页1封面/页2内容/页3尾页）
├── references/
│   ├── slide-spec-schema.json                       # JSON Schema（LOAD-BEARING）
│   ├── pptxgenjs-cheatsheet.md                      # 踩坑 + 白名单（LOAD-BEARING）
│   ├── cli-cheatsheet.md                            # 阶段 1–6 命令速查
│   ├── prompts/
│   │   ├── tpl-interview*.md                        # 阶段 1 prompt
│   │   ├── tpl-research-synth-*.md                  # 阶段 2 prompt
│   │   ├── tpl-source-synth-*.md                    # 阶段 2 子流程
│   │   ├── tpl-outline-*.md                         # 阶段 3 prompt
│   │   ├── tpl-style-*.md                           # 阶段 4 prompt
│   │   └── step5-page/                              # 阶段 5 单页 prompt
│   │       ├── tpl-page-orchestrator.md             # 编排器（含阶段 2.5 装饰+spec 校验）
│   │       ├── tpl-page-planning.md                 # planning + pptx_constraints
│   │       ├── tpl-page-html.md                     # HTML + Step 12.5 spec 产出
│   │       ├── tpl-page-review.md                   # 视觉审查 + 5 项漂移检查
│   │       ├── tpl-page-audit-request.md
│   │       └── tpl-page-breakpoint-orchestrator.md
│   ├── blocks/                                      # 卡片 block 库
│   ├── charts/                                      # 图表 block 库
│   ├── layouts/                                     # 单页布局库
│   ├── styles/                                      # 4 个调色板 + 风格规则
│   ├── page-templates/                              # 页面模板库
│   ├── playbooks/                                   # 各阶段 playbook
│   ├── design-runtime/                              # 设计原则 runtime 资料
│   └── principles/                                  # 设计原则速查
├── scripts/                                         # 阶段 1–4 共用脚本
│   ├── prompt_harness.py                            # prompt 模板 + 变量注入
│   ├── resource_loader.py                           # block / chart / playbook 解析
│   ├── planning_validator.py                        # planning 字段校验
│   ├── html2png.py                                  # 单页 HTML 截图
│   ├── visual_qa.py                                 # 单页视觉 QA
│   ├── subagent_logger.py                           # 子代理执行日志
│   └── ...
└── scripts-native/                                  # 阶段 5 / 6 专用脚本
    ├── pptx_build.js                                # PptxGenJS 调度器（LOAD-BEARING，默认路径）
    ├── pptx_build.py                                # Python CLI 包装（含 --template 分派）
    ├── template_carrier.py                          # --template 承载路径（python-pptx）
    ├── pptx_smoke.js                                # 5 页冒烟测试（默认路径）
    ├── pptx_template_smoke.py                       # 5 页冒烟测试（template 路径）
    ├── render_decoration.py                         # Puppeteer 抽取装饰 → 透明 PNG
    ├── slide_spec_validator.py                      # JSON Schema + 跨规则 + HTML 漂移检查
    └── setup.sh                                     # 安装 node + pptxgenjs + puppeteer + jsonschema + python-pptx
```

## 6. 单页工作流一览

```
阶段 5 — 每页双轨产出（编排器内部 4 个子阶段）

  Stage 1 (Planning)
       └─► planning{N}.json  (含 pptx_constraints 块)

  Stage 2 (HTML)
       └─► slide-{N}.html  (1280×720 自包含 HTML)
       └─► slide-{N}.spec.json  (Step 12.5：与 HTML 同步产出的结构化 JSON)
              • elements[]：text / image / chart / table / shape（PowerPoint 原生）
              • background.image_path → decoration/decoration-{N}.png
              • 坐标用英寸；颜色 hex 不带 #
              • 与 HTML 的 data-card-id 集合做对照

  Stage 2.5 (Decoration & Spec Validation)
       └─► render_decoration.py：抽取 [data-decoration-layer] → 透明 PNG
       └─► slide_spec_validator.py：JSON Schema + 几何 + chart 系列 + roundRect+border + HTML 漂移
              任何 error → 退回 Step 12.5 重写 spec

  Stage 3 (Review)
       └─► html2png.py + visual_qa.py 视觉审查
       └─► 5 项 spec/HTML 漂移再确认（card-id parity / 标题文本 / chart 数据 / KPI 数字 / 装饰分区）
       └─► PNG 输出 + FINALIZE 信号

阶段 6 — 全量装配

       └─► pptx_build.py：globs slide-*.spec.json → 全量校验 → spawn node pptx_build.js
              → presentation.pptx + native-build-report.json
       └─► soffice / pdftoppm 兼容自检
```

## 7. 可编辑性人工核验清单（在 PowerPoint 中）

打开 `presentation.pptx` 后逐项核对：

- [ ] 点击任意标题文字 → 进入文字编辑光标（**不是**图片选中）
- [ ] 右键 chart 卡片 → 出现 "Edit Data..." 菜单
- [ ] 右键 chart → Edit Data → 弹出 Excel 迷你窗格，能看到 labels / values
- [ ] 点击 table 单元格 → 单元格被选中，可输入
- [ ] 右键装饰层 → 显示 "Format Picture..."（图片，**可接受**）
- [ ] File > Info > Inspect Document > Compatibility → PowerPoint 2016+ 干净
- [ ] 页数与顺序与 deck 一致

## 8. 快速 CLI

```bash
# 完整流水线产出 HTML + planning 后：
RUN=ppt-output/runs/<timestamp>-<topic>
SKILL=~/.claude/skills/ppt-native

# 阶段 6.1：从 HTML 的 [data-decoration-layer] 子树渲染装饰 PNG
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

完整阶段 1–6 命令速查见 `references/cli-cheatsheet.md`。

## 9. 冒烟测试

```bash
node ~/.claude/skills/ppt-native/scripts-native/pptx_smoke.js
```

用手写的 5 页 spec（cover / KPI / comparison-bar / table / thanks）装配一份 deck。退出码 0 = 生成器工作正常。在 PowerPoint 里打开生成的 `.pptx`，逐项核对上面 §7 的可编辑性清单。
