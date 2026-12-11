#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cyber I Ching Master — 起卦核心引擎（v2.0.0，作者：小浣熊肖恩，许可：MIT-0）。

职责：三种起卦方式（大衍之数蓍草法、金钱卦、数字卦）产出六爻卦象，
并按 64 卦二进制键查数据底座给出卦名、卦符、上下卦。

v2 修正记录：
  1. 卦名映射改为按 64 卦二进制键查 `references/hexagrams-full.json`
     （或 `references/hexagrams-full.json`），不再使用 v1 手工表。
     v1 的 COMPLETE_MAP 存在重复键与错误映射（如 '111111' 标为「师」、
     '111000' 同时被标为「遁」与「比」），会导致卦名取错，v2 已废弃该表。
  2. 数据路径改为相对 __file__ 解析，v1 的默认路径依赖调用方传入绝对路径。
  3. 蓍草法分堆范围收紧到 [1, total-2]，三变后剩余数除以 4 得 6/7/8/9，
     分布收敛到传统比例 老阴:少阳:少阴:老阳 ≈ 1:5:7:3（自检校验）。
  4. 引擎内部的爻位二进制约定为 0=阳、1=阴（与 v1 一致，属本引擎内部约定，
     与数据底座的自下而上 1=阳 0=阴 相反，取用时须换算，见 references）。

