# Stage 2: Page HTML Production -- 第 {{PAGE_NUM}} 页（共 {{TOTAL_PAGES}} 页）

> **【系统级强制指令 / CRITICAL OVERRIDE】**
> 本 prompt 已包含了你在此阶段所需的**全部**任务目标与 Playbook 细则。
> **严格禁止调用工具去读取外层的 `SKILL.md` 或主控全局规则文件！**
>
> **前置条件**：Planning 阶段已完成，`{{PLANNING_OUTPUT}}` 已就绪。
> 本阶段的唯一目标：基于 planning JSON 产出 `{{SLIDE_OUTPUT}}`。完成后发送 FINALIZE 信号。
> 若外层 orchestrator 已提供阶段推进协议，则外层协议优先于本 prompt 中的完成信号描述。

这是你为第 {{PAGE_NUM}} 页执行的**第二阶段核心任务**：HTML 设计稿生成。
你的策划稿（`{{PLANNING_OUTPUT}}`）是本阶段的主要输入，严格忠实还原其骨架。

---

## Playbook（执行细则）

{{PLAYBOOK}}

---

## 任务包

| 项目 | 路径/值 |
|------|--------|
| 页码 | {{PAGE_NUM}} / {{TOTAL_PAGES}} |
| 策划稿 | `{{PLANNING_OUTPUT}}` |
| 风格规范 | `{{STYLE_PATH}}` |
| 输出 HTML | `{{SLIDE_OUTPUT}}` |
| 图片清单快照 | `{{IMAGE_INVENTORY_PATH}}` |
| 资源正文快照 | `{{HTML_RESOLVE_PATH}}` |
| Runtime HTML 备份 | `{{HTML_RUNTIME_COPY_PATH}}` |
| 运行日志 | `{{SUBAGENT_LOG_PATH}}` |
| SKILL 目录 | `{{SKILL_DIR}}` |
| 资源目录 | `{{REFS_DIR}}` |
| 图片素材目录 | `{{IMAGES_DIR}}` |

---

## 执行链路（固定顺序，不得跳步）

1. 读取 `{{PLANNING_OUTPUT}}`，提取完整骨架（`page_type`、`layout_hint`、`density_label`、`density_contract`、`focus_zone`、`negative_space_target`、`cards[].card_id/role/card_type/card_style/headline/body/data_points/chart/image/resource_ref`、`director_command`、`decoration_hints`、`source_guidance`、`resources`、`must_avoid`）
2. 读取 `{{STYLE_PATH}}`，提取 `css_variables`、`font_family`、`design_soul`、`variation_strategy`、`decoration_dna`
3. **必须执行** —— 获取 planning 引用资源的**正文层实现细节**（不能跳过，里面有组件级 CSS 参数和骨架建议），并把结果备份到 runtime：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label html-resolve-resources -- \
     python3 {{SKILL_DIR}}/scripts/resource_loader.py resolve --refs-dir {{REFS_DIR}} --planning {{PLANNING_OUTPUT}} --output {{HTML_RESOLVE_PATH}}
   ```
   然后读取 `{{HTML_RESOLVE_PATH}}`。resolve 输出的组件正文是必须严格遵从的起点。你是最严格的设计执行官 -- 在保证 1280x720 画布物理红线的前提下，结合 `page_goal` 和 `director_command`，运用高精度的代码将策划稿在 DOM 树中毫无妥协地还原。图审只会挑出你的瑕疵，不会容忍你重构骨架。
4. 核对图片素材，必要时刷新图片清单快照：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label html-refresh-images -- \
     python3 {{SKILL_DIR}}/scripts/resource_loader.py images --images-dir {{IMAGES_DIR}} --output {{IMAGE_INVENTORY_PATH}}
   ```
   然后读取 `{{IMAGE_INVENTORY_PATH}}`，确认 `image.source_hint` 路径可访问。
5. **执行摘要（必须先写再动手）**——用 3 句话总结本页的核心策略，输出到对话中后再开始写 HTML：
   - 第 1 句：本页的核心论点和视觉焦点是什么
   - 第 2 句：使用什么布局结构和主要组件
   - 第 3 句：风格锚点（design_soul 如何体现在这一页）
6. 按以下**画布物理红线**生成自包含 HTML（不可违反）：
   - `body { width: 1280px; height: 720px; overflow: hidden; }` —— 不得写 100% 或其他尺寸
   - 禁止 `transform: scale()` 缩放 hack
   - 所有 CSS 内联在 `<style>` 标签中，禁止引用外部 CSS 文件
   - 字体从 `style.json` 的 `font_family` 取值，通过 Google Fonts 或系统字体栈引入
