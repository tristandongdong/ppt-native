#!/usr/bin/env node
/*
 * pptx_build.js —— ppt-native 的载体级生成器。
 *
 * 通过 stdin 读入一份 JSON 任务（描述要装配的 slide spec），用
 * PptxGenJS 原生 API 渲染（真正的 text frame、原生 chart、原生 table、
 * 独立 image），然后写出一份 .pptx。
 *
 * 任务结构（stdin）：
 *   {
 *     "specs":  ["/abs/path/slide-1.spec.json", ...],
 *     "output": "/abs/path/presentation-native.pptx",
 *     "asset_root": "/abs/path/run-dir"        // 可选；用于解析相对的
 *                                              // image_path / src_path
 *   }
 *
 * 输出（stdout）：JSON 报告
 *   { "status": "ok"|"error", "slides_built": N, "errors": [...] }
 *
 * 注意：status 字段值 "ok" / "error" 属于程序契约（pptx_build.py 按字面比较），
 * 保持英文不翻译。errors[].message / 注释 / 抛出的 Error 信息已中文化。
 */

"use strict";

const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");

// ----------------------------------------------------------------------- 工具

function die(msg, extra) {
  process.stderr.write(`[pptx_build] ERROR: ${msg}\n`);
  if (extra) process.stderr.write(JSON.stringify(extra, null, 2) + "\n");
  process.exit(1);
}

function readStdin() {
  return new Promise((resolve, reject) => {
    let buf = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (c) => (buf += c));
    process.stdin.on("end", () => resolve(buf));
    process.stdin.on("error", reject);
  });
}

