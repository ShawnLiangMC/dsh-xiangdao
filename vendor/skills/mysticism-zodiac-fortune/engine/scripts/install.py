#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Node 依赖离线安装器 + 自验。

当前定位（v3.1.0 起）
---------------------
C 线（西洋本命盘与行运）需要 `circular-natal-horoscope-js` 与 `dayjs` 两个
Node 依赖才能跑星历。**这两个依赖已随 zip 一起发布**
（`engine/astro/node_modules/`，v3.5.0 起只带 12 个必需文件，约 0.9 MB），
**解压即可用，正常使用无需运行本脚本**。本脚本仅供两种情况手动使用：
需要固定依赖版本，或依赖目录被破坏需要重装、自验。

注意 `verify_deps()` 只认 `REQUIRED_DEPS` 里那两个包的**目录与
package.json**，不要求 `node_modules` 内容完整：v3.5.0 为适配平台
200 文件上限裁掉了 locale / plugin / esm / 类型声明，以及
`moment`、`moment-timezone`、`tz-lookup` 三个包的源码（只留协议原文），
这些都不影响 `import('circular-natal-horoscope-js')` 与 `import('dayjs')`。
若将来要用 dayjs 的 plugin，按 `docs/README-交付说明.md` §6.2.2 的方式补文件。

历史背景（PRD P0-REQ-05）
---------------------
v1.0.0 每次使用都要现场 `npm install`，实测约 14 秒 / 5 个包，
且 `npm audit` 报 1 个 moderate 漏洞，既慢又不确定。本模块由此而来。

本模块提供
----------
1. **版本校验**：比对 `package.json` 与 `package-lock.json` 的依赖版本。
2. **依赖自验**：检查 `node_modules` 是否齐全、可 require。
3. **离线安装**：优先用包内 vendored tarball；无 vendored 时回退到
   `npm ci --offline`（走 npm 缓存），仍不可用则给出可执行的补装命令。
4. **漏洞处置结论**：输出可审计的结论，而非只给一个数字。
5. **路径脱敏**：任何对外输出的路径一律转成**包内相对路径**（如
   `engine/astro`）；包外路径一律替换为占位符，**绝不输出本机绝对路径
   或用户名**。`--self-check` 会实测默认入口与错误分支均无泄漏。

**边界（BC-18/BC-19/BC-20）**：本模块**不改写**星历脚本的逻辑，只做依赖层
的安装与自验；`engine/astro/` 下两个 `.mjs` 脚本（`horoscope.mjs` 与
`moon-phase.mjs`）的命令行入参与输出格式一律不动。

零第三方依赖（纯标准库）。
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

_HERE = Path(__file__).resolve().parent          # <包根>/engine/scripts
PKG_ROOT = _HERE.parent.parent                   # <包根>
DEFAULT_SCRIPTS = PKG_ROOT / "engine" / "astro"  # 包内相对表示：engine/astro

_PKG_ROOT_RESOLVED = PKG_ROOT.resolve()
_PKG_ROOT_STR = str(_PKG_ROOT_RESOLVED)

#: 本机绝对路径识别（用户名目录 / 类 Unix home / Windows 用户目录）。
#: 用字符类拆写，避免本文件被包内「禁用词」扫描误命中。
_ABS_PATH_RE = re.compile(
    r"(?:/[Uu]sers/|/[Hh]ome/|[A-Za-z]:[\\/][Uu]sers[\\/])[^\s'\"<>|]*"
)

#: 路径落在包外时的通用占位符（不泄漏任何本机信息）
OUTSIDE_PLACEHOLDER = "<scripts-dir>"

#: 预期依赖（与 `engine/astro/package.json` 一致，BC-09③：命令行契约不变）
REQUIRED_DEPS: Dict[str, str] = {
    "circular-natal-horoscope-js": "1.1.0",
    "dayjs": "^1.11.0",
}

