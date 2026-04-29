# PptxGenJS 速查表 —— 编写 slide-spec 的载体级规则

本文件由 `step5-page/tpl-page-html.md` 在 LLM 同步产出 `slide-N.spec.json`
（与 `slide-N.html` 同步）时引用。**本文每一条规则都是硬约束。** 违反规则
要么会被 `slide_spec_validator.py` 拦下（页面无法进入下一阶段），更糟的是
会静默地让最终的 `.pptx` 损坏。

---

## 1. 坐标系

- 幻灯片为 **`LAYOUT_16x9` = 13.333" × 7.5"**（英寸）。PptxGenJS 原生单位即英寸。
- 与 HTML 的 1280×720 像素画布换算：
  - `inches = px * 0.0104167`
  - 1 px ≈ 0.01"，写出 `x/y/w/h` 时**保留 2 位小数**。
- 校验器在边界处允许至多 **0.05" 容差**（例如 0.05" 溢出时 `x + w` 可达 13.38）。
- 对几何敏感的叠放，建议用 `y_next = y_prev + h_prev + gap_in` 累加，而不是
  从像素位置反推 —— 累计舍入误差是漂移最常见的来源。

## 2. 颜色规则

- 6 位 **大写 hex**，**绝不带 `#` 前缀**：`"1E2761"` ✅、`"#1e2761"` ❌、
  `"FFAA1188"` ❌（8 位 ARGB 会让文件损坏）。
- 不接受 CSS 命名色（`"red"`），不接受 `rgb()` / `rgba()` / `hsl()`，
  写出前必须先转换。
- `fill` 在所有支持位置都可以为 `null`（无填充）。`line_color: null` 表示无描边。

## 3. 背景

- `background.type` 取值 `image` 或 `solid`。**不存在 gradient 选项** ——
  PptxGenJS 的 gradient 填充会让文件损坏。
- 渐变 / conic / 玻璃质感等美学效果一律走 `type: image`，引用
  `render_decoration.py` 产出的 `decoration/decoration-{N}.png`。
- 如果该页确实只是纯色背景，用 `type: solid` + `fallback_solid: "FFFFFF"`。

## 4. 字体

PowerPoint 在用户机器上打开 .pptx，web 字体（`Inter` / `Manrope` /
`Space Grotesk` / `Geist`）**根本不可用**，会被静默替换从而打乱版式。

**白名单**（与 JSON Schema 中 `font_face` enum 一致）：

| 角色 | 可用字体 |
|---|---|
| 标题（heading） | `Calibri`、`Cambria`、`Georgia`、`Trebuchet MS`、`Arial Black`、`Impact`、`Palatino` |
| 正文（body） | `Calibri`、`Calibri Light`、`Arial`、`Garamond`、`Verdana`、`Tahoma` |
| 等宽（mono） | `Consolas`、`Courier New` |

HTML 预览里可以随便用合适主题的 web 字体 —— 两边解耦。spec 用的字体读取自
`style.json` 中的 `pptx_font_pair`（在阶段 4 风格锁定时写入）。

## 5. 5 种元素类型

| spec 中 `type` | PptxGenJS API | 用途 |
|---|---|---|
| `text`  | `slide.addText(textArr, opts)`     | 全部文字：标题、eyebrow、KPI 数字、bullets、页脚等 |
| `image` | `slide.addImage(opts)`             | 照片、Logo、降级后的图表 PNG |
| `chart` | `slide.addChart(type, data, opts)` | 原生可编辑图表（右键 → 编辑数据） |
| `table` | `slide.addTable(rows, opts)`       | 原生可编辑表格 |
| `shape` | `slide.addShape(kind, opts)`       | 强调线、分隔条、叠在装饰 PNG 上的纯色装饰矩形 / 椭圆 |

标题与正文一律走 `text`。**不要把文字塞进 `shape`** —— shape 是边框/色块，不是文字容器。

## 6. 图表类型白名单 + 降级矩阵

PowerPoint 原生图表类型与 HTML chart 卡片的映射如下；**白名单外的全部
降级为 PNG**（用 `html2png.py` 截卡片子树），以 `type: image` 写入 spec。

