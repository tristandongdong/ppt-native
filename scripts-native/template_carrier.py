#!/usr/bin/env python3
"""template_carrier.py — 用用户提供的 template.pptx 承载 ppt-native 的可编辑内容。

与 pptx_build.js 走的是同一份 slide-spec 契约（references/slide-spec-schema.json），
但装配载体不是「从零新建」，而是「灌进现成模板」：

  - 模板第 1 页  → 整个 PPT 的封面（把封面标题写进它的标题文本框，其余封面元素叠上）
  - 模板第 2 页  → 被克隆复用，承载所有中间内容页（toc / section / content）
  - 模板第 3 页  → 尾页，原样保留

因为 PptxGenJS 打不开现成 .pptx，这条路径改用 python-pptx（它能加载并基于版式克隆页面）。

设计要点：
  - 内容页不深拷贝 slide2 的 XML，而是 `add_slide(slide2.slide_layout)`——
    版式自带的 logo / 标题占位符 / 背景全部通过继承复现，最稳。
  - skill 自己的背景与装饰层(spec.background / decoration PNG)一律忽略，让模板背景透出。
  - 标题用模板自带占位符/文本框承载（继承模板字体配色），并从 spec 里剔除自画标题，避免重复。
  - 正文元素「原尺寸直接叠上」：保持 spec 原坐标，不做重排/缩放。

可作为库（build_with_template）或 CLI（stdin 喂 job JSON，与 pptx_build.js 同构）使用。
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.chart.data import CategoryChartData


# --------------------------------------------------------------------- 常量

# 哪些 page_type 走「克隆第 2 页」的内容路径
CONTENT_PAGE_TYPES = {"content", "toc", "section"}
TITLE_BAND_IN = 1.0  # 内容页标题提取：y < 1.0″ 视为顶部标题带

_ALIGN = {
    "left": PP_ALIGN.LEFT,
    "center": PP_ALIGN.CENTER,
    "right": PP_ALIGN.RIGHT,
    "justify": PP_ALIGN.JUSTIFY,
}
_ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
_LEGEND = {
    "b": XL_LEGEND_POSITION.BOTTOM,
    "t": XL_LEGEND_POSITION.TOP,
    "l": XL_LEGEND_POSITION.LEFT,
    "r": XL_LEGEND_POSITION.RIGHT,
}
_SHAPE_KIND = {
    "rect": MSO_SHAPE.RECTANGLE,
    "roundRect": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "chevron": MSO_SHAPE.CHEVRON,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
}


class TemplateError(Exception):
    """模板结构不满足约定时抛出。"""


# --------------------------------------------------------------------- 小工具

def sanitize_color(hex_str: Optional[str]) -> Optional[RGBColor]:
    """6 位 hex（可带 #）→ RGBColor；非法或空 → None。"""
    if not hex_str:
        return None
    v = str(hex_str).lstrip("#").upper()
    if len(v) != 6 or any(c not in "0123456789ABCDEF" for c in v):
        return None
    return RGBColor.from_string(v)


def _runs_text(text_element: Dict[str, Any]) -> str:
    """把 text 元素的全部 paragraphs/runs 拼成纯文本（段落间用空格）。"""
    parts: List[str] = []
    for para in text_element.get("paragraphs", []):
        parts.append("".join(r.get("text", "") for r in para.get("runs", [])))
    return " ".join(p for p in parts if p).strip()


def _max_font(text_element: Dict[str, Any]) -> float:
    sizes = [
        r.get("font_size_pt", 0)
        for para in text_element.get("paragraphs", [])
        for r in para.get("runs", [])
    ]
    return max(sizes) if sizes else 0.0