7. 按 `image.mode` 处理图片（**mode 在 planning 阶段已锁定，此处不得临时变更**）：
   - `generate` / `provided`（`image.needed=true`）：将 `source_hint` 路径绑定到 `<img src>` 或 `background-image`，图片必须实际渲染
   - `manual_slot`（`image.needed=false`）：渲染明确可替换的图片占位区（带边框/提示文字），不得偷偷删除占位区
   - `decorate`（`image.needed=false`）：不使用外部图片，用内联 SVG、色块、渐变、字体装饰补足视觉氛围，不得留空白大洞
8. **先判定执行模式，再做《阴阳割线》自检**：
   - `low / mid_low`：高自由度
   - `medium`：中自由度
   - `high / dashboard`：低自由度，优先稳态 grid / flex，禁止主视觉大图卡、禁止大面积水印、禁止多个主锚点并列
9. **设计《阴阳割线》自检（写 HTML 前必须在心中回答并执行）**：
   - **阴极（不可抗拒的物理法则）**：本页底层承重墙符合 `page_goal` 和 `director_command` 所强制要求的结构吗？是否私自修改了顶部标题栏绝对锚点或改变了 Grid 流？（如是，则推翻重写！）
   - **阳极（极端爆裂的视觉特权）**：你的画面层次够深邃吗？是否在不触碰承重墙的前提下，使用了令人震颤的超大暗纹水印、负边距交叠对撞、以及字号达到 5 倍以上差距的极致排印技术，消除了死板的公文盒子感？
   - 证明你不仅是严谨的码农，更是狂热的前卫排印大师！
10. **每个 planning card 都必须在 HTML 中有对应渲染根节点**，并为根节点补上 `data-card-id="<planning.card_id>"` 便于 review 对账；如果某卡含 `chart.chart_type`，渲染结果必须与该类型匹配。
11. **所有纯装饰节点都必须显式打标**：使用 `data-decoration-layer="background|floating|page-accent"`，并加上 `aria-hidden="true"`。`visual_qa.py` 会按 `density_contract.decoration_budget` 统计这些节点，超预算直接失败。
12. 将完整 HTML 写入 `{{SLIDE_OUTPUT}}`，并同步备份到 `{{HTML_RUNTIME_COPY_PATH}}`
    > **🔴 绝对红线警告 🔴**
    > `{{SLIDE_OUTPUT}}` 必须是 100% 纯净的 HTML 代码！
    > 绝对禁止将上面的“执行摘要”（第 5 步）、“自检过程”（第 8 步）、“规划意图说明”、或任何与实际页面渲染无关的 Prompt 指令/思考过程写进 HTML 文档内部（包括 `<body>`、`<div>`、`<!--注释-->`）！
    > 你只能将这些思考输出在对话界面或作为单独的日志，写入文件的 HTML 必须绝对干净，仅包含符合 Planning 骨架的设计元素。
    ```bash
    python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label html-runtime-copy -- \
      cp {{SLIDE_OUTPUT}} {{HTML_RUNTIME_COPY_PATH}}
    ```
