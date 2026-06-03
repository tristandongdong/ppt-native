# ppt-native CLI 速查表

ppt-native 端到端流水线的全部命令，按阶段 1–6 组织。

约定：

```bash
SKILL=~/.claude/skills/ppt-native
RUN=ppt-output/runs/<YYYYMMDD-HHMMSS-topic>
mkdir -p "$RUN"/{slides,decoration,validators,runtime,planning,images,review,png}
```

`prompt_harness.py` 是模板渲染器：把 `--template` 指向某个 prompt，用 `--var KEY=VAL` 注入变量，用 `--inject-file KEY=PATH` 注入大段内容（playbook、cheatsheet 等），把渲染后的 prompt 写到 `--output`。LLM 子代理读这个 output 文件并执行。

---

## 阶段 1 — 需求访谈

产出：`$RUN/interview.json`（含 `delivery_format ∈ html_only | editable_pptx | both`）

```bash
python3 $SKILL/scripts/prompt_harness.py \
  --template $SKILL/references/prompts/tpl-interview.md \
  --var SKILL_DIR=$SKILL \
  --var INTERVIEW_OUTPUT=$RUN/interview.json \
  --var SUBAGENT_LOG_PATH=$RUN/runtime/subagent.log \
  --output $RUN/runtime/prompt-interview.md
```

需要纯文本回退或结构化 UI 时，把 `--template` 替换为 `tpl-interview-text-fallback.md` 或 `tpl-interview-structured-ui.md`。

---

## 阶段 2 — 研究合成

产出：`$RUN/research-synth.json`，可选 `$RUN/branch.json`（路径分支选择）。

```bash
# orchestrator（驱动子阶段）
python3 $SKILL/scripts/prompt_harness.py \
  --template $SKILL/references/prompts/tpl-research-synth-orchestrator.md \
  --var SKILL_DIR=$SKILL \
  --var INTERVIEW_PATH=$RUN/interview.json \
  --var RESEARCH_OUTPUT=$RUN/research-synth.json \
  --var SUBAGENT_LOG_PATH=$RUN/runtime/subagent.log \
  --output $RUN/runtime/prompt-research.md

# 子阶段同样调用，--template 替换为：
#   tpl-research-synth-phase1.md  (信息地图)
#   tpl-research-synth-phase2.md  (合成与论点)
#   tpl-source-synth-orchestrator.md / -phase1 / -phase2  (来源整理)
```

---

## 阶段 3 — 大纲

产出：`$RUN/outline.json`（每页密度 / 节奏 / 锚点）。

```bash
python3 $SKILL/scripts/prompt_harness.py \
  --template $SKILL/references/prompts/tpl-outline-orchestrator.md \
  --var SKILL_DIR=$SKILL \
  --var INTERVIEW_PATH=$RUN/interview.json \
  --var RESEARCH_PATH=$RUN/research-synth.json \
  --var OUTLINE_OUTPUT=$RUN/outline.json \
  --var SUBAGENT_LOG_PATH=$RUN/runtime/subagent.log \
  --output $RUN/runtime/prompt-outline.md

# 子阶段：
#   tpl-outline-phase1.md  (骨架)
#   tpl-outline-phase2.md  (密度 / 节奏 / 锚点细化)
```

---

## 阶段 4 — 风格锁定

产出：`$RUN/style.json`（含 `css_variables` / `mood_keywords` / `design_soul` / `variation_strategy` / `decoration_dna` / 可选 `pptx_font_pair`）。

```bash
python3 $SKILL/scripts/prompt_harness.py \
  --template $SKILL/references/prompts/tpl-style-orchestrator.md \
  --var SKILL_DIR=$SKILL \
  --var INTERVIEW_PATH=$RUN/interview.json \
  --var OUTLINE_PATH=$RUN/outline.json \
  --var STYLE_OUTPUT=$RUN/style.json \
  --var STYLES_DIR=$SKILL/references/styles \
  --var SUBAGENT_LOG_PATH=$RUN/runtime/subagent.log \
  --output $RUN/runtime/prompt-style.md

# 子阶段：
#   tpl-style-phase1.md  (基底选择 / 自创灵魂)
#   tpl-style-phase2.md  (变量 / decoration_dna / pptx_font_pair)
```

可选基底：`blue-white` / `dark-tech` / `fresh-green` / `minimal-gray`（见 `references/styles/`）。其它情绪场景（暖色、奢华、活力鲜艳、国风）走自创路径。

---

## 阶段 5 — 单页生成（双轨）

每页一组三件 artifact：`slides/slide-{N}.html` + `slides/slide-{N}.spec.json` + `decoration/decoration-{N}.png`。

每个单页子代理调用编排器：