def extract_title(
    elements: List[Dict[str, Any]], mode: str
) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """从 elements 里挑出标题文本元素并剔除。

    mode == "hero"：取字号最大的 text（封面主标题）。
    mode == "top" ：取最靠上的 text（内容页顶部标题带）。
    返回 (标题文本 or None, 去掉标题后的 elements 拷贝)。
    """
    texts = [e for e in elements if e.get("type") == "text"]
    if not texts:
        return None, list(elements)

    if mode == "hero":
        chosen = max(texts, key=lambda e: (_max_font(e), -e.get("y", 0)))
    else:  # top
        band = [e for e in texts if e.get("y", 0) < TITLE_BAND_IN]
        pool = band or texts
        chosen = min(pool, key=lambda e: (e.get("y", 0), e.get("x", 0)))

    title = _runs_text(chosen)
    remaining = [e for e in elements if e is not chosen]
    return (title or None), remaining


# --------------------------------------------------------------- 文本写入辅助

def set_text_keep_format(text_frame, new_text: str) -> None:
    """替换 text frame 文本，但保留首段首 run 的格式（继承模板字体/配色）。"""
    paragraphs = text_frame.paragraphs
    first = paragraphs[0]
    if first.runs:
        first.runs[0].text = new_text
        for extra in first.runs[1:]:
            extra._r.getparent().remove(extra._r)
    else:
        first.add_run().text = new_text
    for extra_p in paragraphs[1:]:
        extra_p._p.getparent().remove(extra_p._p)


def _apply_run_font(font, run_spec: Dict[str, Any]) -> None:
    if run_spec.get("font_face"):
        font.name = run_spec["font_face"]
    if run_spec.get("font_size_pt") is not None:
        font.size = Pt(run_spec["font_size_pt"])
    if run_spec.get("bold") is not None:
        font.bold = bool(run_spec["bold"])
    if run_spec.get("italic") is not None:
        font.italic = bool(run_spec["italic"])
    if run_spec.get("underline"):
        font.underline = True
    color = sanitize_color(run_spec.get("color"))
    if color is not None:
        font.color.rgb = color
    spc = run_spec.get("char_spacing_pt")
    if spc:
        # OOXML a:rPr/@spc 以 1/100 pt 计
        try:
            font._rPr.set("spc", str(int(float(spc) * 100)))
        except Exception:
            pass


# ----------------------------------------------------------- 元素渲染（spec → shape）

def render_text(slide, e: Dict[str, Any]) -> None:
    tb = slide.shapes.add_textbox(
        Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"])
    )
    tf = tb.text_frame
    tf.word_wrap = e.get("wrap", True) is not False
    if e.get("valign") in _ANCHOR:
        tf.vertical_anchor = _ANCHOR[e["valign"]]
    margin = Pt(e.get("margin_pt", 0) or 0)
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = margin
    fill = sanitize_color(e.get("fill"))
    if fill is not None:
        tb.fill.solid()
        tb.fill.fore_color.rgb = fill

    first = True
    for para_spec in e.get("paragraphs", []):
        para = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        if para_spec.get("align") in _ALIGN:
            para.alignment = _ALIGN[para_spec["align"]]
        for run_spec in para_spec.get("runs", []):
            run = para.add_run()
            run.text = run_spec.get("text", "")
            _apply_run_font(run.font, run_spec)


def render_image(slide, e: Dict[str, Any], asset_root: Path) -> None:
    src = e["src_path"]
    p = Path(src)
    if not p.is_absolute():
        p = (asset_root / src).resolve()
    slide.shapes.add_picture(
        str(p), Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"])
    )


def _chart_type(e: Dict[str, Any]) -> XL_CHART_TYPE:
    kind = e.get("chart_type", "bar")
    if kind == "bar":
        return (
            XL_CHART_TYPE.BAR_CLUSTERED
            if e.get("orientation") == "horizontal"
            else XL_CHART_TYPE.COLUMN_CLUSTERED
        )
    return {
        "bar3d": XL_CHART_TYPE.THREE_D_COLUMN,
        "line": XL_CHART_TYPE.LINE,
        "pie": XL_CHART_TYPE.PIE,
        "doughnut": XL_CHART_TYPE.DOUGHNUT,
        "radar": XL_CHART_TYPE.RADAR,
        "scatter": XL_CHART_TYPE.XY_SCATTER,
        "area": XL_CHART_TYPE.AREA,
    }.get(kind, XL_CHART_TYPE.COLUMN_CLUSTERED)


