# -*- coding: utf-8 -*-
"""测试夹具：把包级引擎目录挂进 `sys.path`，并提供无pytest 时的最小 runner。

**为什么不用 pytest 的 fixture**
本包零第三方 Python 依赖是既定约束（见 `manifest.json` 与
`tools/pack.py` 的说明），所以测试代码**不能**依赖 pytest 才能运行。
折中做法是：测试函数写成普通的 `def test_xxx()`，有 pytest 时被收集，
没有 pytest 时由各文件末尾的 `__main__` 分支调用 `run_module_tests()`
逐个执行。这样同一份断言代码两条路都能跑，不会出现「门禁过了但测试
其实没跑」的情况。

**与 `tools/selftest.py` 的分工**
`selftest.py` 吃**引擎产物**（730 天 × 12 星座的运势卡），验的是文案
质量与文档结构；本目录吃**数据与算法契约**（矩阵完整性、农历边界、
合规词表结构），验的是数值与不变量。两者数据源相同、判据不重叠，
所以不重复造：需要「变异必须让门禁变红」这类有效性自证，走
`selftest.py --self-verify`；需要「某条不变量当前成立」这类断言，
走本目录。
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path
from typing import Callable, Dict, List, Tuple

#: 包根目录（本文件位于 `<包根>/tests/conftest.py`）。
ROOT: Path = Path(__file__).resolve().parent.parent

#: 包级引擎脚本目录。`lunar` / `fortune_engine` / `mansion_compat` 均在此。
ENGINE_SCRIPTS: Path = ROOT / "engine" / "scripts"

#: 包级数据目录。
DATA_DIR: Path = ROOT / "engine" / "data"

#: 知识资产目录。
KNOWLEDGE_DIR: Path = ROOT / "knowledge"

# 幂等挂载：重复 import 本文件不会重复插路径。
for _p in (str(ENGINE_SCRIPTS), str(ROOT / "render" / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def load_module(name: str) -> object:
    """按模块名导入包级引擎模块。

    延迟到调用时才import，这样本文件被 pytest 收集阶段执行时不必把
    整条 import 链拉起来，减少收集期的副作用。

    Args:
        name: 模块名，如 `"lunar"`、`"fortune_engine"`、`"mansion_compat"`。

    Returns:
        已导入的模块对象。

    Raises:
        ImportError: 模块不可导入时由 `importlib` 原样抛出。
    """
    import importlib

    return importlib.import_module(name)


def run_module_tests(namespace: Dict[str, object],
                     verbose: bool = True) -> Tuple[int, int, int]:
    """执行 `namespace` 里所有 `test_*` 函数，返回 `(通过, 失败, 总数)`。

    这是无 pytest 时的执行路径。每个测试函数独立捕获异常，这样第一个
    失败不会打断后面的 —— 报告里能看到全部失败项，而不是只看到第一个。

    Args:
        namespace: 通常传 `globals()`，即调用方模块的命名空间。
        verbose: 是否逐个打印 `PASS` / `FAIL`。

    Returns:
        `(passed, failed, total)` 三元组。
    """
    tests: List[Tuple[str, Callable[[], None]]] = sorted(
        (name, fn) for name, fn in namespace.items()
        if name.startswith("test_") and callable(fn))
    if not tests:
        print("  (未发现 test_* 函数)")
        return 0, 0, 0

    passed = 0
    failures: List[Tuple[str, str]] = []
    for name, fn in tests:
        try:
            fn()
        except Exception:                    # noqa: BLE001 - 测试需捕获全部异常类型
            failures.append((name, traceback.format_exc()))
            if verbose:
                print(f"  FAIL  {name}")
        else:
            passed += 1
            if verbose:
                print(f"  PASS  {name}")

    total = len(tests)
    print(f"  ---- {passed}/{total} 通过"
          + (f"，{total - passed} 失败" if failures else "，0 失败"))
    for name, tb in failures:
        print(f"\n==== {name} 失败详情 ====")
        print(tb)
    return passed, len(failures), total