| HTML chart 卡片（`references/charts/`） | 原生 `chart_type` | 备注 |
|---|---|---|
| `bar`、`comparison-bar`、`stacked-bar` | `bar` | 直接对应（设 `orientation`） |
| `line`、`sparkline` | `line` | 直接 |
| `ring` | `doughnut` | 直接 |
| `radar` | `radar` | 直接 |
| `progress-bar` | `bar`（单系列 + max 叠加） | 合成：写两个系列，第二个是「剩余」用低饱和背景色 |
| `funnel` | 横向 `bar`，按值降序 | 近似 |
| `kpi`、`metric-row` | —（不是图表） | 走若干个 `text` 元素 |
| `waffle`、`treemap`、`rating`、`conic-ring` | — | **降级为 `image`** —— 栅格化卡片子树 |

### 图表系列不变量

- 所有 `series[*].labels` 数组**长度必须等于** `series[*].values`。
- `bar` / `line` / `area` / `radar` 类型下，所有系列共享同一组 `labels`
  （同一组类目），所以所有 `series[*].labels` 数组**必须完全相同**。
- `pie` / `doughnut` 只用 `series[0]`。

## 7. PptxGenJS 踩坑清单（生产实测）

1. **绝不复用 options 对象。** PptxGenJS 会在你传入的对象上**原地 mutate**。
   每次 `addText / addImage / addChart / addShape / addTable` 调用都要传一个
   全新对象。Node 生成器内部用 `JSON.parse(JSON.stringify(opts))` 深拷贝
   —— 不要绕开。
2. **任何字段都不允许 8 位 ARGB hex。** 如需透明，把透明度烘焙到 PNG 里。
3. **颜色字符串不许带 `#`**，写出前必须剥离。
4. **shadow 偏移不可为负数。** PowerPoint Open XML 会拒收，文件看起来正常但
   打不开。schema 也不暴露负数 shadow offset。
5. **roundRect + accent 边框组合会失败。** 二选一：要么 `roundRect` 仅填充，
   要么 `rect` + `line`。schema 字段两者都允许，但当 `shape_kind == roundRect`
   时**必须** `line_color: null`。
6. **不允许 gradient 填充。** `background` 只能 `image` 或 `solid`；
   `text.fill` 与 `shape.fill` 只能是 6 位 hex 或 null。
7. **`addText` 的 text 数组必须扁平化。** 把 `paragraphs[].runs[]` 转成
   PptxGenJS 时，每个 run 变成扁平数组中的一项；段落分隔通过 run 上加
   `breakLine: true` 表达（或 push `{ text: "\n" }`）。Node 生成器已处理好
   —— 自然地按段写 run 即可。
8. **图片尺寸用 `sizing: { type, w, h }` 对象，不是字符串。** 生成器会把
   schema 中的 `sizing: "contain"|"cover"|"fill"` 字符串转换成对象。
9. **表格边框设在表上，不要逐 cell 设。** PptxGenJS 在 `addTable` 上支持
   `border` 选项；逐 cell 边框不可靠。
10. **演讲者备注用 `addNotes`** —— 通过 `slide.addNotes(text)` 写入，不挂在 slide 选项里。

## 8. 完整示例 —— KPI + 横向对比柱图页