```bash
PAGE_NUM=3
TOTAL_PAGES=12
python3 $SKILL/scripts/prompt_harness.py \
  --template $SKILL/references/prompts/step5-page/tpl-page-orchestrator.md \
  --var SKILL_DIR=$SKILL \
  --var REFS_DIR=$SKILL/references \
  --var PAGE_NUM=$PAGE_NUM \
  --var TOTAL_PAGES=$TOTAL_PAGES \
  --var SLIDE_OUTPUT=$RUN/slides/slide-$PAGE_NUM.html \
  --var SLIDE_SPEC_OUTPUT=$RUN/slides/slide-$PAGE_NUM.spec.json \
  --var DECORATION_OUTPUT=$RUN/decoration/decoration-$PAGE_NUM.png \
  --var DECORATION_DIR=$RUN/decoration \
  --var SPEC_SCHEMA_PATH=$SKILL/references/slide-spec-schema.json \
  --var SPEC_VALIDATOR_REPORT_PATH=$RUN/validators/slide-$PAGE_NUM.validator.json \
  --var PPTXGENJS_CHEATSHEET=$SKILL/references/pptxgenjs-cheatsheet.md \
  --var STYLE_JSON_PATH=$RUN/style.json \
  --var STYLE_PATH=$RUN/style.json \
  --var OUTLINE_PATH=$RUN/outline.json \
  --var REQUIREMENTS_PATH=$RUN/interview.json \
  --var BRIEF_PATH=$RUN/research-synth.json \
  --var IMAGES_DIR=$RUN/images \
  --var IMAGE_INVENTORY_PATH=$RUN/runtime/image-inventory.json \
  --var RESOURCE_MENU_PATH=$RUN/runtime/resource-menu.md \
  --var HTML_RESOLVE_PATH=$RUN/runtime/html-resolve-$PAGE_NUM.md \
  --var PLANNING_OUTPUT=$RUN/planning/planning$PAGE_NUM.json \
  --var PLANNING_RUNTIME_COPY_PATH=$RUN/runtime/planning$PAGE_NUM.json \
  --var PLANNING_VALIDATOR_REPORT_PATH=$RUN/runtime/planning$PAGE_NUM.validator.json \
  --var HTML_RUNTIME_COPY_PATH=$RUN/runtime/slide-$PAGE_NUM.html \
  --var REVIEW_DIR=$RUN/review/page-$PAGE_NUM \
  --var REVIEW_RUNTIME_PNG_PATH=$RUN/runtime/slide-$PAGE_NUM.png \
  --var VISUAL_QA_REPORT_PATH=$RUN/runtime/slide-$PAGE_NUM.qa.json \
  --var PNG_OUTPUT=$RUN/png/slide-$PAGE_NUM.png \
  --var PLANNING_PROMPT_PATH=$RUN/runtime/prompt-page-$PAGE_NUM-planning.md \
  --var HTML_PROMPT_PATH=$RUN/runtime/prompt-page-$PAGE_NUM-html.md \
  --var REVIEW_PROMPT_PATH=$RUN/runtime/prompt-page-$PAGE_NUM-review.md \
  --var RUN_DIR=$RUN \
  --var SUBAGENT_LOG_PATH=$RUN/runtime/subagent.log \
  --var SUBAGENT_NAME=page-$PAGE_NUM \
  --output $RUN/runtime/prompt-page-$PAGE_NUM.md
```

进入对应子阶段时，把 `--template` 替换为：

- `step5-page/tpl-page-planning.md`（Stage 1：planning + pptx_constraints）
- `step5-page/tpl-page-html.md`（Stage 2 + Step 12.5：HTML + slide-spec.json 同步产出）
- `step5-page/tpl-page-review.md`（Stage 3：视觉审查 + 5 项 spec/HTML 漂移检查）

编排器内置 Stage 2.5（装饰提取与 spec 校验），由编排 prompt 自身在 Stage 2 完成后触发，不需要单独的 harness 调用。

---

## 阶段 6 — 全量装配

### 6.1 — 渲染装饰 PNG

```bash
python3 $SKILL/scripts-native/render_decoration.py \
  $RUN/slides \
  -o $RUN/decoration
```

输出：`$RUN/decoration/decoration-{N}.png`（透明背景 1280×720；该页没有装饰层时写入 1×1 透明占位 PNG）。

### 6.2 — 全量校验所有 spec

Python wrapper 在 6.3 内部已自动执行此步。若要单独跑某一页：

```bash
python3 $SKILL/scripts-native/slide_spec_validator.py \
  --spec        $RUN/slides/slide-3.spec.json \
  --schema      $SKILL/references/slide-spec-schema.json \
  --html        $RUN/slides/slide-3.html \
  --asset-root  $RUN \
  --report      $RUN/validators/slide-3.validator.json
```