def _color_chart(chart, e: Dict[str, Any]) -> None:
    colors = [sanitize_color(c) for c in (e.get("colors") or [])]
    colors = [c for c in colors if c is not None]
    if not colors:
        return
    kind = e.get("chart_type")
    try:
        plot = chart.plots[0]
    except Exception:
        return
    if kind in ("pie", "doughnut"):
        # 单系列、逐数据点上色
        try:
            points = list(plot.series[0].points)
            for i, point in enumerate(points):
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = colors[i % len(colors)]
        except Exception:
            pass
        return
    for i, series in enumerate(plot.series):
        col = colors[i % len(colors)]
        try:
            if kind == "line":
                series.format.line.color.rgb = col
            else:
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = col
        except Exception:
            pass


def render_chart(slide, e: Dict[str, Any]) -> None:
    series = e.get("series", [])
    cd = CategoryChartData()
    cd.categories = series[0].get("labels", []) if series else []
    for s in series:
        cd.add_series(s.get("name", ""), s.get("values", []))

    gframe = slide.shapes.add_chart(
        _chart_type(e),
        Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"]),
        cd,
    )
    chart = gframe.chart

    # 图例
    if e.get("show_legend") is not False:
        chart.has_legend = True
        chart.legend.position = _LEGEND.get(e.get("legend_pos", "b"), XL_LEGEND_POSITION.BOTTOM)
        chart.legend.include_in_layout = False
    else:
        chart.has_legend = False

    # 标题
    if e.get("show_title") and e.get("title"):
        chart.has_title = True
        chart.chart_title.text_frame.text = e["title"]
    else:
        chart.has_title = False

    # 数据标签
    dl = e.get("data_labels") or {}
    if dl.get("show"):
        try:
            plot = chart.plots[0]
            plot.has_data_labels = True
            if dl.get("format"):
                plot.data_labels.number_format = dl["format"]
                plot.data_labels.number_format_is_linked = False
        except Exception:
            pass

    # 轴标签颜色（饼/环无轴，吞掉异常）
    for axis_name, key in (("category_axis", "cat_axis_label_color"),
                           ("value_axis", "val_axis_label_color")):
        col = sanitize_color(e.get(key))
        if col is None:
            continue
        try:
            getattr(chart, axis_name).tick_labels.font.color.rgb = col
        except Exception:
            pass

    _color_chart(chart, e)


def render_table(slide, e: Dict[str, Any]) -> None:
    rows = e.get("rows", [])
    nrows = len(rows)
    ncols = max(len(r) for r in rows)
    gframe = slide.shapes.add_table(
        nrows, ncols, Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"])
    )
    tbl = gframe.table
    # 关掉默认表格样式的特殊行列/斑马纹，让逐格 fill 生效
    tbl.first_row = tbl.last_row = tbl.first_col = tbl.last_col = False
    tbl.horz_banding = tbl.vert_banding = False

    widths = e.get("col_widths_in")
    if widths:
        for i, wd in enumerate(widths[:ncols]):
            tbl.columns[i].width = Inches(wd)

    for r, row in enumerate(rows):
        for c, cell_spec in enumerate(row):
            cell = tbl.cell(r, c)
            cell.text = cell_spec.get("text", "")
            if cell_spec.get("valign") in _ANCHOR:
                cell.vertical_anchor = _ANCHOR[cell_spec["valign"]]
            para = cell.text_frame.paragraphs[0]
            if cell_spec.get("align") in _ALIGN:
                para.alignment = _ALIGN[cell_spec["align"]]
            run = para.runs[0] if para.runs else para.add_run()
            _apply_run_font(
                run.font,
                {
                    "font_face": cell_spec.get("font_face"),
                    "font_size_pt": cell_spec.get("font_size_pt"),
                    "bold": cell_spec.get("bold"),
                    "italic": cell_spec.get("italic"),
                    "color": cell_spec.get("color"),
                },
            )
            fill = sanitize_color(cell_spec.get("fill"))
            if fill is not None:
                cell.fill.solid()
                cell.fill.fore_color.rgb = fill
            elif "fill" in cell_spec:  # 显式 null → 无填充
                cell.fill.background()