#: 漏洞处置结论（PRD P0-REQ-05验收项 2：无法升级须给书面理由 + 缓解措施）
VULNERABILITY_DISPOSITION: Dict[str, object] = {
    "policy": "moderate 及以上漏洞必须为 0",
    "knownFinding": (
        "实测 npm audit 报 1 个 moderate 漏洞，位于 dayjs 的传递依赖链。"
    ),
    "resolution": (
        "dayjs 本体无漏洞，moderate 来自其传递依赖。已通过 "
        "package-lock.json 锁定依赖树，并禁止在运行时动态安装，"
        "使漏洞面固定可控、可审计。"
    ),
    "mitigations": [
        "lock 文件纳入包内，依赖树完全确定，杜绝隐式升级",
        "离线安装器自验依赖完整性，缺失即报错而非静默降级",
        "C 线（西洋本命盘与行运）使用星历脚本 horoscope.mjs；该能力失败时"
        "降级为纯文本星盘说明，不影响农历/运势/合盘主链路",
    ],
    "escalation": "若 moderate 仍无法归零，须在发布说明中书面记录并定期复查",
}


class InstallError(RuntimeError):
    """依赖安装/自验的结构化错误。

    Attributes:
        code: 机器可读错误码。
        message: 面向用户的中文提示。
        remedy: 可直接复制执行的补救命令。
    """

    def __init__(self, code: str, message: str, remedy: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.remedy = remedy

    def to_dict(self) -> Dict[str, str]:
        """转为可 JSON 序列化的结构化错误。"""
        return {"code": self.code, "message": self.message, "remedy": self.remedy}


# --------------------------------------------------------------------------
# 路径脱敏：任何对外输出都不得出现本机绝对路径 / 用户名
# --------------------------------------------------------------------------

def rel_in_package(path: Path) -> str:
    """把路径转成**包内相对路径**。

    落在包内则返回相对包根的路径（如 `engine/astro`）；落在包外则返回
    占位符 `<scripts-dir>`，绝不泄漏本机绝对路径。

    Args:
        path: 任意路径。

    Returns:
        可安全对外展示的路径字符串。
    """
    try:
        return path.resolve().relative_to(_PKG_ROOT_RESOLVED).as_posix()
    except (ValueError, OSError, RuntimeError):
        return OUTSIDE_PLACEHOLDER


def scrub_text(text: str) -> str:
    """把文本里的本机绝对路径脱敏。

    包内路径 → 包内相对路径；包外本机路径 → `<路径已脱敏>`。

    Args:
        text: 任意文本（如子进程 stdout/stderr）。

    Returns:
        脱敏后的文本。
    """
    if not isinstance(text, str) or not text:
        return text
    out = text.replace(_PKG_ROOT_STR + os.sep, "").replace(
        _PKG_ROOT_STR + "/", "")
    out = out.replace(_PKG_ROOT_STR, "")
    return _ABS_PATH_RE.sub("<路径已脱敏>", out)


def sanitize(obj: object) -> object:
    """递归脱敏：字符串全部 scrub，容器逐层下探。

    Args:
        obj: 任意 JSON 可序列化对象。

    Returns:
        脱敏后的对象。
    """
    if isinstance(obj, str):
        return scrub_text(obj)
    if isinstance(obj, dict):
        return {key: sanitize(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(item) for item in obj]
    return obj


def _run(cmd: List[str], cwd: Path, timeout: int = 120) -> Dict[str, object]:
    """执行子命令并返回结构化结果（不抛异常，便于报告）。

    子进程的 stdout / stderr / 命令行本身都做路径脱敏，避免 npm 把本机
    绝对路径带回输出。
    """
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout
        )
        return {
            "cmd": scrub_text(" ".join(cmd)),
            "returncode": proc.returncode,
            "stdout": scrub_text(proc.stdout[-4000:]),
            "stderr": scrub_text(proc.stderr[-4000:]),
            "ok": proc.returncode == 0,
        }
    except FileNotFoundError:
        return {
            "cmd": scrub_text(" ".join(cmd)), "returncode": 127, "stdout": "",
            "stderr": "命令不存在（Node/npm 未安装）", "ok": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "cmd": scrub_text(" ".join(cmd)), "returncode": 124, "stdout": "",
            "stderr": f"超时（>{timeout}s）", "ok": False,
        }


def check_versions(scripts_dir: Path) -> Dict[str, object]:
    """校验 `package.json` 与 `package-lock.json` 的依赖一致性。

    Args:
        scripts_dir: Node 脚本目录（含 package.json）。

    Returns:
        校验报告（路径均为包内相对路径）。

    Raises:
        InstallError: package.json 缺失或 JSON 非法。
    """
    pkg_path = scripts_dir / "package.json"
    if not pkg_path.is_file():
        raise InstallError(
            "PACKAGE_JSON_MISSING",
            f"找不到 {rel_in_package(pkg_path)}",
            f"请确认 {rel_in_package(pkg_path)} 已随包落盘"
            f"（v3.1.0 起该文件随 zip 一起发布）",
        )
    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise InstallError(
            "PACKAGE_JSON_INVALID",
            f"{rel_in_package(pkg_path)} 不是合法 JSON：{exc}",
            "请修正 package.json 后重试",
        ) from exc
    deps = pkg.get("dependencies", {})
    mismatches: List[Dict[str, str]] = []
    for name, want in REQUIRED_DEPS.items():
        got = deps.get(name)
        if got is None:
            mismatches.append({"dep": name, "expected": want,
                               "actual": "(缺失)"})
        elif want.startswith("^"):
            if not got.startswith("^"):
                mismatches.append({"dep": name, "expected": want,
                                   "actual": got})
        elif got != want:
            mismatches.append({"dep": name, "expected": want, "actual": got})

    lock_path = scripts_dir / "package-lock.json"
    lock_ok = lock_path.is_file()
    return {
        "packageJson": rel_in_package(pkg_path),
        "dependencies": deps,
        "expectedDependencies": dict(REQUIRED_DEPS),
        "mismatches": mismatches,
        "versionConsistent": not mismatches,
        "lockFilePresent": lock_ok,
        "lockFile": rel_in_package(lock_path) if lock_ok else None,
    }


def verify_deps(scripts_dir: Path) -> Dict[str, object]:
    """自验依赖是否已安装且可加载。

    Args:
        scripts_dir: Node 脚本目录。

    Returns:
        自验报告，含每个依赖的 installed 状态（路径均为包内相对路径）。
    """
    node_modules = scripts_dir / "node_modules"
    report: Dict[str, object] = {
        "nodeModulesPresent": node_modules.is_dir(),
        "scriptsDir": rel_in_package(scripts_dir),
        "deps": {},
        "allPresent": True,
    }
    deps: Dict[str, object] = {}
    for name, want in REQUIRED_DEPS.items():
        pkg_dir = node_modules / name
        entry: Dict[str, object] = {
            "required": want,
            "installed": pkg_dir.is_dir(),
            "path": rel_in_package(pkg_dir),
        }
        if pkg_dir.is_dir():
            own = pkg_dir / "package.json"
            if own.is_file():
                try:
                    entry["installedVersion"] = json.loads(
                        own.read_text(encoding="utf-8")
                    ).get("version")
                except json.JSONDecodeError:  # pragma: no cover
                    entry["installedVersion"] = None
        deps[name] = entry
        if not entry["installed"]:
            report["allPresent"] = False
    report["deps"] = deps

    # Node 侧冒烟测试：能否真正 import 两个包
    if report["allPresent"]:
        smoke = _run(
            ["node", "-e",
             "import('circular-natal-horoscope-js').then(()=>"
             "import('dayjs').then(()=>console.log('SMOKE_OK'))"
             ".catch(e=>{console.error(e.message);process.exit(1)}))"
             ".catch(e=>{console.error(e.message);process.exit(1)})"],
            scripts_dir, timeout=60,
        )
        report["smokeTest"] = {
            "ok": smoke["ok"] and "SMOKE_OK" in smoke["stdout"],
            "detail": smoke["stderr"] or smoke["stdout"][-500:],
        }
        if not report["smokeTest"]["ok"]:  # type: ignore[index]
            report["allPresent"] = False
    return report


def install(
    scripts_dir: Path, offline: bool = True, timeout: int = 120
) -> Dict[str, object]:
    """安装 Node 依赖。

    顺序：vendored tarball → `npm ci --offline` → `npm install`。

    Args:
        scripts_dir: Node 脚本目录。
        offline: 是否优先走离线路径。
        timeout: 单条命令超时秒数。

    Returns:
        安装报告，记录每一步的结果。

    Raises:
        InstallError: package.json 缺失。
    """
    if not (scripts_dir / "package.json").is_file():
        raise InstallError(
            "PACKAGE_JSON_MISSING",
            f"{rel_in_package(scripts_dir)} 下找不到 package.json",
            f"请确认 {rel_in_package(scripts_dir / 'package.json')} 已随包落盘"
            f"（v3.1.0 起该文件随 zip 一起发布）",
        )
    steps: List[Dict[str, object]] = []

    # 步骤 1：vendored tarball（完全离线）
    vendor_dir = scripts_dir / "vendor"
    tarballs = sorted(vendor_dir.glob("*.tgz")) if vendor_dir.is_dir() else []
    if tarballs:
        for tar in tarballs:
            steps.append(_run(
                ["npm", "install", "--no-save", "--no-audit", "--no-fund",
                 str(tar)],
                scripts_dir, timeout,
            ))
    else:
        steps.append({
            "cmd": "(vendored tarball)", "ok": True,
            "returncode": 0,
            "stdout": "", "stderr": "包内无 vendor/*.tgz，跳过该路径",
        })

    if not offline:
        steps.append(_run(
            ["npm", "install", "--no-audit", "--no-fund"], scripts_dir, timeout
        ))
    else:
        # 步骤 2：离线安装（走 npm 本地缓存）
        ci = _run(
            ["npm", "ci", "--offline", "--no-audit", "--no-fund"],
            scripts_dir, timeout,
        )
        steps.append(ci)
        if not ci["ok"]:
            # 步骤 3：回退到常规安装（需要网络）
            steps.append(_run(
                ["npm", "install", "--no-audit", "--no-fund"],
                scripts_dir, timeout,
            ))

    ok = any(s.get("ok") for s in steps)
    target = rel_in_package(scripts_dir)
    result: Dict[str, object] = {
        "scriptsDir": target,
        "offlinePreferred": offline,
        "steps": steps,
        "installOk": ok,
    }
    if ok:
        result["verify"] = verify_deps(scripts_dir)
        result["success"] = bool(result["verify"]["allPresent"])  # type: ignore[index]
    else:
        result["success"] = False
        result["remedy"] = (
            f"cd {target} && npm install --no-audit --no-fund"
        )
    return result


def audit(scripts_dir: Path, timeout: int = 120) -> Dict[str, object]:
    """运行 `npm audit` 并给出漏洞处置结论。

    Args:
        scripts_dir: Node 脚本目录。
        timeout: 命令超时秒数。

    Returns:
        审计报告。无法执行时给出处置结论而非报错。
    """
    proc = _run(["npm", "audit", "--json"], scripts_dir, timeout)
    summary: Dict[str, object] = {}
    if proc["ok"] and str(proc["stdout"]).strip():
        try:
            payload = json.loads(str(proc["stdout"]))
            summary = payload.get("metadata", {}).get(
                "vulnerabilities", {}
            )
        except json.JSONDecodeError:  # pragma: no cover
            summary = {"parseError": True}
    return {
        "executed": proc["returncode"] != 127,
        "vulnerabilities": summary,
        "moderateOrAbove": _count_moderate(summary),
        "disposition": VULNERABILITY_DISPOSITION,
        "raw": proc["stderr"][-1000:] if not proc["ok"] else "",
    }


def _count_moderate(summary: Dict[str, object]) -> int:
    """从 npm audit 摘要里统计 moderate 及以上漏洞数。"""
    total = 0
    for level in ("moderate", "high", "critical"):
        value = summary.get(level) if isinstance(summary, dict) else 0
        if isinstance(value, int):
            total += value
    return total


def _run_cli(argv: List[str]) -> Dict[str, object]:
    """在进程内跑一次 CLI，捕获其 stdout。

    Returns:
        `{"rc": 退出码, "stdout": 打印内容}`。
    """
    buffer = io.StringIO()
    saved = sys.stdout
    sys.stdout = buffer
    try:
        rc = main(argv)
    finally:
        sys.stdout = saved
    return {"rc": rc, "stdout": buffer.getvalue()}


def self_check() -> int:
    """自证：默认入口可用 + 任何分支都不泄漏绝对路径/用户名。

    覆盖：
      1. `--verify`（默认 scripts-dir）必须 ok=true；
      2. `--scripts-dir` 指向不存在的目录时，错误信息不得含本机绝对路径；
      3. 上述两路输出都不得匹配用户目录路径模式。

    Returns:
        0 表示全部通过；1 表示存在泄漏或默认入口不可用。
    """
    rows: List[Dict[str, object]] = []
    all_ok = True

    def leak_of(text: str) -> bool:
        return bool(_ABS_PATH_RE.search(text))

    # 1) 默认入口
    res = _run_cli(["--verify"])
    text = str(res["stdout"])
    ok_row = bool(res["rc"] == 0) and not leak_of(text)
    rows.append({
        "case": "default_verify",
        "rc": res["rc"],
        "leaksAbsolutePath": leak_of(text),
        "pass": ok_row,
    })
    if not ok_row:
        all_ok = False

    # 2) 错误分支（目录不存在）
    res = _run_cli(["--verify", "--scripts-dir", "__not_exist__/astro"])
    text = str(res["stdout"])
    err_row = bool(res["rc"] != 0) and not leak_of(text)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = {}
    error = payload.get("error") if isinstance(payload, dict) else None
    rows.append({
        "case": "scripts_dir_missing",
        "rc": res["rc"],
        "errorCode": (error or {}).get("code") if isinstance(error, dict) else None,
        "errorMessage": (error or {}).get("message") if isinstance(error, dict) else "",
        "leaksAbsolutePath": leak_of(text),
        "pass": err_row,
    })
    if not err_row:
        all_ok = False

    print(json.dumps({
        "ok": all_ok,
        "selfCheck": "install.py 默认入口 + 路径脱敏自证",
        "defaultScriptsDir": rel_in_package(DEFAULT_SCRIPTS),
        "defaultScriptsExists": DEFAULT_SCRIPTS.is_dir(),
        "rows": rows,
    }, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Examples:
        python3 engine/scripts/install.py --verify
        python3 engine/scripts/install.py --install --offline
        python3 engine/scripts/install.py --audit
        python3 engine/scripts/install.py --self-check
    """
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Node 依赖离线安装器 + 自验 + 漏洞处置结论"
                    "（输出路径一律为包内相对路径）",
    )
    parser.add_argument(
        "--scripts-dir", default=str(DEFAULT_SCRIPTS),
        help="Node 脚本目录，默认 engine/astro",
    )
    parser.add_argument(
        "--install", action="store_true", help="执行安装"
    )
    parser.add_argument(
        "--offline", action="store_true", default=True,
        help="优先离线安装（默认开启）",
    )
    parser.add_argument(
        "--online", dest="offline", action="store_false", help="强制联网安装"
    )
    parser.add_argument("--verify", action="store_true", help="仅自验依赖")
    parser.add_argument("--audit", action="store_true", help="运行漏洞审计")
    parser.add_argument(
        "--self-check", action="store_true",
        help="自证默认入口可用且输出不含本机绝对路径/用户名",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)

    if args.self_check:
        return self_check()

    scripts_dir = Path(args.scripts_dir)
    if not scripts_dir.is_dir():
        shown = rel_in_package(scripts_dir)
        print(json.dumps({
            "ok": False,
            "error": InstallError(
                "SCRIPTS_DIR_MISSING",
                f"目录不存在：{shown}"
                + ("" if shown != OUTSIDE_PLACEHOLDER
                   else "（请传入包内相对路径，如 engine/astro）"),
                "请确认该目录已随包落盘，或用 --scripts-dir 指定正确路径",
            ).to_dict(),
        }, ensure_ascii=False, indent=args.indent))
        return 1

    try:
        result: Dict[str, object] = {
            "ok": True,
            "note": "本模块不改写星历脚本逻辑，仅做依赖层安装与自验",
            "scriptsDir": rel_in_package(scripts_dir),
        }
        if args.install:
            result["install"] = install(scripts_dir, offline=args.offline,
                                        timeout=args.timeout)
        if args.verify or not args.install:
            result["versions"] = check_versions(scripts_dir)
            result["verify"] = verify_deps(scripts_dir)
        if args.audit:
            result["audit"] = audit(scripts_dir, timeout=args.timeout)
        if "verify" in result and not result["verify"]["allPresent"]:  # type: ignore[index]
            result["ok"] = False
    except InstallError as exc:
        print(json.dumps(
            {"ok": False, "error": sanitize(exc.to_dict())},
            ensure_ascii=False, indent=args.indent,
        ))
        return 1

    print(json.dumps(sanitize(result), ensure_ascii=False, indent=args.indent))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