退出码 0 = 无 errors；退出码 1 = 至少有一项 `errors`（warnings 可容忍）；退出码 2 = 输入无法解析。

### 6.3 — 装配可编辑的 .pptx（LOAD-BEARING）

```bash
python3 $SKILL/scripts-native/pptx_build.py \
  --slides-dir       $RUN/slides \
  --decoration-dir   $RUN/decoration \
  --images-dir       $RUN/images \
  --output           $RUN/presentation.pptx \
  --schema           $SKILL/references/slide-spec-schema.json \
  --report           $RUN/native-build-report.json
```

内部流程：

1. 在 `$RUN/slides/` 下 glob `slide-*.spec.json`（按 `page_num` 排序）。
2. 对每份 spec 跑 `slide_spec_validator.py`，任何 spec 报错都会终止装配。
3. **载体选择**：若存在内置模板 `assets/template.pptx`（默认就有），自动走 `template_carrier.py`（python-pptx）把内容灌进模板；否则把 specs 打包成 JSON 任务、通过 stdin 喂给 `node pptx_build.js` 从零装配。
4. 写出 `.pptx` 与构建报告（报告里 `carrier` 字段标明走的是 `template` 还是 `pptxgenjs`）。

上面这条命令**默认就会套内置模板**——不需要任何额外参数。约定模板：
**页 1 = 封面 / 页 2 = 内容母版（被克隆复用）/ 页 3 = 尾页**。模板路径下会忽略每页 `background`
与装饰 PNG，让模板自身背景/版式透出（无需先跑 6.1 渲染装饰）；封面标题写进模板第 1 页的标题文本框，
内容页标题写进克隆页的占位符，正文元素按原坐标叠上，文字/原生图表/原生表格/图片可编辑性照常保留。

覆写：

- `--template /path/to/other.pptx` — 临时换用另一份模板。
- `--no-template` — 强制回退 PptxGenJS 从零装配。
- 永久换默认模板 — 替换 `$SKILL/assets/template.pptx`。
- `--skip-validation` — 仅调试时跳过校验。

依赖 `python-pptx`（`setup.sh` 会安装）。冒烟：`python3 $SKILL/scripts-native/pptx_template_smoke.py --template $SKILL/assets/template.pptx`。

### 6.4 — PowerPoint 兼容性自检

```bash
# 通过 LibreOffice 转 PDF（健全性检查）
soffice --headless --convert-to pdf --outdir $RUN $RUN/presentation.pptx

# 可选：每页截缩略图，方便与 HTML 预览做视觉 diff
mkdir -p $RUN/native-thumbs
pdftoppm -png -r 96 $RUN/presentation.pdf $RUN/native-thumbs/slide
```

如果 `soffice` 抱怨字体替换，把 spec 中那个字体换成 PowerPoint 白名单（见 `references/pptxgenjs-cheatsheet.md` §4），然后重新装配。

---

## 冒烟测试（独立于任何 run 目录）

```bash
node $SKILL/scripts-native/pptx_smoke.js
# → /tmp/ppt-native-smoke.pptx
```

`--out path.pptx` 可自定义输出路径；`--keep` 保留临时 spec 用于检查。

template 承载路径的冒烟：

```bash
python3 $SKILL/scripts-native/pptx_template_smoke.py --template /path/to/template.pptx
# → /tmp/ppt-native-template-smoke.pptx（封面 + 3 内容 + 尾页）
```

---

## 安装与环境检查

```bash
bash $SKILL/scripts-native/setup.sh           # 安装 + 跑冒烟
bash $SKILL/scripts-native/setup.sh --no-test # 只装依赖，不跑冒烟
bash $SKILL/scripts-native/setup.sh --check   # 只报告环境状态，不安装
```

---

## 产物路径速查

ppt-native 在一次完整运行中写入这些路径：

- `$RUN/interview.json`（阶段 1）
- `$RUN/research-synth.json`、`$RUN/branch.json`（阶段 2）
- `$RUN/outline.json`（阶段 3）
- `$RUN/style.json`（阶段 4）
- `$RUN/planning/planning{N}.json`、`$RUN/slides/slide-{N}.{html,spec.json}`、`$RUN/decoration/decoration-{N}.png`、`$RUN/png/slide-{N}.png`（阶段 5）
- `$RUN/validators/slide-{N}.validator.json`（阶段 5 + 6.2）
- `$RUN/presentation.pptx`、`$RUN/native-build-report.json`、`$RUN/presentation.pdf`、`$RUN/native-thumbs/`（阶段 6）
- `$RUN/runtime/`（中间 prompt + 子代理日志 + 备份 artifact）
- `$RUN/review/page-{N}/round{X}/slide-{N}.png`（阶段 5 视觉审查存档）