def render_shape(slide, e: Dict[str, Any]) -> None:
    kind = e.get("shape_kind", "rect")
    fill = sanitize_color(e.get("fill"))
    line = sanitize_color(e.get("line_color"))

    if kind == "line":
        conn = slide.shapes.add_connector(
            MSO_CONNECTOR.STRAIGHT,
            Inches(e["x"]), Inches(e["y"]),
            Inches(e["x"] + e["w"]), Inches(e["y"] + e["h"]),
        )
        col = line or fill
        if col is not None:
            conn.line.color.rgb = col
        if e.get("line_pt"):
            conn.line.width = Pt(e["line_pt"])
        return

    shp = slide.shapes.add_shape(
        _SHAPE_KIND.get(kind, MSO_SHAPE.RECTANGLE),
        Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"]),
    )

    if fill is not None:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    else:
        shp.fill.background()

    # roundRect 与 accent 边框不并存（与 pptx_build.js 同策略）
    use_line = kind != "roundRect" and line is not None
    if use_line:
        shp.line.color.rgb = line
        shp.line.width = Pt(e.get("line_pt") or 0.75)
    else:
        shp.line.fill.background()

    if kind == "roundRect" and isinstance(e.get("rounded_corner_in"), (int, float)):
        try:
            short = max(0.01, min(e["w"], e["h"]))
            shp.adjustments[0] = max(0.0, min(0.5, e["rounded_corner_in"] / short))
        except Exception:
            pass


_DISPATCH = {
    "text": lambda slide, e, root: render_text(slide, e),
    "image": lambda slide, e, root: render_image(slide, e, root),
    "chart": lambda slide, e, root: render_chart(slide, e),
    "table": lambda slide, e, root: render_table(slide, e),
    "shape": lambda slide, e, root: render_shape(slide, e),
}


def render_elements(slide, elements: List[Dict[str, Any]], asset_root: Path) -> int:
    """按 z 顺序把 elements 渲染到 slide；返回成功渲染数。"""
    ordered = sorted(elements, key=lambda el: el.get("z", 0))
    count = 0
    for e in ordered:
        fn = _DISPATCH.get(e.get("type"))
        if fn is None:
            raise TemplateError(f"未知元素 type \"{e.get('type')}\"")
        fn(slide, e, asset_root)
        count += 1
    return count


# ----------------------------------------------------------- 模板/页面操作

def _find_cover_text_box(slide):
    """封面标题文本框：优先名为「文本框…」的，其次第一个非图片可写文本框。"""
    candidates = [s for s in slide.shapes if s.has_text_frame]
    for s in candidates:
        if "文本框" in (s.name or ""):
            return s
    return candidates[0] if candidates else None


def _slide_part_to_sldId(prs):
    """{ slide_part : <p:sldId> element } 映射。"""
    mapping = {}
    for sldId in list(prs.slides._sldIdLst):
        rId = sldId.get(qn("r:id"))
        mapping[prs.part.related_part(rId)] = (sldId, rId)
    return mapping


def reorder_and_prune(prs, ordered_slides: List) -> None:
    """重排 sldIdLst 为 ordered_slides 的顺序，并删除不在列表里的页（含其 rel）。"""
    sldIdLst = prs.slides._sldIdLst
    mapping = _slide_part_to_sldId(prs)
    for sldId, _ in mapping.values():
        sldIdLst.remove(sldId)
    kept = set()
    for s in ordered_slides:
        sldId, _ = mapping[s.part]
        sldIdLst.append(sldId)
        kept.add(s.part)
    for part, (_, rId) in mapping.items():
        if part not in kept:
            prs.part.drop_rel(rId)


def clone_body_slide(prs, body_slide):
    """基于 body_slide 的版式新建一页——版式自带的 logo/背景/标题占位符全部继承复现。"""
    return prs.slides.add_slide(body_slide.slide_layout)


# ----------------------------------------------------------- 主装配

