#!/usr/bin/env python3
"""slide_spec_validator.py —— pptx_build 之前的校验闸门。

两轮校验：
  1. 用 references/slide-spec-schema.json 做 JSON Schema 校验
     （类型、enum、required 字段、color 正则、几何边界）。
  2. JSON Schema 表达不了的跨规则：
     - 几何：x + w <= slide.w + 0.05、y + h <= slide.h + 0.05
     - chart 系列：每个 series.labels.length == series.values.length；
       且 bar/line/area/radar 类型下所有系列共享相同 labels
     - HTML 漂移检查（可选，传 --html 时启用）：HTML 中每个
       data-card-id 必须在 elements[].id 出现，反之亦然
     - background image_path / image src_path 在传入 --asset-root 时检查存在
     - shape_kind=roundRect 不允许带非空的 line_color

退出码：
  0  无任何 errors
  1  存在校验 errors（仍会写报告）
  2  spec / schema 无法解析或 IO 失败

用法：
    python3 slide_spec_validator.py
        --spec slides/slide-3.spec.json
        --schema references/slide-spec-schema.json
        [--html slides/slide-3.html]
        [--asset-root /abs/path/run-dir]
        [--report report.json]

注意：Issue.code 字段（如 DRIFT_HTML_NOT_IN_SPEC、GEOM_OVERFLOW_X 等）属于
程序契约，会被 tpl-page-review.md 按字面引用，**保持英文不翻译**。message
字段是给人看的，已译为中文。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


# --------------------------------------------------------------- 结果类型


@dataclass
class Issue:
    level: str          # "error" | "warning"
    code: str
    message: str
    path: str = ""


@dataclass
class Report:
    spec_path: str
    schema_path: str
    html_path: Optional[str] = None
    ok: bool = True
    errors: List[Issue] = field(default_factory=list)
    warnings: List[Issue] = field(default_factory=list)

    def add(self, issue: Issue) -> None:
        if issue.level == "error":
            self.errors.append(issue)
            self.ok = False
        else:
            self.warnings.append(issue)


# --------------------------------------------------------------- schema 层


def _validate_schema(spec: Any, schema: Any, report: Report) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        report.add(Issue(
            "error", "DEPENDENCY_MISSING",
            "缺少 Python 依赖 'jsonschema'。请运行：pip install jsonschema",
        ))
        return

    validator = Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(spec), key=lambda e: list(e.path)):
        path = "/".join(str(p) for p in err.absolute_path) or "<root>"
        report.add(Issue(
            level="error",
            code="SCHEMA",
            message=err.message,
            path=path,
        ))


# --------------------------------------------------------------- 跨规则


_HEX6 = re.compile(r"^[0-9A-F]{6}$")


def _check_geometry(spec: Dict[str, Any], report: Report) -> None:
    slide_w = float(spec.get("slide_size", {}).get("w", 13.333))
    slide_h = float(spec.get("slide_size", {}).get("h", 7.5))
    tol = 0.05

    for i, e in enumerate(spec.get("elements", []) or []):
        x = float(e.get("x", 0))
        y = float(e.get("y", 0))
        w = float(e.get("w", 0))
        h = float(e.get("h", 0))
        if x + w > slide_w + tol:
            report.add(Issue(
                "error", "GEOM_OVERFLOW_X",
                f"x+w ({x + w:.2f}) 超出 slide.w ({slide_w}) "
                f"且超过容差 {tol}",
                path=f"elements/{i}",
            ))
        if y + h > slide_h + tol:
            report.add(Issue(
                "error", "GEOM_OVERFLOW_Y",
                f"y+h ({y + h:.2f}) 超出 slide.h ({slide_h}) "
                f"且超过容差 {tol}",
                path=f"elements/{i}",
            ))


def _check_chart(spec: Dict[str, Any], report: Report) -> None:
    shared_label_types = {"bar", "line", "area", "radar"}
    for i, e in enumerate(spec.get("elements", []) or []):
        if e.get("type") != "chart":
            continue
        ctype = e.get("chart_type")
        series = e.get("series") or []
        if not series:
            report.add(Issue(
                "error", "CHART_NO_SERIES",
                "chart 元素未提供 series",
                path=f"elements/{i}",
            ))
            continue
        for si, s in enumerate(series):
            labels = s.get("labels") or []
            values = s.get("values") or []
            if len(labels) != len(values):
                report.add(Issue(
                    "error", "CHART_SERIES_LEN",
                    f"series[{si}] 的 labels({len(labels)}) "
                    f"与 values({len(values)}) 长度不一致",
                    path=f"elements/{i}/series/{si}",
                ))
        if ctype in shared_label_types and len(series) > 1:
            first = list(series[0].get("labels") or [])
            for si, s in enumerate(series[1:], start=1):
                if list(s.get("labels") or []) != first:
                    report.add(Issue(
                        "error", "CHART_LABELS_MISMATCH",
                        f"chart_type={ctype} 要求所有系列共享相同的 labels；"
                        f"series[{si}] 与 series[0] 不一致",
                        path=f"elements/{i}/series/{si}/labels",
                    ))
        colors = e.get("colors") or []
        if 0 < len(colors) < len(series):
            report.add(Issue(
                "warning", "CHART_COLORS_SHORT",
                f"colors[{len(colors)}] 短于 series[{len(series)}] —— "
                f"PptxGenJS 会循环复用调色板",
                path=f"elements/{i}/colors",
            ))


def _check_shape(spec: Dict[str, Any], report: Report) -> None:
    for i, e in enumerate(spec.get("elements", []) or []):
        if e.get("type") != "shape":
            continue
        if e.get("shape_kind") == "roundRect" and e.get("line_color") not in (
            None, "", False
        ):
            report.add(Issue(
                "error", "SHAPE_ROUNDRECT_BORDER",
                "roundRect 配非空 line_color 在 PptxGenJS 中不可靠；"
                "请改用 rect+line 或 roundRect+fill（line_color=null）",
                path=f"elements/{i}",
            ))


def _check_colors(spec: Dict[str, Any], report: Report) -> None:
    color_keys = {
        "color", "fill", "line_color", "fallback_solid",
        "cat_axis_label_color", "val_axis_label_color",
    }

    def walk(node: Any, prefix: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                here = f"{prefix}/{k}"
                if k in color_keys and isinstance(v, str):
                    if not _HEX6.match(v):
                        report.add(Issue(
                            "error", "COLOR_FORMAT",
                            f"{k}={v!r} 不符合 6 位大写 hex 且不带 '#' 的要求",
                            path=here,
                        ))
                walk(v, here)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{prefix}/{i}")

    walk(spec, "")


def _check_assets(
    spec: Dict[str, Any],
    asset_root: Optional[Path],
    report: Report,
) -> None:
    if asset_root is None:
        return
    bg = (spec.get("background") or {})
    if bg.get("type") == "image":
        ip = bg.get("image_path")
        if ip:
            full = asset_root / ip if not Path(ip).is_absolute() else Path(ip)
            if not full.exists():
                report.add(Issue(
                    "warning", "DECORATION_MISSING",
                    f"background.image_path 文件不存在：{full}"
                    "（pptx_build 将回退到纯色背景）",
                    path="background/image_path",
                ))
    for i, e in enumerate(spec.get("elements", []) or []):
        if e.get("type") != "image":
            continue
        src = e.get("src_path")
        if not src:
            continue
        full = asset_root / src if not Path(src).is_absolute() else Path(src)
        if not full.exists():
            report.add(Issue(
                "error", "IMAGE_MISSING",
                f"image.src_path 文件不存在：{full}",
                path=f"elements/{i}/src_path",
            ))


# --------------------------------------------------------------- HTML 漂移


_DATA_CARD_ID = re.compile(r'data-card-id=(?:"([^"]+)"|\'([^\']+)\')')


def _html_card_ids(html_text: str) -> List[str]:
    return [m.group(1) or m.group(2) for m in _DATA_CARD_ID.finditer(html_text)]


def _check_html_drift(
    spec: Dict[str, Any],
    html_path: Path,
    report: Report,
) -> None:
    try:
        html = html_path.read_text(encoding="utf-8")
    except OSError as err:
        report.add(Issue(
            "error", "HTML_READ_FAIL",
            f"无法读取 HTML：{err}",
        ))
        return

    html_ids = set(_html_card_ids(html))
    spec_ids = {
        e["id"] for e in (spec.get("elements") or [])
        if isinstance(e, dict) and isinstance(e.get("id"), str)
    }

    for cid in sorted(html_ids - spec_ids):
        report.add(Issue(
            "error", "DRIFT_HTML_NOT_IN_SPEC",
            f"HTML 中 data-card-id={cid!r} 在 elements[].id 中找不到对应项",
            path="elements",
        ))

    spec_only = sorted(spec_ids - html_ids)
    for cid in spec_only:
        # 仅当 id 看起来像卡片命名时才发 warning（避免把 'title-rule' 这种
        # 纯装饰 shape 的内部 id 误标）。
        if cid.startswith("card-") or re.search(r"-\d+$", cid):
            report.add(Issue(
                "warning", "DRIFT_SPEC_NOT_IN_HTML",
                f"spec elements[].id={cid!r} 在 HTML 中不存在",
                path="elements",
            ))


# --------------------------------------------------------------- 入口


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _parse_args(argv: List[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="slide_spec_validator",
        description="对单份 slide-N.spec.json 执行 schema + 跨规则校验。",
    )
    p.add_argument("--spec", required=True, type=Path)
    p.add_argument("--schema", required=True, type=Path)
    p.add_argument("--html", type=Path, default=None)
    p.add_argument(
        "--asset-root", dest="asset_root", type=Path, default=None,
    )
    p.add_argument("--report", type=Path, default=None)
    return p.parse_args(argv)


def main() -> None:
    args = _parse_args(sys.argv[1:])

    try:
        spec = _load_json(args.spec)
    except (OSError, json.JSONDecodeError) as err:
        sys.stderr.write(f"[validator] 无法读取 spec：{err}\n")
        sys.exit(2)

    try:
        schema = _load_json(args.schema)
    except (OSError, json.JSONDecodeError) as err:
        sys.stderr.write(f"[validator] 无法读取 schema：{err}\n")
        sys.exit(2)

    report = Report(
        spec_path=str(args.spec),
        schema_path=str(args.schema),
        html_path=str(args.html) if args.html else None,
    )

    _validate_schema(spec, schema, report)
    if isinstance(spec, dict):
        _check_geometry(spec, report)
        _check_chart(spec, report)
        _check_shape(spec, report)
        _check_colors(spec, report)
        _check_assets(spec, args.asset_root, report)
        if args.html and args.html.exists():
            _check_html_drift(spec, args.html, report)

    payload = asdict(report)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    sys.stderr.write(
        f"[validator] {args.spec.name}：errors={len(report.errors)}, "
        f"warnings={len(report.warnings)}\n"
    )
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    sys.exit(0 if report.ok else 1)


if __name__ == "__main__":
    main()
