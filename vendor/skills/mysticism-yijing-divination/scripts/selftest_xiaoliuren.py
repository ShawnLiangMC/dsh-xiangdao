#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xiaoliuren 子技能自检（P0 发布门禁）。

检查项：
  X1  三宫算法：v1 七组验证用例逐组核对（数字起卦 4 组 + 活六神 2 组 + 时间起卦 1 组）
  X2  六宫属性核心校正：留连属土、小吉属水
  X3  六亲推导（以人宫五行为我）
  X4  活六神映射公式与时辰起宫
  X5  时辰五行表与体用关系五格
  X6  CLI 冒烟（num/time/gong + --json + --live-hour 覆盖）

用法：python3 selftest.py   全部通过退出码 0
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import xiaoliuren_xiaoliuren as xl  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    status = "通过" if ok else "失败"
    print(f"  [{status}] {name}" + (f"：{detail}" if detail and not ok else ""))


def main():
    print("=" * 62)
    print("xiaoliuren 子技能自检")
    print("=" * 62)

    # X1 v1 验证用例
    c1 = xl.cast_by_numbers(3, 5, 7)
    check("X1.1 数字起卦 (3,5,7)", (c1["tiangong"], c1["digong"], c1["rengong"]) == ("速喜", "大安", "大安"),
          f"{c1['tiangong']}/{c1['digong']}/{c1['rengong']}")
    c2 = xl.cast_by_numbers(0, 0, 0)
    check("X1.2 数字起卦 (0,0,0) 且 0 视为 10",
          (c2["tiangong"], c2["digong"], c2["rengong"]) == ("赤口", "大安", "赤口") and c2["inputs"] == [10, 10, 10],
          f"{c2['tiangong']}/{c2['digong']}/{c2['rengong']} inputs={c2['inputs']}")
    c3 = xl.cast_by_numbers(1, 1, 1)
    check("X1.3 数字起卦 (1,1,1)",
          (c3["tiangong"], c3["digong"], c3["rengong"]) == ("大安", "大安", "大安"),
          f"{c3['tiangong']}/{c3['digong']}/{c3['rengong']}")
    c4 = xl.cast_by_numbers(6, 6, 6)
    # 6%6=0 → 空亡；(0+6-1)%6=5 → 小吉；(5+6-1)%6=4 → 赤口
    check("X1.4 数字起卦 (6,6,6)",
          (c4["tiangong"], c4["digong"], c4["rengong"]) == ("空亡", "小吉", "赤口"),
          f"{c4['tiangong']}/{c4['digong']}/{c4['rengong']}")

    lg_noon = xl.live_gods("午")
    check("X1.5 午时活六神起大安",
          lg_noon == {"大安": "青龙", "留连": "朱雀", "速喜": "勾陈", "赤口": "白虎", "小吉": "玄武", "空亡": "腾蛇"},
          str(lg_noon))
    lg_mao = xl.live_gods("卯")
    check("X1.6 卯时活六神起赤口",
          lg_mao == {"大安": "白虎", "留连": "玄武", "速喜": "腾蛇", "赤口": "青龙", "小吉": "朱雀", "空亡": "勾陈"},
          str(lg_mao))

    c7 = xl.cast_by_time(1, 5, "卯")
    check("X1.7 时间起卦（农历正月初五卯时）",
          (c7["tiangong"], c7["digong"], c7["rengong"]) == ("大安", "小吉", "留连"),
          f"{c7['tiangong']}/{c7['digong']}/{c7['rengong']}")

    # X2 核心校正
    check("X2.1 留连属土", xl.GONG_WUXING["留连"] == "土")
    check("X2.2 小吉属水", xl.GONG_WUXING["小吉"] == "水")

    # X3 六亲（以人宫为「我」）
    check("X3.1 木为我：火为子孙（木生火）", xl.liuqin("木", "火") == "子孙")
    check("X3.2 木为我：水为父母（水生木）", xl.liuqin("木", "水") == "父母")
    check("X3.3 木为我：土为妻财（木克土）", xl.liuqin("木", "土") == "妻财")
    check("X3.4 木为我：金为官鬼（金克木）", xl.liuqin("木", "金") == "官鬼")
    check("X3.5 木为我：木为兄弟", xl.liuqin("木", "木") == "兄弟")
    check("X3.6 土为我：木为官鬼（与 v1 示例7 一致）", xl.liuqin("土", "木") == "官鬼")
    check("X3.7 土为我：水为妻财（与 v1 示例7 一致）", xl.liuqin("土", "水") == "妻财")

    # X4 活六神
    check("X4.1 活六神起宫覆盖十二时辰", set(xl.LIVE_GOD_START) == set(xl.ZHI_ORDER))
    check("X4.2 活六神顺序为青龙朱雀勾陈白虎玄武腾蛇",
          xl.LIVE_GOD_ORDER == ["青龙", "朱雀", "勾陈", "白虎", "玄武", "腾蛇"])
    for zhi in xl.ZHI_ORDER:
        gods = xl.live_gods(zhi)
        if sorted(gods.values()) != sorted(xl.LIVE_GOD_ORDER):
            check(f"X4.3 {zhi}时活六神为全排列", False, str(gods))
            break
    else:
        check("X4.3 十二时辰活六神均为全排列", True)

    # X5 时辰五行与体用
    check("X5.1 子水午火", xl.ZHI_WUXING["子"] == "水" and xl.ZHI_WUXING["午"] == "火")
    check("X5.2 卯木辰土", xl.ZHI_WUXING["卯"] == "木" and xl.ZHI_WUXING["辰"] == "土")
    r = xl.paipan(c7, hour_zhi="卯")
    check("X5.3 体用关系可判定", r["ti_yong"] in ("用生体", "体生用", "比和", "体克用", "用克体"), r["ti_yong"])

    # X6 CLI 冒烟
    env_py = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(SCRIPT_DIR / "xiaoliuren_xiaoliuren.py"), "num", "3", "5", "7"],
                       capture_output=True, text=True, env=env_py)
    check("X6.1 CLI num 可用", p.returncode == 0 and "排盘结果" in p.stdout, p.stderr[-200:])
    p = subprocess.run([sys.executable, str(SCRIPT_DIR / "xiaoliuren_xiaoliuren.py"), "time",
                        "--lunar-month", "1", "--lunar-day", "5", "--hour-zhi", "卯"],
                       capture_output=True, text=True, env=env_py)
    check("X6.2 CLI time 可用", p.returncode == 0, p.stderr[-200:])
    p = subprocess.run([sys.executable, str(SCRIPT_DIR / "xiaoliuren_xiaoliuren.py"), "gong",
                        "--tiangong", "大安", "--digong", "留连", "--rengong", "速喜"],
                       capture_output=True, text=True, env=env_py)
    check("X6.3 CLI gong 可用", p.returncode == 0, p.stderr[-200:])
    p = subprocess.run([sys.executable, str(SCRIPT_DIR / "xiaoliuren_xiaoliuren.py"), "num", "3", "5", "7",
                        "--live-hour", "子", "--json", "--question", "找钥匙"],
                       capture_output=True, text=True, env=env_py)
    env_ok = False
    try:
        env = json.loads(p.stdout)
        env_ok = (env.get("engine") == "xiaoliuren" and env["result"]["hour_zhi"] == "子"
                  and len(env["result"]["palaces"]) == 3)
    except json.JSONDecodeError:
        pass
    check("X6.4 --json 信封合法且时辰可覆盖", env_ok, p.stderr[-200:])

    print("-" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"通过 {passed}/{len(results)}")
    if passed != len(results):
        print("\n[结论] 存在失败项，未达发布门禁")
        return 1
    print("\n[结论] 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())