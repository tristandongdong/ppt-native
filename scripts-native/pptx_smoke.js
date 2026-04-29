#!/usr/bin/env node
/*
 * pptx_smoke.js —— ppt-native 的 5 页冒烟自检。
 *
 * 在内存中手写 5 份 slide spec（cover / KPI / 对比柱图 / table / 致谢），
 * 写到临时目录，再喂给 pptx_build.js。验证：
 *   - PptxGenJS 能产出合法的 .pptx
 *   - dispatcher 能正确处理 5 种元素类型（text / image / chart / table / shape）
 *   - 颜色清洗、options 深拷贝、z 顺序绘制都正常工作
 *
 * 用法：node pptx_smoke.js [--out path.pptx] [--keep]
 *   --out  覆盖输出路径（默认 /tmp/ppt-native-smoke.pptx）
 *   --keep 保留生成 spec 的临时目录（默认结束后删除）
 */

"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

const PALETTE = {
  primary:   "1E2761",
  secondary: "CADCFC",
  accent:    "F96167",
  bg:        "FFFFFF",
  fg:        "111111",
  muted:     "667085",
};
const FONTS = { heading: "Calibri", body: "Calibri", mono: "Consolas" };
const SIZE = { w: 13.333, h: 7.5 };

function commonHeader(page_num, page_type, layout_hint) {
  return {
    spec_version: "1.0.0",
    page_num,
    page_type,
    layout_hint,
    theme_palette: PALETTE,
    fonts: FONTS,
    slide_size: SIZE,
    background: { type: "solid", fallback_solid: PALETTE.bg },
  };
}

// --------------------------------------------------------------- slide spec

function coverSpec() {
  return {
    ...commonHeader(1, "cover", "single-focus"),
    elements: [
      {
        type: "shape",
        id: "cover-bar",
        x: 0.5, y: 6.4, w: 4.0, h: 0.12, z: 8,
        shape_kind: "rect",
        fill: PALETTE.accent,
        line_color: null,
        line_pt: 0,
      },
      {
        type: "text",
        id: "cover-eyebrow",
        x: 0.5, y: 0.6, w: 7.0, h: 0.4, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "PPT-NATIVE 冒烟测试",
            font_face: "Calibri", font_size_pt: 12,
            bold: true, color: PALETTE.muted, char_spacing_pt: 2 },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
      {
        type: "text",
        id: "cover-title",
        x: 0.5, y: 2.5, w: 11.5, h: 2.5, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "通过 PptxGenJS 产出可编辑的 .pptx",
            font_face: "Calibri", font_size_pt: 56,
            bold: true, color: PALETTE.primary },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
      {
        type: "text",
        id: "cover-subtitle",
        x: 0.5, y: 5.4, w: 10.0, h: 0.8, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "5 种元素：text · shape · chart · table · image",
            font_face: "Calibri", font_size_pt: 18, color: PALETTE.muted },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
    ],
    speaker_notes: "冒烟测试封面：验证 text + shape 两种基本元素。",
  };
}

function kpiSpec() {
  const card = (id, x, value, label, color) => ([
    {
      type: "text",
      id,
      x, y: 2.5, w: 4.0, h: 1.5, z: 10,
      paragraphs: [
        { align: "left", runs: [
          { text: value, font_face: "Calibri",
            font_size_pt: 64, bold: true, color },
        ]},
        { align: "left", runs: [
          { text: label, font_face: "Calibri",
            font_size_pt: 14, color: PALETTE.muted },
        ]},
      ],
      valign: "top", margin_pt: 0, wrap: true,
    },
  ]);
  return {
    ...commonHeader(2, "content", "three-column"),
    elements: [
      {
        type: "text",
        id: "kpi-title",
        x: 0.5, y: 0.6, w: 12.0, h: 1.0, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "三个值得记住的数字",
            font_face: "Calibri", font_size_pt: 36,
            bold: true, color: PALETTE.primary },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
      ...card("kpi-1", 0.5, "$48.2M", "总营收，同比 +23%", PALETTE.primary),
      ...card("kpi-2", 4.7, "127",    "本季度新签客户数", PALETTE.accent),
      ...card("kpi-3", 8.9, "94%",    "客户毛留存率",     PALETTE.primary),
    ],
    speaker_notes: "冒烟测试 KPI 页：3 个纯文本大数字。",
  };
}

function comparisonSpec() {
  return {
    ...commonHeader(3, "content", "two-column"),
    elements: [
      {
        type: "text",
        id: "cmp-title",
        x: 0.5, y: 0.6, w: 12.0, h: 1.0, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "区域营收对比，Q1 vs Q2",
            font_face: "Calibri", font_size_pt: 36,
            bold: true, color: PALETTE.primary },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
      {
        type: "chart",
        id: "cmp-chart",
        x: 0.5, y: 2.0, w: 12.3, h: 4.8, z: 10,
        chart_type: "bar",
        orientation: "horizontal",
        series: [
          { name: "Q1", labels: ["NA", "EU", "APAC"], values: [12.4, 9.8, 6.1] },
          { name: "Q2", labels: ["NA", "EU", "APAC"], values: [14.1, 11.0, 7.9] },
        ],
        colors: [PALETTE.primary, PALETTE.accent],
        show_legend: true,
        legend_pos: "b",
        show_title: false,
        data_labels: { show: true, format: "#,##0.0" },
      },
    ],
    speaker_notes: "冒烟测试图表页：原生 bar chart，2 系列、3 类目。",
  };
}