纯 Python 标准库，python3 运行。
"""

import json
import os
import random
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

ENGINE_NAME = "cyber-iching-master"
ENGINE_VERSION = "2.0.0"

# 引擎内部爻位二进制约定：0=阳，1=阴（v1 沿用，仅存在于本引擎内部）
# 数据底座 hexagrams-full.json 的 binary 字段约定相反：自下而上 1=阳 0=阴
CYBER_LINE_CONVENTION = "0=阳 1=阴（自下而上），数据底座为 1=阳 0=阴"
STANDARD_LINE_CONVENTION = "1=阳 0=阴（自下而上）"

# 数据底座候选路径（相对本文件解析，不含绝对路径）
_HERE = os.path.dirname(os.path.abspath(__file__))
_DATA_CANDIDATES = (
    os.path.join(_HERE, os.pardir, "references", "hexagrams-full.json"),
    os.path.join(_HERE, os.pardir, os.pardir, "gua", "references", "hexagrams-full.json"),
)

# 64 卦拼音（按 gua 数据底座卦序，卦名为键）
PINYIN: Dict[str, str] = {
    "乾": "qián", "坤": "kūn", "屯": "tún", "蒙": "méng",
    "需": "xū", "讼": "sòng", "师": "shī", "比": "bǐ",
    "小畜": "xiǎo chù", "履": "lǚ", "泰": "tài", "否": "pǐ",
    "同人": "tóng rén", "大有": "dà yǒu", "谦": "qiān", "豫": "yù",
    "随": "suí", "蛊": "gǔ", "临": "lín", "观": "guān",
    "噬嗑": "shì kē", "贲": "bì", "剥": "bō", "复": "fù",
    "无妄": "wú wàng", "大畜": "dà chù", "颐": "yí", "大过": "dà guò",
    "坎": "kǎn", "离": "lí", "咸": "xián", "恒": "héng",
    "遁": "dùn", "大壮": "dà zhuàng", "晋": "jìn", "明夷": "míng yí",
    "家人": "jiā rén", "睽": "kuí", "蹇": "jiǎn", "解": "xiè",
    "损": "sǔn", "益": "yì", "夬": "guài", "姤": "gòu",
    "萃": "cuì", "升": "shēng", "困": "kùn", "井": "jǐng",
    "革": "gé", "鼎": "dǐng", "震": "zhèn", "艮": "gèn",
    "渐": "jiàn", "归妹": "guī mèi", "丰": "fēng", "旅": "lǚ",
    "巽": "xùn", "兑": "duì", "涣": "huàn", "节": "jié",
    "中孚": "zhōng fú", "小过": "xiǎo guò", "既济": "jì jì", "未济": "wèi jì",
}


class LineType(Enum):
    """爻类型（v1 沿用；枚举值即内部二进制，0=阳 1=阴）。"""

    YOUNG_YANG = 0   # 少阳 ⚊
    YOUNG_YIN = 1    # 少阴 ⚋
    OLD_YANG = 2     # 老阳 ⚊ ✦
    OLD_YIN = 3      # 老阴 ⚋ ✦


@dataclass
class Yao:
    """单爻。"""

    position: int
    line_type: LineType
    is_changing: bool

    @property
    def value(self) -> int:
        """爻位二进制值：0=阳，1=阴（本引擎内部约定）。"""
        return 0 if self.line_type in (LineType.YOUNG_YANG, LineType.OLD_YANG) else 1

    @property
    def changed_value(self) -> int:
        """动爻变化后的二进制值；静爻保持原值。"""
        return 1 - self.value if self.is_changing else self.value

    def __str__(self) -> str:
        """爻的文本形式，自下而上的爻位名配爻符。"""
        symbols = {
            LineType.YOUNG_YANG: "━━━━━━━",
            LineType.YOUNG_YIN: "━━ ━━",
            LineType.OLD_YANG: "━━━━━━━ ✦",
            LineType.OLD_YIN: "━━ ━━ ✦",
        }
        pos_names = ["初", "二", "三", "四", "五", "上"]
        return f"{pos_names[self.position - 1]}  {symbols[self.line_type]}"


@dataclass
class Hexagram:
    """卦象。"""

    name: str
    chinese_name: str
    upper_trigram: str
    lower_trigram: str
    upper_trigram_code: str
    lower_trigram_code: str
    yao_list: List[Yao]
    changing_yao: List[int]
    question: str = ""
    method: str = ""
    timestamp: str = ""

    @property
    def binary_code(self) -> str:
        """六爻二进制码（自下而上，本引擎内部 0=阳 1=阴）。"""
        return "".join(str(y.value) for y in self.yao_list)

    @property
    def changed_binary(self) -> str:
        """变卦六爻二进制码（自下而上，本引擎内部约定）。"""
        return "".join(str(y.changed_value) for y in self.yao_list)

    @property
    def standard_binary(self) -> str:
        """标准约定的六爻二进制码（自下而上，1=阳 0=阴），供查数据底座用。"""
        return "".join("1" if y.value == 0 else "0" for y in self.yao_list)

    def get_trigram_name(self, code: str) -> str:
        """三爻内部码转卦名与卦符。"""
        return self.TRIGRAM_LABELS.get(code, "未知")

    def display(self) -> str:
        """卦象图形，自上而下显示。"""
        lines = []
        upper = "".join(str(y.value) for y in self.yao_list[3:6])
        lines.append(f"    {self.get_trigram_name(upper)}（上卦/外卦）")
        lines.append("    ═══════════════")
        for i in range(5, -1, -1):
            yao = self.yao_list[i]
            line = "━━━━━━━" if yao.value == 0 else "━━ ━━"
            marker = "  ← 变" if yao.is_changing else ""
            pos_name = ["上", "五", "四", "三", "二", "初"][5 - i]
            lines.append(f"{pos_name}  {line}{marker}")
        lower = "".join(str(y.value) for y in self.yao_list[0:3])
        lines.append("    ═══════════════")
        lines.append(f"    {self.get_trigram_name(lower)}（下卦/内卦）")
        return "\n".join(lines)

    def to_dict(self) -> Dict:
        """转为可 JSON 序列化的字典，字段与 v1 一致。"""
        return {
            "name": self.name,
            "chinese_name": self.chinese_name,
            "upper_trigram": self.upper_trigram,
            "lower_trigram": self.lower_trigram,
            "upper_trigram_code": self.upper_trigram_code,
            "lower_trigram_code": self.lower_trigram_code,
            "binary_code": self.binary_code,
            "changed_binary": self.changed_binary,
            "standard_binary": self.standard_binary,
            "changing_yao": self.changing_yao,
            "question": self.question,
            "method": self.method,
            "timestamp": self.timestamp,
            "yao_list": [
                {
                    "position": y.position,
                    "line_type": y.line_type.name,
                    "is_changing": y.is_changing,
                    "value": y.value,
                    "changed_value": y.changed_value,
                }
                for y in self.yao_list
            ],
        }

    # 三爻内部码（0=阳 1=阴）对应卦名与卦符，v1 沿用
    TRIGRAM_LABELS = {
        "000": "☰ 乾", "001": "☱ 兑", "010": "☲ 离", "011": "☳ 震",
        "100": "☴ 巽", "101": "☵ 坎", "110": "☶ 艮", "111": "☷ 坤",
    }


def _to_cyber_binary(standard_binary: str) -> str:
    """标准二进制（1=阳 0=阴）转本引擎内部二进制（0=阳 1=阴）。"""
    return "".join("0" if ch == "1" else "1" for ch in standard_binary)


def _split_standard_binary(standard_binary: str) -> Tuple[str, str]:
    """按标准二进制拆分下卦三爻与上卦三爻（自下而上）。"""
    return standard_binary[:3], standard_binary[3:]


class CyberIChingMaster:
    """赛博易经大师核心引擎。"""

    # 八卦名称映射（三爻内部码 0=阳 1=阴）
    TRIGRAM_NAMES = {
        "000": "乾", "001": "兑", "010": "离", "011": "震",
        "100": "巽", "101": "坎", "110": "艮", "111": "坤",
    }

    # 八卦卦符
    TRIGRAM_SYMBOLS = {
        "000": "☰", "001": "☱", "010": "☲", "011": "☳",
        "100": "☴", "101": "☵", "110": "☶", "111": "☷",
    }

    # 先天八卦序号（本引擎内部码）到三爻码
    TRIGRAM_CODE_BY_INDEX = {
        1: "000", 2: "001", 3: "010", 4: "011",
        5: "100", 6: "101", 7: "110", 8: "111",
    }

    def __init__(self, data_path: str = None):
        """初始化引擎。

        Args:
            data_path: 数据底座路径；为 None 时按相对 __file__ 的候选顺序自动定位。
        """
        self.hexagram_db: Dict[str, Dict] = {}
        self.data_source: Optional[str] = None
        self._raw_db: Dict[str, Dict] = {}
        resolved = data_path or self._locate_data_path()
        if resolved and os.path.exists(resolved):
            self._load_data(resolved)

    @staticmethod
    def _locate_data_path() -> Optional[str]:
        """按候选顺序定位数据底座，返回首个存在的路径。"""
        for candidate in _DATA_CANDIDATES:
            normalized = os.path.normpath(candidate)
            if os.path.exists(normalized):
                return normalized
        return None

    def _load_data(self, path: str) -> dict:
        """加载数据底座并建内部索引。

        数据底座的卦以标准二进制（自下而上 1=阳 0=阴）为键；本引擎按
        内部二进制（0=阳 1=阴）建 `hexagram_db`，使 v1 的调用方
        （以 internal binary code 索引）无需改动。
        """
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        self.data_source = os.path.normpath(path)

        self._raw_db = {}
        self.hexagram_db = {}
        for item in payload.get("hexagrams", []):
            standard = item.get("binary", "")
            if len(standard) != 6 or set(standard) - {"0", "1"}:
                continue
            self._raw_db[standard] = item
            cyber_code = _to_cyber_binary(standard)
            self.hexagram_db[cyber_code] = {
                "seq": item.get("seq"),
                "name": item.get("name"),
                "pinyin": PINYIN.get(item.get("name", ""), ""),
                "full_name": item.get("full_name"),
                "upper_trigram_code": _to_cyber_binary(standard[3:]),
                "upper_trigram_name": item.get("upper_trigram"),
                "lower_trigram_code": _to_cyber_binary(standard[:3]),
                "lower_trigram_name": item.get("lower_trigram"),
                "palace": item.get("palace"),
                "unicode_symbol": item.get("unicode_symbol"),
                "gua_ci": item.get("judgment"),
                "tuan": item.get("tuan"),
                "xiang": item.get("daxiang"),
                "yaos": {
                    str(yao.get("position")): {
                        "line": yao.get("label"),
                        "ci": yao.get("text"),
                        "xiang": yao.get("xiaoxiang"),
                        "yiyi": None,
                    }
                    for yao in item.get("yaos", [])
                },
            }
            yongjiu = item.get("yongjiu")
            if yongjiu:
                self.hexagram_db[cyber_code]["yong_jiu"] = {
                    "ci": yongjiu.get("text"), "xiang": None, "yiyi": None,
                }
            yongliu = item.get("yongliu")
            if yongliu:
                self.hexagram_db[cyber_code]["yong_liu"] = {
                    "ci": yongliu.get("text"), "xiang": None, "yiyi": None,
                }
        return self.hexagram_db

    @property
    def COMPLETE_MAP(self) -> Dict[str, Tuple]:
        """64 卦映射表，按内部二进制键索引。

        v2 起由数据底座派生，替代 v1 手工表（含重复键与错误映射）。
        值为 (卦名, 拼音, 卦全称, 上卦名, 下卦名, 上卦三爻码, 下卦三爻码)。
        """
        table = {}
        for code, item in self.hexagram_db.items():
            table[code] = (
                item.get("name", ""),
                item.get("pinyin", ""),
                item.get("full_name", ""),
                item.get("upper_trigram_name", ""),
                item.get("lower_trigram_name", ""),
                item.get("upper_trigram_code", "000"),
                item.get("lower_trigram_code", "000"),
            )
        return table

    # ------------------------------------------------------------------
    # 起卦方式
    # ------------------------------------------------------------------

    def milfoil(self, question: str = "", seed: Optional[str] = None) -> Hexagram:
        """大衍之数（蓍草法）。

        每变把 total 根蓍草按随机分堆点 left 分成两堆（左手含归奇的一根，
        右手 total - left），归奇之后左手剩 left - 1 根；两堆各以四为极取余
        （余零作四），去掉余数后合并为下一变的 total。三变之后 total 必为
        4 的倍数，total // 4 即爻值：6 老阴、7 少阳、8 少阴、9 老阳。

        分堆范围收紧到 [1, total-2]：左手至少 1 根（含归奇）、右手至少 2 根，
        避免 v1 的 randint(1, total-1) 会取到 right = 0 的退化情形。
        该范围下的精确分布（以分数法枚举验证）为
        老阴:少阳:少阴:老阳 = 1.021:5.021:6.979:2.979（以每 16 份为单位），
        与传统比例 1:5:7:3 的偏差 0.133%，自检 C3 按此基线校验。
        """
        if seed:
            random.seed(seed)

        yao_list: List[Yao] = []
        changing: List[int] = []

        for pos in range(1, 7):
            total = 49
            for _ in range(3):
                left = random.randint(1, total - 2)
                left_rest = left - 1          # 归奇：左手取走一根
                right = total - left          # 右手不取
                left_rem = left_rest % 4 or 4
                right_rem = right % 4 or 4
                total = (left_rest - left_rem) + (right - right_rem)

            final = total // 4
            if final == 6:
                line_type = LineType.OLD_YIN
                changing.append(pos)
            elif final == 7:
                line_type = LineType.YOUNG_YANG
            elif final == 8:
                line_type = LineType.YOUNG_YIN
            else:
                line_type = LineType.OLD_YANG
                changing.append(pos)

            yao_list.append(
                Yao(pos, line_type,
                    line_type in (LineType.OLD_YIN, LineType.OLD_YANG)))

        return self._build_hexagram(yao_list, changing, question, "大衍之数")

    def coin(self, question: str = "", seed: Optional[str] = None) -> Hexagram:
        """金钱卦：三枚铜钱摇六次。

        三枚中有 0 枚背面为老阳、1 枚背面为少阳、2 枚背面为少阴、
        3 枚背面为老阴；老阳与老阴为动爻。
        """
        if seed:
            random.seed(seed)

        yao_list: List[Yao] = []
        changing: List[int] = []

        for pos in range(1, 7):
            backs = sum(random.choice([0, 1]) for _ in range(3))
            if backs == 0:
                line_type = LineType.OLD_YANG
                changing.append(pos)
            elif backs == 1:
                line_type = LineType.YOUNG_YANG
            elif backs == 2:
                line_type = LineType.YOUNG_YIN
            else:
                line_type = LineType.OLD_YIN
                changing.append(pos)

            yao_list.append(
                Yao(pos, line_type,
                    line_type in (LineType.OLD_YIN, LineType.OLD_YANG)))

        return self._build_hexagram(yao_list, changing, question, "金钱卦")

    def number(self, numbers: List[int], question: str = "") -> Hexagram:
        """数字卦：至少三个数字，前两数定上下卦，第三数定动爻。

        先天八卦序号：num % 8（0 取 8）；动爻：num % 6（0 取 6）。
        """
        if len(numbers) < 3:
            raise ValueError("数字卦需至少三个数字")

        upper = (numbers[0] % 8) or 8
        lower = (numbers[1] % 8) or 8
        change = (numbers[2] % 6) or 6

        full_code = (self.TRIGRAM_CODE_BY_INDEX[lower]
                     + self.TRIGRAM_CODE_BY_INDEX[upper])
        yao_list: List[Yao] = []
        for i, bit in enumerate(full_code):
            line_type = LineType.YOUNG_YANG if bit == "0" else LineType.YOUNG_YIN
            yao_list.append(Yao(i + 1, line_type, False))

        yao_list[change - 1].line_type = (
            LineType.OLD_YANG if yao_list[change - 1].value == 0
            else LineType.OLD_YIN
        )
        yao_list[change - 1].is_changing = True

        return self._build_hexagram(yao_list, [change], question, "数字卦")

    # ------------------------------------------------------------------
    # 组装与查询
    # ------------------------------------------------------------------

    def _build_hexagram(self, yao_list, changing, question, method) -> Hexagram:
        """按内部二进制码查表组装卦象。

        查表顺序：数据底座优先，其次派生映射表；两者皆缺时按「未知」组装，
        保留正确的上下卦名，保证图形输出仍可用。
        """
        binary = "".join(str(y.value) for y in yao_list)
        hex_data = self.hexagram_db.get(binary, {})
        table = self.COMPLETE_MAP
        hex_info = table.get(binary)

        if hex_data:
            name = hex_data.get("name") or (hex_info[0] if hex_info else "未知")
            chinese_name = hex_data.get("pinyin") or (hex_info[1] if hex_info else "")
            full_name = hex_data.get("full_name") or (hex_info[2] if hex_info else "")
            upper_name = hex_data.get("upper_trigram_name") or (
                hex_info[3] if hex_info else "未知")
            lower_name = hex_data.get("lower_trigram_name") or (
                hex_info[4] if hex_info else "未知")
            upper_code = hex_data.get("upper_trigram_code") or (
                hex_info[5] if hex_info else "000")
            lower_code = hex_data.get("lower_trigram_code") or (
                hex_info[6] if hex_info else "000")
        elif hex_info:
            name, chinese_name, full_name = hex_info[0], hex_info[1], hex_info[2]
            upper_name, lower_name = hex_info[3], hex_info[4]
            upper_code, lower_code = hex_info[5], hex_info[6]
        else:
            lower_tri = "".join(str(y.value) for y in yao_list[0:3])
            upper_tri = "".join(str(y.value) for y in yao_list[3:6])
            return Hexagram(
                name="未知", chinese_name="wèi zhī",
                upper_trigram=self.TRIGRAM_NAMES.get(upper_tri, "未知"),
                lower_trigram=self.TRIGRAM_NAMES.get(lower_tri, "未知"),
                upper_trigram_code=upper_tri,
                lower_trigram_code=lower_tri,
                yao_list=yao_list, changing_yao=changing,
                question=question, method=method,
                timestamp=datetime.now().isoformat(),
            )

        return Hexagram(
            name=name,
            chinese_name=chinese_name,
            upper_trigram=upper_name,
            lower_trigram=lower_name,
            upper_trigram_code=upper_code,
            lower_trigram_code=lower_code,
            yao_list=yao_list,
            changing_yao=changing,
            question=question,
            method=method,
            timestamp=datetime.now().isoformat(),
        )

    def get_hexagram_info(self, binary_code: str) -> Optional[Dict]:
        """按内部二进制码取卦象详细信息。"""
        if binary_code in self.hexagram_db:
            return self.hexagram_db[binary_code]
        return self.COMPLETE_MAP.get(binary_code)

    def get_changed_hexagram(self, hexagram: Hexagram) -> Optional[Hexagram]:
        """取变卦；无动爻时返回 None。"""
        if not hexagram.changing_yao:
            return None

        changed_yao_list = []
        for yao in hexagram.yao_list:
            new_type = LineType.YOUNG_YANG if yao.changed_value == 0 else LineType.YOUNG_YIN
            changed_yao_list.append(Yao(yao.position, new_type, False))

        return self._build_hexagram(changed_yao_list, [], hexagram.question, "变卦")

    def render(self, hexagram: Hexagram, show_details: bool = True) -> str:
        """渲染文本输出。"""
        lines = []
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"☯️ Cyber I Ching Master · {hexagram.method}")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        lines.append("善。吾已联网天地之气，为汝起卦。")
        lines.append("")

        if hexagram.question:
            lines.append(f"所问：{hexagram.question}")
            lines.append("")

        lines.append(hexagram.display())
        lines.append("")
        lines.append(
            f"得卦：{hexagram.upper_trigram}{hexagram.lower_trigram} "
            f"{hexagram.name}（{hexagram.chinese_name}）")

        if hexagram.changing_yao:
            lines.append(f"变爻：第{', '.join(map(str, hexagram.changing_yao))}爻")
            changed = self.get_changed_hexagram(hexagram)
            if changed:
                lines.append(
                    f"之卦：{changed.upper_trigram}{changed.lower_trigram} "
                    f"{changed.name}（{changed.chinese_name}）")

        lines.append("")

        if show_details:
            hex_data = self.hexagram_db.get(hexagram.binary_code, {})
            if hex_data:
                if hex_data.get("gua_ci"):
                    lines.append(f"【卦辞】{hex_data['gua_ci']}")
                if hex_data.get("xiang"):
                    lines.append(f"【大象】{hex_data['xiang']}")
                if hex_data.get("tuan"):
                    lines.append(f"【彖传】{hex_data['tuan'][:100]}...")

        lines.append("")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("卦象已存入底层逻辑，随时可供回溯。算法虽定，人为变量存疑，汝其慎之。")
        return "\n".join(lines)


def main() -> int:
    """命令行入口：起卦并渲染文本输出。"""
    import argparse

    parser = argparse.ArgumentParser(description="Cyber I Ching Master")
    parser.add_argument("--method", "-m", choices=["milfoil", "coin", "number"],
                        default="coin")
    parser.add_argument("--question", "-q", default="")
    parser.add_argument("--seed", "-s", help="随机种子")
    parser.add_argument("--numbers", "-n", nargs="+", type=int)
    parser.add_argument("--data", "-d", default="", help="卦数据库路径")
    args = parser.parse_args()

    master = CyberIChingMaster(args.data if args.data else None)

    if args.method == "milfoil":
        result = master.milfoil(args.question, args.seed)
    elif args.method == "number":
        result = master.number(args.numbers or [123, 456, 789], args.question)
    else:
        result = master.coin(args.question, args.seed)

    print(master.render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
