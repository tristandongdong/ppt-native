#!/usr/bin/env python3
"""pptx_build.py — pptx_build.js 的 Python CLI 包装。

流程：
  1. 在 --slides-dir 下 glob slides/slide-*.spec.json
  2. 对每份 spec 执行 slide_spec_validator.py，任何 error 都终止流程
  3. 把 {specs, output, asset_root} 打包为 job JSON
  4. 通过 stdin 喂给 `node scripts-native/pptx_build.js`
  5. 捕获 stdout/stderr；写出 native-build-report.json

用法：
    python3 pptx_build.py
        --slides-dir       $RUN_DIR/slides
        --decoration-dir   $RUN_DIR/decoration
        --images-dir       $RUN_DIR/images
        --output           $RUN_DIR/presentation-native.pptx
        --schema           $SKILL_DIR/references/slide-spec-schema.json
        --report           $RUN_DIR/native-build-report.json
        [--skip-validation]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional


HERE = Path(__file__).resolve().parent
NODE_BUILD = HERE / "pptx_build.js"
SPEC_VALIDATOR = HERE / "slide_spec_validator.py"
# 内置默认承载模板：存在即默认启用 template 路径（页1封面/页2内容/页3尾页）。
BUNDLED_TEMPLATE = HERE.parent / "assets" / "template.pptx"

sys.path.insert(0, str(HERE))


def _natural_key(p: Path) -> List:
    return [
        int(x) if x.isdigit() else x.lower()
        for x in re.split(r"(\d+)", p.stem)
    ]


def _matching_html(spec_path: Path, slides_dir: Path) -> Optional[Path]:
    """slide-3.spec.json -> slides_dir / slide-3.html（若存在）。"""
    base = spec_path.name
    if base.endswith(".spec.json"):
        candidate = slides_dir / (base[: -len(".spec.json")] + ".html")
        if candidate.exists():
            return candidate
    return None


def _validate_specs(
    spec_paths: List[Path],
    schema: Path,
    asset_root: Path,
    slides_dir: Path,
    report_dir: Path,
) -> List[dict]:
    """对每份 spec 跑 slide_spec_validator；汇总失败项。"""
    failures: List[dict] = []
    report_dir.mkdir(parents=True, exist_ok=True)
    for sp in spec_paths:
        report_path = report_dir / (sp.stem + ".validator.json")
        cmd = [
            sys.executable,
            str(SPEC_VALIDATOR),
            "--spec", str(sp),
            "--schema", str(schema),
            "--asset-root", str(asset_root),
            "--report", str(report_path),
        ]
        html = _matching_html(sp, slides_dir)
        if html is not None:
            cmd.extend(["--html", str(html)])
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            continue
        try:
            payload = json.loads(result.stdout) if result.stdout else {}
        except json.JSONDecodeError:
            payload = {
                "errors": [{"message": result.stderr.strip()
                            or "校验器未返回 JSON"}]
            }
        failures.append({
            "spec": str(sp),
            "validator_report": str(report_path),
            "errors": payload.get("errors", []),
        })
    return failures


def _run_template(
    specs: List[Path], output: Path, asset_root: Path, template: Path
) -> dict:
    """走 template 承载路径（python-pptx）：把可编辑内容灌进 template.pptx。"""
    import template_carrier  # 延迟导入，避免无模板时强依赖 python-pptx

    try:
        report = template_carrier.build_with_template(
            [str(p) for p in specs], str(output), str(template), str(asset_root)
        )
        report["node_exit_code"] = None  # 该路径不经过 node
        return report
    except template_carrier.TemplateError as err:
        return {"status": "error", "message": str(err)}


def _run_node(specs: List[Path], output: Path, asset_root: Path) -> dict:
    job = {
        "specs": [str(p) for p in specs],
        "output": str(output),
        "asset_root": str(asset_root),
    }
    result = subprocess.run(
        ["node", str(NODE_BUILD)],
        input=json.dumps(job),
        capture_output=True,
        text=True,
    )
    payload: dict = {"node_exit_code": result.returncode}
    if result.stdout.strip():
        try:
            payload.update(json.loads(result.stdout))
        except json.JSONDecodeError:
            payload["raw_stdout"] = result.stdout
    if result.returncode != 0 and result.stderr:
        payload.setdefault("stderr", result.stderr)
    return payload


def _parse_args(argv: List[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="pptx_build",
        description=(
            "校验 slide spec 并通过 PptxGenJS 装配可编辑 .pptx。"
        ),
    )
    p.add_argument("--slides-dir", required=True, type=Path)
    p.add_argument("--decoration-dir", type=Path, default=None)
    p.add_argument("--images-dir", type=Path, default=None)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--schema", required=True, type=Path)
    p.add_argument("--report", type=Path, default=None)
    p.add_argument(
        "--asset-root", dest="asset_root", type=Path, default=None,
        help=("解析相对 image_path / src_path 的根目录；"
              "缺省为 slides_dir.parent"),
    )
    p.add_argument(
        "--template", type=Path, default=None,
        help=("用一份现成 .pptx 作为载体（python-pptx 路径）。"
              "约定 页1=封面 / 页2=内容母版(克隆复用) / 页3=尾页。"
              "缺省时若存在内置模板 assets/template.pptx 则自动启用；"
              "提供时忽略 spec 背景与装饰，让模板视觉透出。"),
    )
    p.add_argument(
        "--no-template", action="store_true",
        help="强制走默认 PptxGenJS 从零装配，忽略内置模板。",
    )
    p.add_argument("--skip-validation", action="store_true")
    return p.parse_args(argv)


def _resolve_template(args: argparse.Namespace) -> Optional[Path]:
    """决定最终载体模板：显式 --template > 内置模板（除非 --no-template）> 无。"""
    if args.no_template:
        return None
    if args.template is not None:
        return args.template
    if BUNDLED_TEMPLATE.is_file():
        return BUNDLED_TEMPLATE
    return None


def main() -> None:
    args = _parse_args(sys.argv[1:])

    template = _resolve_template(args)

    if not args.slides_dir.is_dir():
        sys.stderr.write(
            f"[pptx_build] slides-dir 不存在：{args.slides_dir}\n"
        )
        sys.exit(2)
    if template is None and not NODE_BUILD.exists():
        sys.stderr.write(
            f"[pptx_build] 找不到 JS 生成器：{NODE_BUILD}\n"
        )
        sys.exit(2)
    if template is not None and not template.is_file():
        sys.stderr.write(
            f"[pptx_build] 模板文件不存在：{template}\n"
        )
        sys.exit(2)

    asset_root = args.asset_root or args.slides_dir.parent

    spec_paths = sorted(
        args.slides_dir.glob("slide-*.spec.json"),
        key=_natural_key,
    )
    if not spec_paths:
        sys.stderr.write(
            f"[pptx_build] 在 {args.slides_dir} 下未找到 slide-*.spec.json\n"
        )
        sys.exit(2)

    report = {
        "slides_dir": str(args.slides_dir),
        "output": str(args.output),
        "specs_count": len(spec_paths),
        "specs_validated": 0,
        "specs_failed": 0,
        "validation_failures": [],
        "build_status": "skipped",
        "build": {},
    }

    if not args.skip_validation:
        report_dir = (
            args.report.parent / "validators" if args.report
            else args.slides_dir.parent / "validator-reports"
        )
        failures = _validate_specs(
            spec_paths,
            args.schema,
            asset_root,
            args.slides_dir,
            report_dir,
        )
        report["specs_validated"] = len(spec_paths) - len(failures)
        report["specs_failed"] = len(failures)
        report["validation_failures"] = failures
        if failures:
            sys.stderr.write(
                f"[pptx_build] {len(failures)}/{len(spec_paths)} 份 spec "
                f"校验未通过；终止装配\n"
            )
            if args.report:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(json.dumps(report, indent=2))
            sys.exit(1)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if template is not None:
        report["carrier"] = "template"
        report["template"] = str(template)
        report["template_source"] = (
            "explicit" if args.template is not None else "bundled-default"
        )
        build_payload = _run_template(
            spec_paths, args.output, asset_root, template
        )
    else:
        report["carrier"] = "pptxgenjs"
        build_payload = _run_node(spec_paths, args.output, asset_root)
    report["build_status"] = (
        "ok" if build_payload.get("status") == "ok" else "failed"
    )
    report["build"] = build_payload

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2))

    sys.stderr.write(
        f"[pptx_build] {report['build_status'].upper()} —— "
        f"装配 {build_payload.get('slides_built', 0)} 页 -> {args.output}\n"
    )
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    sys.exit(0 if report["build_status"] == "ok" else 1)


if __name__ == "__main__":
    main()
