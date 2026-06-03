#!/usr/bin/env python3
"""pptx_template_smoke.py — template 承载路径的冒烟自检。

手写 5 份 slide spec（封面 / KPI 文本 / 对比柱图 / 表格 / 尾页），用给定的
template.pptx 走 template_carrier.build_with_template 装配，验证：
  - 能加载模板、克隆第 2 页、重排页序
  - 5 种元素类型（text / shape / chart / table）都能渲染到模板页上
  - 输出页数 = 封面 + N 内容 + 尾页

用法：
    python3 pptx_template_smoke.py --template /path/to/template.pptx [--out out.pptx] [--keep]
退出码 0 = 通过。
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import template_carrier  # noqa: E402

PALETTE = {
    "primary": "1E2761", "secondary": "CADCFC", "accent": "F96167",
    "bg": "FFFFFF", "fg": "111111", "muted": "667085",
}
FONTS = {"heading": "Calibri", "body": "Calibri", "mono": "Consolas"}
SIZE = {"w": 13.333, "h": 7.5}


def header(page_num, page_type, layout_hint):
    return {
        "spec_version": "1.0.0", "page_num": page_num, "page_type": page_type,
        "layout_hint": layout_hint, "theme_palette": PALETTE, "fonts": FONTS,
        "slide_size": SIZE, "background": {"type": "solid", "fallback_solid": PALETTE["bg"]},
    }


def text_el(id, x, y, w, h, runs, align="left", z=10):
    return {"type": "text", "id": id, "x": x, "y": y, "w": w, "h": h, "z": z,
            "paragraphs": [{"align": align, "runs": runs}], "valign": "top", "wrap": True}


def cover_spec():
    s = header(1, "cover", "single-focus")
    s["elements"] = [
        text_el("cover-eyebrow", 0.5, 0.6, 7.0, 0.4,
                [{"text": "TEMPLATE 冒烟测试", "font_face": "Calibri",
                  "font_size_pt": 12, "bold": True, "color": PALETTE["muted"]}]),
        text_el("cover-title", 0.5, 2.5, 11.5, 2.5,
                [{"text": "用模板承载可编辑内容", "font_face": "Calibri",
                  "font_size_pt": 56, "bold": True, "color": PALETTE["primary"]}]),
        text_el("cover-subtitle", 0.5, 5.4, 10.0, 0.8,
                [{"text": "封面标题应写进模板第 1 页的标题文本框",
                  "font_face": "Calibri", "font_size_pt": 18, "color": PALETTE["muted"]}]),
    ]
    return s


def kpi_spec():
    s = header(2, "content", "three-column")
    els = [text_el("kpi-title", 0.5, 0.45, 9.0, 0.6,
                   [{"text": "三个值得记住的数字", "font_face": "Calibri",
                     "font_size_pt": 28, "bold": True, "color": PALETTE["primary"]}])]
    for i, (x, val, lab, col) in enumerate([
        (0.5, "$48.2M", "总营收，同比 +23%", PALETTE["primary"]),
        (4.7, "127", "本季度新签客户数", PALETTE["accent"]),
        (8.9, "94%", "客户毛留存率", PALETTE["primary"]),
    ]):
        els.append({"type": "text", "id": f"kpi-{i}", "x": x, "y": 2.5, "w": 4.0, "h": 1.5,
                    "z": 10, "valign": "top", "wrap": True, "paragraphs": [
                        {"align": "left", "runs": [{"text": val, "font_face": "Calibri",
                         "font_size_pt": 60, "bold": True, "color": col}]},
                        {"align": "left", "runs": [{"text": lab, "font_face": "Calibri",
                         "font_size_pt": 14, "color": PALETTE["muted"]}]}]})
    s["elements"] = els
    return s


def comparison_spec():
    s = header(3, "content", "two-column")
    s["elements"] = [
        text_el("cmp-title", 0.5, 0.45, 9.0, 0.6,
                [{"text": "区域营收对比", "font_face": "Calibri",
                  "font_size_pt": 28, "bold": True, "color": PALETTE["primary"]}]),
        {"type": "chart", "id": "cmp-chart", "x": 0.7, "y": 1.6, "w": 11.9, "h": 5.2, "z": 10,
         "chart_type": "bar", "orientation": "vertical",
         "series": [
             {"name": "Q1", "labels": ["NA", "EU", "APAC"], "values": [12.4, 9.8, 6.1]},
             {"name": "Q2", "labels": ["NA", "EU", "APAC"], "values": [14.1, 11.0, 7.9]}],
         "colors": [PALETTE["primary"], PALETTE["accent"]],
         "show_legend": True, "legend_pos": "b", "show_title": False,
         "data_labels": {"show": True, "format": "#,##0.0"}},
    ]
    return s


def table_spec():
    s = header(4, "content", "single-focus")

    def head(t):
        return {"text": t, "bold": True, "color": "FFFFFF", "fill": PALETTE["primary"],
                "align": "left", "valign": "middle", "font_size_pt": 14}

    def cell(t, **kw):
        base = {"text": t, "color": PALETTE["fg"], "fill": "FFFFFF",
                "align": "left", "valign": "middle", "font_size_pt": 12}
        base.update(kw)
        return base

    s["elements"] = [
        text_el("table-title", 0.5, 0.45, 9.0, 0.6,
                [{"text": "按季度的路线图", "font_face": "Calibri",
                  "font_size_pt": 28, "bold": True, "color": PALETTE["primary"]}]),
        {"type": "table", "id": "roadmap", "x": 0.7, "y": 1.6, "w": 11.9, "h": 4.5, "z": 10,
         "col_widths_in": [2.0, 5.0, 2.5, 2.4], "rows": [
             [head("季度"), head("举措"), head("负责人"), head("状态")],
             [cell("Q1"), cell("模板承载桥接"), cell("平台"),
              cell("已完成", bold=True, color=PALETTE["primary"])],
             [cell("Q2"), cell("克隆与重排"), cell("引擎"), cell("进行中")],
             [cell("Q3"), cell("图表降级矩阵"), cell("图表"), cell("已规划")]],
         "border": {"type": "solid", "pt": 0.75, "color": "E5E7EB"}},
    ]
    return s


def thanks_spec():
    return {**header(5, "end", "single-focus"), "elements": [
        text_el("thanks", 0.5, 2.5, 12.3, 2.0,
                [{"text": "谢谢", "font_face": "Calibri", "font_size_pt": 96,
                  "bold": True, "color": PALETTE["primary"]}], align="center")]}


def main():
    ap = argparse.ArgumentParser(prog="pptx_template_smoke")
    ap.add_argument("--template", required=True, type=Path)
    ap.add_argument("--out", type=Path,
                    default=Path(tempfile.gettempdir()) / "ppt-native-template-smoke.pptx")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    if not args.template.is_file():
        print(f"[smoke] 模板不存在：{args.template}", file=sys.stderr)
        sys.exit(2)

    tmp = Path(tempfile.mkdtemp(prefix="ppt-native-tpl-smoke-"))
    specs = [cover_spec(), kpi_spec(), comparison_spec(), table_spec(), thanks_spec()]
    spec_paths = []
    for sp in specs:
        p = tmp / f"slide-{sp['page_num']}.spec.json"
        p.write_text(json.dumps(sp, ensure_ascii=False, indent=2), encoding="utf-8")
        spec_paths.append(str(p))

    try:
        report = template_carrier.build_with_template(
            spec_paths, str(args.out), str(args.template), asset_root=str(tmp))
    except Exception as err:  # noqa: BLE001
        print(f"[smoke] 失败 —— 装配抛错：{err}", file=sys.stderr)
        sys.exit(3)

    if report.get("status") != "ok":
        print("[smoke] 失败 —— 报告非 ok：", file=sys.stderr)
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(4)

    # 3 内容页 + 封面 + 尾页 = 5
    if report.get("slides_built") != 5 or report.get("content_pages") != 3:
        print("[smoke] 失败 —— 页数不符：", file=sys.stderr)
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(5)

    size = args.out.stat().st_size
    if size < 1024:
        print(f"[smoke] 失败 —— 输出体积异常小（{size} bytes）", file=sys.stderr)
        sys.exit(6)

    print(f"[smoke] 通过 —— {args.out}（{size} bytes，5 页：封面+3内容+尾页）")
    print("[smoke] 在 PowerPoint 中人工核验：")
    print("  - 第 1 页 = 模板封面背景，主标题已替换")
    print("  - 中间 3 页 = 模板第 2 页的标题栏 + logo + 背景，正文叠在其上")
    print("  - 最后一页 = 模板尾页原样")
    print("  - 右键第 3 页 chart 有 'Edit Data...'；第 4 页 table 单元格可编辑")

    if not args.keep:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print(f"[smoke] 临时 spec 保留在 {tmp}")


if __name__ == "__main__":
    main()