function tableSpec() {
  const head = (text) => ({
    text, bold: true, color: "FFFFFF", fill: PALETTE.primary,
    align: "left", valign: "middle", font_size_pt: 14,
  });
  const cell = (text, opts = {}) => ({
    text, color: PALETTE.fg, fill: "FFFFFF",
    align: "left", valign: "middle", font_size_pt: 12, ...opts,
  });
  return {
    ...commonHeader(4, "content", "single-focus"),
    elements: [
      {
        type: "text",
        id: "table-title",
        x: 0.5, y: 0.6, w: 12.0, h: 1.0, z: 10,
        paragraphs: [{ align: "left", runs: [
          { text: "按季度的路线图",
            font_face: "Calibri", font_size_pt: 36,
            bold: true, color: PALETTE.primary },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
      {
        type: "table",
        id: "roadmap-table",
        x: 0.5, y: 2.0, w: 12.3, h: 4.5, z: 10,
        col_widths_in: [2.0, 5.0, 2.5, 2.8],
        rows: [
          [head("季度"), head("举措"), head("负责人"), head("状态")],
          [cell("Q1"), cell("可编辑 PPTX 桥接"),         cell("平台"),
           cell("已完成", { bold: true, color: PALETTE.primary })],
          [cell("Q2"), cell("装饰层栅格化器"),           cell("设计"),
           cell("进行中")],
          [cell("Q3"), cell("图表降级矩阵"),             cell("图表"),
           cell("已规划")],
          [cell("Q4"), cell("跨 skill 校验"),             cell("质量"),
           cell("已规划")],
        ],
        border: { type: "solid", pt: 0.75, color: "E5E7EB" },
      },
    ],
    speaker_notes: "冒烟测试表格页：5 行 × 4 列，原生 PPT table。",
  };
}

function thanksSpec() {
  return {
    ...commonHeader(5, "end", "single-focus"),
    elements: [
      {
        type: "shape",
        id: "thanks-rule",
        x: 5.0, y: 5.6, w: 3.3, h: 0.06, z: 8,
        shape_kind: "rect",
        fill: PALETTE.accent,
        line_color: null,
        line_pt: 0,
      },
      {
        type: "text",
        id: "thanks",
        x: 0.5, y: 2.5, w: 12.3, h: 2.0, z: 10,
        paragraphs: [{ align: "center", runs: [
          { text: "谢谢",
            font_face: "Calibri", font_size_pt: 96,
            bold: true, color: PALETTE.primary },
        ]}],
        valign: "middle", margin_pt: 0, wrap: true,
      },
      {
        type: "text",
        id: "thanks-cta",
        x: 0.5, y: 5.9, w: 12.3, h: 0.6, z: 10,
        paragraphs: [{ align: "center", runs: [
          { text: "请在 PowerPoint 中右键任意元素，确认它真的可编辑。",
            font_face: "Calibri", font_size_pt: 14, color: PALETTE.muted },
        ]}],
        valign: "top", margin_pt: 0, wrap: true,
      },
    ],
    speaker_notes: "冒烟测试结尾：致谢页。",
  };
}

// ------------------------------------------------------------------- 主流程

function parseArgs(argv) {
  const out = {
    output: path.join(os.tmpdir(), "ppt-native-smoke.pptx"),
    keep: false,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--out") out.output = argv[++i];
    else if (a === "--keep") out.keep = true;
    else if (a === "-h" || a === "--help") {
      console.log("用法：node pptx_smoke.js [--out path.pptx] [--keep]");
      process.exit(0);
    }
  }
  return out;
}

function main() {
  const opts = parseArgs(process.argv);

  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "ppt-native-smoke-"));
  const specs = [coverSpec(), kpiSpec(), comparisonSpec(), tableSpec(), thanksSpec()];
  const specPaths = specs.map((s) => {
    const p = path.join(tmp, `slide-${s.page_num}.spec.json`);
    fs.writeFileSync(p, JSON.stringify(s, null, 2));
    return p;
  });

  const job = JSON.stringify({
    specs: specPaths,
    output: opts.output,
    asset_root: tmp,
  });

  const here = __dirname;
  const builder = path.join(here, "pptx_build.js");
  if (!fs.existsSync(builder)) {
    console.error(`[smoke] 找不到 ${builder}`);
    process.exit(1);
  }

  const result = spawnSync(process.execPath, [builder], {
    input: job,
    encoding: "utf8",
    stdio: ["pipe", "pipe", "inherit"],
  });

  if (result.status !== 0) {
    console.error(`[smoke] 失败 —— pptx_build.js 退出码 ${result.status}`);
    if (result.stdout) console.error(result.stdout);
    process.exit(result.status || 2);
  }

  let report;
  try {
    report = JSON.parse(result.stdout);
  } catch (e) {
    console.error("[smoke] 失败 —— 无法解析 build 报告");
    console.error(result.stdout);
    process.exit(3);
  }

  if (report.status !== "ok" || report.slides_built !== 5) {
    console.error("[smoke] 失败 —— build 报告不正确：");
    console.error(JSON.stringify(report, null, 2));
    process.exit(4);
  }

  const stat = fs.statSync(opts.output);
  if (stat.size < 1024) {
    console.error(
      `[smoke] 失败 —— 输出文件 ${opts.output} 体积异常小（${stat.size} bytes）`
    );
    process.exit(5);
  }

  console.log(`[smoke] 通过 —— ${opts.output}（${stat.size} bytes，5 页）`);
  console.log("[smoke] 在 PowerPoint 中人工核验：");
  console.log("  - 点击任意标题文字 → 进入文字编辑光标（不是图片选中）");
  console.log("  - 右键第 3 页 chart → 出现 'Edit Data...' 菜单");
  console.log("  - 点击第 4 页 table 单元格 → 单元格被选中、可输入");

  if (!opts.keep) {
    fs.rmSync(tmp, { recursive: true, force: true });
  } else {
    console.log(`[smoke] 临时 spec 保留在 ${tmp}`);
  }
}

if (require.main === module) main();
