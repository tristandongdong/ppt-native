#!/usr/bin/env python3
"""render_decoration.py — 将装饰层抽取为透明 PNG。

对单页生成阶段产出的每张 `slide-N.html`，**只渲染**带
`[data-decoration-layer]` 标记的 DOM 节点（背景层 / 浮动层 /
页面 accent 层）为透明 1280×720 PNG。该 PNG 会被
`slide-N.spec.json` 通过 `background.image_path` 引用，从而在
PptxGenJS「不支持 gradient」的硬约束下保留 gradient / conic / glass 等美学。

流程：
    HTML  ─►  Puppeteer（注入 CSS 隐藏所有非装饰节点）
          ─►  page.screenshot({ omitBackground: true })
          ─►  decoration/decoration-N.png

用法：
    python3 render_decoration.py <slides_dir_or_file> [-o decoration_dir]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple


SCREENSHOT_SCRIPT = r"""
const puppeteer = require('puppeteer');
const fs = require('fs');
const path = require('path');

// `visibility: hidden` 保留几何信息但不绘制像素；随后再把每个装饰子树
// 重新设为可见，其它节点都不会被画出。
const ISOLATE_CSS = `
  html, body { background: transparent !important; }
  body, body * { visibility: hidden !important; }
  [data-decoration-layer],
  [data-decoration-layer] * { visibility: visible !important; }
`;

(async () => {
    const config = JSON.parse(process.argv[2]);
    const launchOpts = {
        headless: 'new',
        args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu',
               '--font-render-hinting=none']
    };
    if (process.env.PUPPETEER_EXECUTABLE_PATH) {
        launchOpts.executablePath = process.env.PUPPETEER_EXECUTABLE_PATH;
    }
    const browser = await puppeteer.launch(launchOpts);

    let rendered = 0, skipped = 0;
    for (const item of config.files) {
        const page = await browser.newPage();
        await page.setViewport({
            width: 1280,
            height: 720,
            deviceScaleFactor: 1
        });

        await page.goto('file://' + item.html, {
            waitUntil: 'networkidle0',
            timeout: 30000
        });

        await page.evaluate(async () => {
            await document.fonts.ready;
            const images = Array.from(document.querySelectorAll('img'));
            await Promise.all(images.map(img => {
                if (img.complete) return Promise.resolve();
                return new Promise(r => { img.onload = r; img.onerror = r; });
            }));
        });

        const hasDecoration = await page.evaluate(() =>
            !!document.querySelector('[data-decoration-layer]')
        );

        if (!hasDecoration) {
            // 1×1 透明 PNG 占位 —— 下游代码看到这种 marker 会回退到
            // background.fallback_solid 配置的纯色背景。
            const TRANSPARENT_PX = Buffer.from(
              'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkAAIAAAoAAv/lxKUAAAAASUVORK5CYII=',
              'base64'
            );
            fs.writeFileSync(item.png, TRANSPARENT_PX);
            console.log('decoration: ' + path.basename(item.html) +
                        ' -> (empty marker)');
            skipped++;
        } else {
            await page.addStyleTag({ content: ISOLATE_CSS });
            await page.screenshot({
                path: item.png,
                type: 'png',
                omitBackground: true,
                fullPage: false,
                clip: { x: 0, y: 0, width: 1280, height: 720 }
            });
            console.log('decoration: ' + path.basename(item.html) +
                        ' -> ' + path.basename(item.png));
            rendered++;
        }

        await page.close();
    }

    await browser.close();
    console.log(JSON.stringify({
        status: 'ok',
        rendered: rendered,
        skipped: skipped,
        total: config.files.length
    }));
})();
"""


def _natural_key(p: Path) -> List:
    return [
        int(x) if x.isdigit() else x.lower()
        for x in re.split(r"(\d+)", p.stem)
    ]


def _find_run_dir(slides_dir: Path) -> Path:
    """向上回溯查找 ppt-output run 目录；找不到时回退到 slides 的父目录。"""
    current = slides_dir.resolve()
    for _ in range(5):
        if current.name == "ppt-output":
            return current
        if current.parent == current:
            break
        current = current.parent
    return slides_dir.parent


def _ensure_puppeteer(work_dir: Path) -> bool:
    """探测 puppeteer 是否可用；不可用时尝试在 work_dir 安装。"""
    try:
        result = subprocess.run(
            ["node", "-e", "require('puppeteer')"],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(work_dir),
        )
        if result.returncode == 0:
            return True
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    try:
        result = subprocess.run(
            ["npm", "install", "puppeteer"],
            capture_output=True,
            text=True,
            timeout=180,
            cwd=str(work_dir),
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def _decoration_path(html_file: Path, output_dir: Path) -> Path:
    stem = html_file.stem
    if stem.startswith("slide-"):
        suffix = stem[len("slide-"):]
        return output_dir / f"decoration-{suffix}.png"
    return output_dir / f"{stem}.decoration.png"


def render(
    slides: Iterable[Path],
    output_dir: Path,
    work_dir: Path,
) -> bool:
    """把每张 HTML 的装饰层渲染为透明 PNG。"""
    files = sorted(slides, key=_natural_key)
    if not files:
        sys.stderr.write("[render_decoration] 未提供任何 HTML 文件。\n")
        return False

    output_dir.mkdir(parents=True, exist_ok=True)

    if not _ensure_puppeteer(work_dir):
        sys.stderr.write(
            "[render_decoration] Puppeteer 不可用。"
            "请安装 Node 并运行 `npm install puppeteer` 后重试。\n"
        )
        return False

    config = {
        "files": [
            {"html": str(f), "png": str(_decoration_path(f, output_dir))}
            for f in files
        ]
    }

    script_path = work_dir / ".render_decoration_tmp.js"
    script_path.write_text(SCREENSHOT_SCRIPT)
    try:
        result = subprocess.run(
            ["node", str(script_path), json.dumps(config)],
            cwd=str(work_dir),
            timeout=300,
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        sys.stderr.write(
            "[render_decoration] 渲染超时。\n"
        )
        return False
    finally:
        if script_path.exists():
            script_path.unlink()


def _parse_args(argv: List[str]) -> Tuple[Path, Optional[Path]]:
    if len(argv) < 2 or argv[1] in {"-h", "--help"}:
        print(
            "用法：python3 render_decoration.py <slides_dir_or_file> "
            "[-o decoration_dir]"
        )
        sys.exit(0 if len(argv) >= 2 else 1)

    target = Path(argv[1]).resolve()
    output: Optional[Path] = None
    i = 2
    while i < len(argv):
        if argv[i] == "-o" and i + 1 < len(argv):
            output = Path(argv[i + 1]).resolve()
            i += 2
        else:
            i += 1
    return target, output


def main() -> None:
    target, output = _parse_args(sys.argv)

    if target.is_file():
        slides: List[Path] = [target]
        slides_dir = target.parent
    else:
        slides = list(target.glob("slide-*.html"))
        if not slides:
            slides = list(target.glob("*.html"))
        slides_dir = target

    if output is None:
        output = slides_dir.parent / "decoration"

    work_dir = _find_run_dir(slides_dir)
    success = render(slides, output, work_dir)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