```jsonc
{
  "$schema": "../slide-spec-schema.json",
  "spec_version": "1.0.0",
  "page_num": 3,
  "page_type": "content",
  "layout_hint": "two-column",
  "theme_palette": {
    "primary":   "1E2761",
    "secondary": "CADCFC",
    "accent":    "F96167",
    "bg":        "FFFFFF",
    "fg":        "111111",
    "muted":     "667085"
  },
  "fonts": {
    "heading": "Calibri",
    "body":    "Calibri",
    "mono":    "Consolas"
  },
  "slide_size": { "w": 13.333, "h": 7.5 },
  "background": {
    "type": "image",
    "image_path": "decoration/decoration-3.png",
    "fallback_solid": "FFFFFF"
  },
  "elements": [
    {
      "type": "shape",
      "id": "title-rule",
      "x": 0.50, "y": 0.40, "w": 0.08, "h": 1.10, "z": 8,
      "shape_kind": "rect",
      "fill": "F96167",
      "line_color": null,
      "line_pt": 0
    },
    {
      "type": "text",
      "id": "page-eyebrow",
      "x": 0.75, "y": 0.40, "w": 5.00, "h": 0.40, "z": 10,
      "paragraphs": [
        { "align": "left", "runs": [
          { "text": "Q2 2026 RESULTS",
            "font_face": "Calibri", "font_size_pt": 12,
            "bold": true, "color": "667085", "char_spacing_pt": 2 }
        ] }
      ],
      "valign": "top", "margin_pt": 0, "wrap": true
    },
    {
      "type": "text",
      "id": "page-title",
      "x": 0.60, "y": 0.85, "w": 12.00, "h": 1.00, "z": 10,
      "paragraphs": [
        { "align": "left", "runs": [
          { "text": "Revenue grew 23% across all regions",
            "font_face": "Calibri", "font_size_pt": 36,
            "bold": true, "color": "1E2761" }
        ] }
      ],
      "valign": "top", "margin_pt": 0, "wrap": true
    },
    {
      "type": "text",
      "id": "kpi-1",
      "x": 0.60, "y": 2.20, "w": 5.50, "h": 1.40, "z": 10,
      "paragraphs": [
        { "align": "left", "runs": [
          { "text": "$48.2M", "font_face": "Calibri",
            "font_size_pt": 64, "bold": true, "color": "1E2761" }
        ] },
        { "align": "left", "runs": [
          { "text": "Total revenue, +23% YoY",
            "font_face": "Calibri", "font_size_pt": 14, "color": "667085" }
        ] }
      ],
      "valign": "top", "margin_pt": 0, "wrap": true
    },
    {
      "type": "text",
      "id": "kpi-2",
      "x": 0.60, "y": 4.00, "w": 5.50, "h": 1.40, "z": 10,
      "paragraphs": [
        { "align": "left", "runs": [
          { "text": "127", "font_face": "Calibri",
            "font_size_pt": 64, "bold": true, "color": "F96167" }
        ] },
        { "align": "left", "runs": [
          { "text": "Net new logos this quarter",
            "font_face": "Calibri", "font_size_pt": 14, "color": "667085" }
        ] }
      ],
      "valign": "top", "margin_pt": 0, "wrap": true
    },
    {
      "type": "chart",
      "id": "card-comparison-bar-1",
      "x": 6.60, "y": 2.00, "w": 6.20, "h": 4.50, "z": 10,
      "chart_type": "bar",
      "orientation": "horizontal",
      "series": [
        { "name": "Q1", "labels": ["NA", "EU", "APAC"], "values": [12.4, 9.8, 6.1] },
        { "name": "Q2", "labels": ["NA", "EU", "APAC"], "values": [14.1, 11.0, 7.9] }
      ],
      "colors": ["1E2761", "F96167"],
      "show_legend": true,
      "legend_pos": "b",
      "show_title": false,
      "data_labels": { "show": true, "format": "#,##0.0" }
    },
    {
      "type": "text",
      "id": "footer",
      "x": 0.50, "y": 7.00, "w": 12.30, "h": 0.30, "z": 10,
      "paragraphs": [
        { "align": "left", "runs": [
          { "text": "Source: Q2 2026 Earnings • All figures USD",
            "font_face": "Calibri", "font_size_pt": 10, "color": "667085" }
        ] }
      ],
      "valign": "middle", "margin_pt": 0, "wrap": false
    }
  ],
  "speaker_notes": "Lead with the YoY growth number, then the logo count.",
  "traceability": {
    "source_html_path": "slides/slide-3.html",
    "source_planning_path": "planning/planning3.json"
  }
}
```

## 9. 写出 `slide-N.spec.json` 之前的起飞前自检清单

- [ ] HTML 中每个 `data-card-id` 都出现在 spec 的 `elements[].id`
- [ ] 所有颜色都是 6 位大写 hex 且不带 `#`
- [ ] 所有字体都来自白名单
- [ ] 所有 chart_type 都在白名单（否则对应卡片已栅格化为 PNG 走 `image`）
- [ ] 坐标保留 2 位小数；`x + w ≤ 13.38`、`y + h ≤ 7.55`
- [ ] 没有任何元素同时使用 `roundRect` + 非空 `line_color`
- [ ] 所有 `series[*].labels.length == series[*].values.length`
- [ ] 背景为 `image` 或 `solid`（无 gradient）
- [ ] 元素总数 ≤ 40