def build_with_template(
    specs: List[str],
    output: str,
    template_path: str,
    asset_root: Optional[str] = None,
) -> Dict[str, Any]:
    """用 template.pptx 承载 specs，写出 output。返回报告 dict。"""
    tpl = Path(template_path)
    if not tpl.is_file():
        raise TemplateError(f"模板文件不存在：{template_path}")
    prs = Presentation(str(tpl))
    if len(prs.slides) < 3:
        raise TemplateError(
            "模板至少需 3 页（页1=封面 / 页2=内容母版 / 页3=尾页）；"
            f"当前只有 {len(prs.slides)} 页"
        )

    root = Path(asset_root) if asset_root else (Path(specs[0]).parent if specs else Path.cwd())
    cover_slide = prs.slides[0]
    body_slide = prs.slides[1]
    end_slide = prs.slides[2]

    # 读入并按 page_num 排序
    loaded = []
    for sp in specs:
        spec = json.loads(Path(sp).read_text(encoding="utf-8"))
        loaded.append((sp, spec))
    loaded.sort(key=lambda t: t[1].get("page_num", 0))

    pages_report: List[Dict[str, Any]] = []
    content_clones: List = []

    for sp, spec in loaded:
        ptype = spec.get("page_type", "content")
        elements = spec.get("elements", [])
        entry = {"spec": sp, "page_num": spec.get("page_num"), "page_type": ptype}

        if ptype == "cover":
            title, rest = extract_title(elements, mode="hero")
            entry["title"] = title
            if title:
                box = _find_cover_text_box(cover_slide)
                if box is not None:
                    set_text_keep_format(box.text_frame, title)
            entry["elements_rendered"] = render_elements(cover_slide, rest, root)
            entry["carrier"] = "template-page-1"

        elif ptype == "end":
            # 尾页：模板第 3 页原样保留，忽略 end spec 内容
            entry["carrier"] = "template-page-3 (as-is)"
            entry["elements_rendered"] = 0
            entry["note"] = "end spec content ignored by design"

        else:  # content / toc / section / 其它 → 克隆第 2 页
            slide = clone_body_slide(prs, body_slide)
            content_clones.append(slide)
            title, rest = extract_title(elements, mode="top")
            entry["title"] = title
            if title and slide.shapes.title is not None:
                set_text_keep_format(slide.shapes.title.text_frame, title)
            entry["elements_rendered"] = render_elements(slide, rest, root)
            entry["overlap_title_band"] = sum(
                1 for e in rest if e.get("y", 99) < TITLE_BAND_IN
            )
            entry["carrier"] = "template-page-2 (clone)"

        pages_report.append(entry)

    # 重排：封面 → 内容克隆页（按出现顺序，已按 page_num 排过）→ 尾页；删除模板原始第 2 页
    reorder_and_prune(prs, [cover_slide, *content_clones, end_slide])

    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))

    return {
        "status": "ok",
        "mode": "template",
        "template": str(tpl),
        "output": str(out),
        "slides_built": len(content_clones) + 2,
        "content_pages": len(content_clones),
        "pages": pages_report,
    }


# --------------------------------------------------------------------- CLI

def main() -> None:
    """stdin 喂 job JSON：{ specs, output, template, asset_root }（与 pptx_build.js 同构）。"""
    raw = sys.stdin.read()
    if not raw.strip():
        sys.stderr.write("[template_carrier] stdin 为空 —— 期望 job JSON\n")
        sys.exit(1)
    try:
        job = json.loads(raw)
    except json.JSONDecodeError as err:
        sys.stderr.write(f"[template_carrier] stdin 非合法 JSON：{err}\n")
        sys.exit(1)

    for field in ("specs", "output", "template"):
        if not job.get(field):
            sys.stderr.write(f"[template_carrier] job 缺少 '{field}'\n")
            sys.exit(1)

    try:
        report = build_with_template(
            job["specs"], job["output"], job["template"], job.get("asset_root")
        )
    except TemplateError as err:
        sys.stdout.write(json.dumps({"status": "error", "message": str(err)}) + "\n")
        sys.exit(2)

    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