function sanitizeColor(hex) {
  if (hex === null || hex === undefined) return undefined;
  const v = String(hex).replace(/^#/, "").toUpperCase();
  if (!/^[0-9A-F]{6}$/.test(v)) {
    throw new Error(
      `颜色 "${hex}" 不合法 —— 必须是 6 位 hex 且不带 '#' 前缀`
    );
  }
  return v;
}

// PptxGenJS 会原地 mutate options 对象，因此每次调用都必须传入全新的深拷贝。
function fresh(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function resolveAsset(p, root) {
  if (!p) return p;
  if (path.isAbsolute(p)) return p;
  return path.resolve(root || process.cwd(), p);
}

// --------------------------------------------------------------- 文本辅助函数

// 把 spec 的 paragraphs[].runs[] 转换为 PptxGenJS 的 textArr（扁平数组，
// 段落分隔由 breakLine 标记表达）。
function paragraphsToTextArr(paragraphs) {
  const out = [];
  paragraphs.forEach((p, pi) => {
    const align = p.align || "left";
    const last = p.runs.length - 1;
    p.runs.forEach((r, ri) => {
      const opts = {
        bold: r.bold || false,
        italic: r.italic || false,
        underline: r.underline ? { style: "sng" } : undefined,
        fontFace: r.font_face,
        fontSize: r.font_size_pt,
        color: sanitizeColor(r.color),
        align,
        charSpacing: r.char_spacing_pt,
      };
      const isLastRunOfParagraph = ri === last;
      const isLastParagraph = pi === paragraphs.length - 1;
      if (isLastRunOfParagraph && !isLastParagraph) {
        opts.breakLine = true;
      }
      out.push({ text: r.text, options: opts });
    });
  });
  return out;
}

// ------------------------------------------------------------- chart 类型分发

function chartTypeOf(pres, kind) {
  // pres.charts 是 PptxGenJS 暴露的 enum 对象。
  const map = {
    bar: pres.charts.BAR,
    bar3d: pres.charts.BAR3D,
    line: pres.charts.LINE,
    pie: pres.charts.PIE,
    doughnut: pres.charts.DOUGHNUT,
    radar: pres.charts.RADAR,
    scatter: pres.charts.SCATTER,
    area: pres.charts.AREA,
  };
  return map[kind] || pres.charts.BAR;
}

function shapeKindOf(pres, kind) {
  const map = {
    rect: pres.shapes.RECTANGLE,
    roundRect: pres.shapes.ROUNDED_RECTANGLE,
    ellipse: pres.shapes.OVAL,
    line: pres.shapes.LINE,
    chevron: pres.shapes.CHEVRON,
    triangle: pres.shapes.TRIANGLE,
  };
  return map[kind] || pres.shapes.RECTANGLE;
}

// --------------------------------------------------------------- 元素装配函数

function addText(slide, e) {
  const textArr = paragraphsToTextArr(e.paragraphs);
  slide.addText(
    textArr,
    fresh({
      x: e.x,
      y: e.y,
      w: e.w,
      h: e.h,
      valign: e.valign || "top",
      margin: e.margin_pt || 0,
      fill: e.fill ? { color: sanitizeColor(e.fill) } : undefined,
      autoFit: !!e.shrink_to_fit,
      wrap: e.wrap !== false,
    })
  );
}

function addImage(slide, e, assetRoot) {
  const opts = {
    path: resolveAsset(e.src_path, assetRoot),
    x: e.x,
    y: e.y,
    w: e.w,
    h: e.h,
    altText: e.alt,
  };
  if (e.sizing) {
    // PptxGenJS 接收对象：{ type: "contain"|"cover"|"crop", w, h }
    const t = e.sizing === "fill" ? "crop" : e.sizing;
    opts.sizing = { type: t, w: e.w, h: e.h };
  }
  slide.addImage(fresh(opts));
}

function addChart(slide, pres, e) {
  const data = e.series.map((s) => ({
    name: s.name,
    labels: s.labels.slice(),
    values: s.values.slice(),
  }));
  const chartType = chartTypeOf(pres, e.chart_type);
  const opts = {
    x: e.x,
    y: e.y,
    w: e.w,
    h: e.h,
    chartColors: (e.colors || []).map(sanitizeColor),
    showLegend: e.show_legend !== false,
    legendPos: e.legend_pos || "b",
    showTitle: !!e.show_title,
    title: e.title,
    titleFontSize: e.title_font_pt,
    showValue: !!(e.data_labels && e.data_labels.show),
    dataLabelFormatCode: e.data_labels && e.data_labels.format,
    catAxisLabelColor: sanitizeColor(e.cat_axis_label_color),
    valAxisLabelColor: sanitizeColor(e.val_axis_label_color),
  };
  if (e.chart_type === "bar" && e.orientation === "horizontal") {
    opts.barDir = "bar";
  } else if (e.chart_type === "bar") {
    opts.barDir = "col";
  }
  slide.addChart(chartType, data, fresh(opts));
}

function addTable(slide, e) {
  const rows = e.rows.map((row) =>
    row.map((cell) => ({
      text: cell.text,
      options: {
        bold: cell.bold,
        italic: cell.italic,
        color: sanitizeColor(cell.color),
        fill: cell.fill ? { color: sanitizeColor(cell.fill) } : undefined,
        align: cell.align || "left",
        valign: cell.valign || "middle",
        fontSize: cell.font_size_pt,
        fontFace: cell.font_face,
      },
    }))
  );
  const opts = {
    x: e.x,
    y: e.y,
    w: e.w,
    h: e.h,
    colW: e.col_widths_in,
    border: e.border
      ? {
          type: e.border.type,
          pt: e.border.pt,
          color: sanitizeColor(e.border.color),
        }
      : undefined,
  };
  slide.addTable(rows, fresh(opts));
}

function addShape(slide, pres, e) {
  const kind = shapeKindOf(pres, e.shape_kind);
  // roundRect + accent 边框组合在 PptxGenJS 里有问题 ——
  // 当 shape_kind === "roundRect" 时强制不画 line。
  const useLine =
    e.shape_kind !== "roundRect" &&
    e.line_color !== null &&
    e.line_color !== undefined;
  const opts = {
    x: e.x,
    y: e.y,
    w: e.w,
    h: e.h,
    fill: e.fill ? { color: sanitizeColor(e.fill) } : { type: "none" },
    line: useLine
      ? { color: sanitizeColor(e.line_color), pt: e.line_pt || 0.75 }
      : { type: "none" },
  };
  if (
    e.shape_kind === "roundRect" &&
    typeof e.rounded_corner_in === "number"
  ) {
    opts.rectRadius = e.rounded_corner_in;
  }
  slide.addShape(kind, fresh(opts));
}

// ------------------------------------------------------------------ 类型分发

const DISPATCH = {
  text: (s, p, e, root) => addText(s, e),
  image: (s, p, e, root) => addImage(s, e, root),
  chart: (s, p, e, root) => addChart(s, p, e),
  table: (s, p, e, root) => addTable(s, e),
  shape: (s, p, e, root) => addShape(s, p, e),
};

// --------------------------------------------------------------- 单页装配

function buildSlide(pres, spec, assetRoot) {
  const slide = pres.addSlide();

  // 背景层
  const bg = spec.background || {};
  if (bg.type === "image" && bg.image_path) {
    const p = resolveAsset(bg.image_path, assetRoot);
    if (fs.existsSync(p)) {
      slide.background = { path: p };
    } else if (bg.fallback_solid) {
      slide.background = { color: sanitizeColor(bg.fallback_solid) };
    } else {
      slide.background = { color: "FFFFFF" };
    }
  } else if (bg.type === "solid" && bg.fallback_solid) {
    slide.background = { color: sanitizeColor(bg.fallback_solid) };
  }

  // 演讲者备注
  if (spec.speaker_notes) slide.addNotes(spec.speaker_notes);

  // 元素按 z 顺序绘制（z 越小越先画 → 在最底层）
  const elements = (spec.elements || [])
    .slice()
    .sort((a, b) => (a.z || 0) - (b.z || 0));
  for (const e of elements) {
    const fn = DISPATCH[e.type];
    if (!fn) {
      throw new Error(
        `第 ${spec.page_num} 页存在未知元素 type "${e.type}"`
      );
    }
    fn(slide, pres, e, assetRoot);
  }
}

// --------------------------------------------------------------- 入口

async function main() {
  const raw = await readStdin();
  if (!raw.trim()) die("stdin 为空 —— 期望传入 job JSON");
  let job;
  try {
    job = JSON.parse(raw);
  } catch (err) {
    die(`stdin 不是合法 JSON：${err.message}`);
  }
  if (!job.specs || !job.output)
    die("job 必须包含 'specs' 与 'output' 字段");

  const pres = new PptxGenJS();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.author = "ppt-native";
  pres.title = path.basename(job.output, ".pptx");

  const errors = [];
  let built = 0;

  // 顺序稳定：优先按 page_num 排序，其次按 spec 路径
  const loaded = job.specs.map((p) => {
    const spec = JSON.parse(fs.readFileSync(p, "utf8"));
    return { path: p, spec };
  });
  loaded.sort((a, b) => (a.spec.page_num || 0) - (b.spec.page_num || 0));

  for (const { path: specPath, spec } of loaded) {
    try {
      buildSlide(pres, spec, job.asset_root);
      built++;
    } catch (err) {
      errors.push({
        spec: specPath,
        page_num: spec.page_num,
        message: err.message,
      });
    }
  }

  if (errors.length) {
    process.stdout.write(
      JSON.stringify(
        { status: "error", slides_built: built, errors },
        null,
        2
      ) + "\n"
    );
    process.exit(2);
  }

  await pres.writeFile({ fileName: job.output });
  process.stdout.write(
    JSON.stringify(
      { status: "ok", slides_built: built, output: job.output },
      null,
      2
    ) + "\n"
  );
}

main().catch((err) => die(err.message || String(err)));

module.exports = {
  sanitizeColor,
  fresh,
  paragraphsToTextArr,
  buildSlide,
};