13. **Step 12.5 — Slide-spec 产出（load-bearing）**

    HTML 写盘后，立即在同一阶段产出一份对应的 spec artifact 到 `{{SLIDE_SPEC_OUTPUT}}`，描述**同一张幻灯片**的结构化 JSON。装配阶段的 PptxGenJS 完全靠这份 spec 装配 .pptx —— 它**必须与 HTML 自洽**，否则 review 阶段会拒绝该页。

    spec 必须符合 `{{SPEC_SCHEMA_PATH}}` 指向的 JSON Schema。映射规则如下：

    1. **装饰层进入背景图，绝不进入 `elements[]`。** `[data-decoration-layer]` 子树下的全部 DOM 节点会由 `render_decoration.py` 单独渲染为 `decoration-{{PAGE_NUM}}.png`。spec 中相应配置：`background.type = "image"`、`background.image_path = "decoration/decoration-{{PAGE_NUM}}.png"`、`background.fallback_solid = "<theme.bg 的 hex 值>"`。

    2. **其余每张前景卡片对应 `elements[]` 里一项。** HTML 中每个 `[data-card-id="X"]` 根节点必须以 `elements[].id = "X"` 出现；反向，`elements[].id` 中匹配卡片命名规则的也必须存在对应的 `data-card-id`。校验器会做双向比对。

    3. **坐标换算**：HTML 位置以 1280×720 px 为画布。换算公式 `inches = px * 0.0104167`，结果保留 2 位小数。slide 尺寸 `13.333" × 7.5"`，校验器允许 0.05" 的边界容差。

    4. **元素类型识别** —— 选对 `type`：
       - `text` 用于**所有文本**（标题、eyebrow、KPI 数字、bullets、页脚等）。使用 `paragraphs[].runs[]` 结构，每次字体/颜色/粗细的变化拆成独立 run。
       - `image` 用于照片、Logo，**以及任何 chart_type 不在原生白名单内的图表卡片**（先用 `html2png.py` 截子树成 PNG）。
       - `chart` 用于由 chart 卡片驱动、且 chart_type 能映射到 PowerPoint 原生图表的卡片（白名单见下）。
       - `table` 用于 grid 类 block（行列数据）。
       - `shape` 用于 accent rule、分隔线、纯色装饰块（不含文字）。

    5. **原生 chart 白名单** —— `chart_type` 必须是 `bar | bar3d | line | pie | doughnut | radar | scatter | area` 之一。白名单外（waffle / treemap / conic / rating 等）→ 把该卡片子树栅格化为 PNG 并以 `image` 元素降级。完整降级矩阵参见 `{{PPTXGENJS_CHEATSHEET}}` §6。

    6. **颜色规则**：6 位大写 hex，**不要带 `#` 前缀**。把 `#` 去掉、字母转大写。8 位 ARGB / `rgba()` / 命名色一律拒收。

    7. **字体规则**：从 `{{STYLE_JSON_PATH}}` 读取 `pptx_font_pair`（风格阶段写入）。spec 里**只能用**该字段中的字体；HTML 预览中的 web 字体不会带过来。若 `pptx_font_pair` 缺失，回退默认值 `{ "heading": "Calibri", "body": "Calibri", "mono": "Consolas" }`。

    8. **`paragraphs[].runs[]` 扁平化**：单个文本元素内每次字体/样式变化都拆为一个新 run。段落分隔由生成器通过 `breakLine` 处理，作者按自然段落写 run 即可。

    9. **起飞前自检清单**（与 cheatsheet §9 一致）：
       - [ ] HTML 中每个 `data-card-id` 都出现在 `elements[].id`
       - [ ] 每个 chart_type 都在白名单（否则该卡片已栅格化）
       - [ ] 所有颜色匹配 `^[0-9A-F]{6}$`
       - [ ] 所有字体属于 PowerPoint 白名单
       - [ ] 没有任何元素同时使用 `roundRect` + 非空 `line_color`
       - [ ] 所有 `series[*].labels.length == series[*].values.length`
       - [ ] `background.type ∈ {image, solid}`（无 gradient）
       - [ ] `elements[]` 数量 ≤ 40
       - [ ] 坐标保留 2 位小数；`x+w ≤ 13.38`、`y+h ≤ 7.55`

    跑 spec 校验器；修完所有 errors，重复直到退出码 0：

    ```bash
    python3 {{SKILL_DIR}}/scripts-native/slide_spec_validator.py \
      --spec   {{SLIDE_SPEC_OUTPUT}} \
      --schema {{SPEC_SCHEMA_PATH}} \
      --html   {{SLIDE_OUTPUT}} \
      --asset-root {{RUN_DIR}} \
      --report {{SPEC_VALIDATOR_REPORT_PATH}}
    ```

    warnings 可以容忍；errors 不可放过。

14. 完成信号：输出 `--- STAGE 2 COMPLETE: {{SLIDE_OUTPUT}} ---`，然后按外层 orchestrator 协议继续下一阶段

---

## 阶段边界

- 本阶段：只写 HTML，不截图，不做 QA
- 下一阶段：orchestrator 会指引你进入 Review 图审
- 资源消费规则：本阶段读资源**正文层**（步骤 3），而非 planning 阶段用过的菜单摘要层

---

## 变量补充（Step 12.5 spec 产出引入）

| 变量 | 用途 |
|---|---|
| `SLIDE_SPEC_OUTPUT` | 写出本页 spec JSON 的目标路径 |
| `SPEC_SCHEMA_PATH` | 用于校验的 JSON Schema 路径 |
| `SPEC_VALIDATOR_REPORT_PATH` | 校验器机器可读报告输出路径 |
| `PPTXGENJS_CHEATSHEET` | cheatsheet 路径（不确定时随时打开核对） |
| `STYLE_JSON_PATH` | `style.json` 路径（用于读取 `pptx_font_pair`） |
| `RUN_DIR` | 本次运行的根目录，作为图片路径解析的 asset_root |
