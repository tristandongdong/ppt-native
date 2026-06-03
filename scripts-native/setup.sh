#!/usr/bin/env bash
# setup.sh —— 安装 ppt-native 依赖并跑一次冒烟测试。
#
# 幂等：可以反复执行；已经装好的依赖不会被重装。
#
# 用法：
#   bash ~/.claude/skills/ppt-native/scripts-native/setup.sh           # 安装 + 冒烟
#   bash ~/.claude/skills/ppt-native/scripts-native/setup.sh --no-test # 跳过冒烟
#   bash ~/.claude/skills/ppt-native/scripts-native/setup.sh --check   # 仅探测、不安装

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$HERE/.." && pwd)"

PPTXGENJS_VERSION="${PPTXGENJS_VERSION:-3.12.0}"

run_test=true
check_only=false
for arg in "$@"; do
    case "$arg" in
        --no-test) run_test=false ;;
        --check)   check_only=true; run_test=false ;;
        -h|--help)
            sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *)
            echo "[setup] 未识别的参数：$arg" >&2; exit 1 ;;
    esac
done

ok()   { printf "  \033[32m+\033[0m %s\n" "$*"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$*"; }
fail() { printf "  \033[31m-\033[0m %s\n" "$*"; }
say()  { printf "\n\033[1m== %s ==\033[0m\n" "$*"; }

# ----------------------------------------------------------- 依赖探测

say "环境检查"

if command -v node >/dev/null 2>&1; then
    ok "node $(node --version)"
else
    fail "未找到 node。请先安装 Node 18 / 20 / 22。"; exit 1
fi

if command -v npm >/dev/null 2>&1; then
    ok "npm $(npm --version)"
else
    fail "未找到 npm。"; exit 1
fi

if command -v python3 >/dev/null 2>&1; then
    ok "python3 $(python3 --version 2>&1 | awk '{print $2}')"
else
    fail "未找到 python3。"; exit 1
fi

if command -v pip3 >/dev/null 2>&1; then
    ok "pip3 $(pip3 --version | awk '{print $2}')"
else
    warn "未找到 pip3 —— jsonschema 安装步骤将跳过。"
fi

# ----------------------------------------------------------- pptxgenjs

say "检查 PptxGenJS（目标版本 ${PPTXGENJS_VERSION}）"
if node -e "require('pptxgenjs')" >/dev/null 2>&1; then
    have_ver="$(node -e "console.log(require('pptxgenjs').VERSION || 'unknown')" 2>/dev/null || echo unknown)"
    ok "pptxgenjs 已安装（版本：${have_ver}）"
else
    if $check_only; then
        warn "pptxgenjs 未安装（去掉 --check 即可自动安装）"
    else
        say "安装 pptxgenjs@${PPTXGENJS_VERSION}（全局）"
        npm install -g "pptxgenjs@${PPTXGENJS_VERSION}"
        ok "pptxgenjs 安装完成"
    fi
fi

# ----------------------------------------------------------- puppeteer

say "检查 Puppeteer"
if node -e "require('puppeteer')" >/dev/null 2>&1; then
    ok "puppeteer 已可用"
else
    if $check_only; then
        warn "puppeteer 未安装（去掉 --check 即可自动安装）"
    else
        say "安装 puppeteer（全局）"
        npm install -g puppeteer
        ok "puppeteer 安装完成"
    fi
fi

# ----------------------------------------------------------- jsonschema

say "检查 Python jsonschema"
if python3 -c "import jsonschema" >/dev/null 2>&1; then
    ok "jsonschema 已可用"
else
    if $check_only; then
        warn "jsonschema 未安装（去掉 --check 即可自动安装）"
    elif command -v pip3 >/dev/null 2>&1; then
        say "通过 pip3 安装 jsonschema"
        pip3 install jsonschema
        ok "jsonschema 安装完成"
    else
        warn "缺少 pip3，请手动安装 jsonschema"
    fi
fi

# ----------------------------------------------------------- python-pptx

# template 承载路径（pptx_build.py --template）依赖 python-pptx 来加载/克隆现成模板。
say "检查 Python python-pptx（template 承载路径所需）"
if python3 -c "import pptx" >/dev/null 2>&1; then
    ok "python-pptx 已可用"
else
    if $check_only; then
        warn "python-pptx 未安装（去掉 --check 即可自动安装）"
    elif command -v pip3 >/dev/null 2>&1; then
        say "通过 pip3 安装 python-pptx"
        pip3 install python-pptx
        ok "python-pptx 安装完成"
    else
        warn "缺少 pip3，请手动安装 python-pptx"
    fi
fi

# ----------------------------------------------------------- 自检

if $run_test; then
    say "运行冒烟测试"
    if node "$HERE/pptx_smoke.js"; then
        ok "冒烟测试通过"
    else
        fail "冒烟测试失败 —— 详见上方输出"
        exit 1
    fi
fi

say "完成"
echo "skill 根目录：$SKILL_ROOT"
echo "可继续尝试：node $HERE/pptx_smoke.js --keep"
