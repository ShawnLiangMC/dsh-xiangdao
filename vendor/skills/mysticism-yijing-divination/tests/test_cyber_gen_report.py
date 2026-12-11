# -*- coding: utf-8 -*-
"""可视化报告渲染的 unittest 用例。

运行：python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

# 导入风格与其余五个子技能一致：插入脚本目录后按顶层模块名导入，
# 不使用 scripts. 包路径。
import cyber_gen_report as gr  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
GEN_REPORT_CLI = str(SKILL_DIR / "scripts" / "cyber_gen_report.py")
TEMPLATE = SKILL_DIR / "assets" / "report-template.html"

SECTION_TITLES = ["一、起卦与排盘结果", "二、卦象映射对比表", "三、分层关键判断",
                  "四、具体建议表", "五、应期", "六、结语"]
YAO_HEADERS = ["爻位", "六神", "六亲", "干支", "动静", "变爻", "旬空"]
WUXING_GRIDS = ["用生体", "体用比和", "体克用", "体生用", "用克体"]


def sample_payload():
    """构造一份覆盖四个引擎信封的 payload。"""
    return {
        "meta": {"title": "测试报告", "question": "测试占问", "generated_at": "2026-10-14 00:00:00"},
        "gua": gr.build_minimal_payload()["gua"],
        "liuyao": {"engine": "cast_liuyao", "schema_version": "1.0", "result": {
            "hexagram": "泽天夬", "palace": "坤宫",
            "shi": {"position": 5, "label": "九五", "liuqin": "子孙", "ganzhi": "丁酉"},
            "ying": {"position": 2, "label": "九二", "liuqin": "官鬼", "ganzhi": "甲寅"},
            "month_branch": "戌", "day_ganzhi": "辛酉", "xunkong": ["子", "丑"],
            "yaos": [
                {"position": 1, "label": "初九", "yang": True, "value": 7, "kind": "少阳",
                 "moving": False, "ganzhi": "甲子", "liuqin": "子孙", "liushen": "白虎", "xunkong": True},
                {"position": 4, "label": "九四", "yang": True, "value": 9, "kind": "老阳",
                 "moving": True, "ganzhi": "丁亥", "liuqin": "妻财", "liushen": "朱雀", "xunkong": False,
                 "bian": {"yang": False, "ganzhi": "戊申", "liuqin": "子孙", "xunkong": False}},
            ],
        }},
        "meihua": {"engine": "meihua", "schema_version": "1.0", "result": {
            "ben_gua": {"full_name": "火山旅", "binary": "001101"},
            "ti_yong": {"ti_name": "艮", "ti_wuxing": "土", "yong_name": "离", "yong_wuxing": "火",
                        "moving": 4, "moving_in": "上卦", "reasoning": "动爻在第 4 爻 → 故离为用、艮为体"},
            "relation": {"ben": {"relation": "用生体", "level": "吉", "meaning": "外来助力"},
                         "bian": {"relation": "体用比和", "level": "吉"}},
            "wangshuai": {"month_branch": "戌", "season": "四季末",
                          "ti": {"state": "旺"}, "yong": {"state": "休"}},
            "xunkong": {"branches": ["子", "丑"], "ti_void": True, "yong_void": False},
        }},
        "xiaoliuren": {"engine": "xiaoliuren", "schema_version": "1.0", "result": {
            "hour_zhi": "子", "hour_range": "23:00-01:00", "hour_wuxing": "水",
            "ti_yong": "用生体", "live_god_start": "大安",
            "palaces": [
                {"role": "天宫", "gong": "速喜", "wuxing": "火", "jixiong": "吉",
                 "shishen": "子孙", "dead_god": "朱雀火", "live_god": "勾陈"},
                {"role": "地宫", "gong": "大安", "wuxing": "木", "jixiong": "大吉",
                 "shishen": "兄弟", "dead_god": "青龙木", "live_god": "青龙"},
                {"role": "人宫", "gong": "大安", "wuxing": "木", "jixiong": "大吉",
                 "shishen": "我", "dead_god": "青龙木", "live_god": "青龙"},
            ],
            "correction_note": "道传体系版本口径",
        }},
        "mapping": {"caption": "二选一问题",
                    "headers": ["选项", "卦象对应", "依据（脚本字段）", "倾向"],
                    "rows": [["换工作", "泽天夬", "result.gua_info.judgment", "目前看更可能"]]},
        "layers": {"principal": [["六爻", "用神妻财临九四"]],
                   "support": ["卦辞有量级限定语，措辞降一档"],
                   "speed": [], "uncertainty": "中"},
        "advice": [["自己", "本周更新一版简历"], ["对方", "主动同步时间表"]],
        "yingqi": {"method": "四法取交集", "range": "两个月前后", "unit": "月",
                   "basis": "result.wangshuai.ti.state", "note": "以现实进展为准"},
        "epilogue": {"poem": ["一爻动处见枢机", "用生体来多助力", "两月前后见分晓", "占问已了心自定"],
                     "plain": "现在动比不动好，两个月内见分晓。",
                     "disclaimer": "卦象仅供传统文化参考，不构成医疗、法律、投资、婚姻等专业建议。"},
        "arbitration": {"headers": list(gr.ARBITRATION_HEADERS),
                        "rows": [["六爻纳甲", "偏吉", "result.shi", "主判层", "采纳", "第一步"]],
                        "uncertainty": "中"},
    }


class TestTemplateOffline(unittest.TestCase):
    """模板离线可用。"""

    @classmethod
    def setUpClass(cls):
        cls.text = TEMPLATE.read_text(encoding="utf-8")

    def test_no_external_requests(self):
        for marker in ("http://", "https://", "//cdn", "@import"):
            self.assertNotIn(marker, self.text, "模板不应引用 {}".format(marker))

    def test_inline_css_and_js(self):
        self.assertIn("<style>", self.text)
        self.assertIn("<script>", self.text)
        self.assertNotIn("<link", self.text)

    def test_no_unicode_hexagram_symbols_in_markup(self):
        """卦符不得用 Unicode 卦字符渲染，避免系统字体缺字形退化为方块。"""
        self.assertIn('canvas', self.text)
        self.assertIn('getContext("2d")', self.text)
        for symbol in ("☰", "☱", "☲", "☳"):
            self.assertNotIn(symbol, self.text)

    def test_section_titles_present_and_ordered(self):
        positions = []
        for title in SECTION_TITLES:
            self.assertIn(title, self.text, "缺版块标题 {}".format(title))
            positions.append(self.text.index(title))
        self.assertEqual(positions, sorted(positions), "六段式顺序被打乱")

    def test_yao_table_headers(self):
        for header in YAO_HEADERS:
            self.assertIn(header, self.text, "装卦表缺列 {}".format(header))

    def test_xiaoliuren_four_columns(self):
        for role in ("天宫", "地宫", "人宫", "时辰"):
            self.assertIn(role, self.text, "小六壬表缺列 {}".format(role))
        for marker in ("死六神", "活神", "六亲", "宫位"):
            self.assertIn(marker, self.text, "小六壬表缺项 {}".format(marker))

    def test_wuxing_grids_present(self):
        for grid in WUXING_GRIDS:
            self.assertIn(grid, self.text, "体用生克缺格 {}".format(grid))

    def test_typography_rules(self):
        self.assertIn("font-size: 16px", self.text)
        self.assertIn("line-height: 1.75", self.text)
        self.assertIn("blockquote.quote", self.text)
        self.assertIn("@media (max-width: 640px)", self.text)

    def test_yingqi_caveat_and_disclaimer(self):
        self.assertIn("应期只是概率倾向，非确定日期", self.text)
        self.assertIn("不构成医疗、法律、投资、婚姻等专业建议", self.text)

    def test_footer_signature_and_license(self):
        self.assertIn("小浣熊肖恩", self.text)
        self.assertIn("MIT-0", self.text)

    def test_not_cast_marker(self):
        self.assertIn('var NOT_CAST = "本次未起";', self.text)


class TestValidatePayload(unittest.TestCase):
    """数据契约校验。"""

    def test_valid_payload_passes(self):
        payload = sample_payload()
        self.assertIs(gr.validate_payload(payload), payload)

    def test_empty_object_is_valid(self):
        self.assertEqual(gr.validate_payload({}), {})

    def test_non_object_raises(self):
        for bad in ([], "text", 123, 1.5, None, True):
            with self.assertRaises(ValueError):
                gr.validate_payload(bad)

    def test_unknown_key_raises(self):
        with self.assertRaises(ValueError) as ctx:
            gr.validate_payload({"gu": {}})
        self.assertIn("未知顶层键", str(ctx.exception))

    def test_object_key_type_raises(self):
        for key in ("meta", "mapping", "layers", "yingqi", "epilogue", "arbitration"):
            with self.assertRaises(ValueError):
                gr.validate_payload({key: "not-an-object"})

    def test_envelope_key_type_raises(self):
        for key in ("gua", "liuyao", "meihua", "xiaoliuren"):
            with self.assertRaises(ValueError):
                gr.validate_payload({key: []})

    def test_advice_key_type_raises(self):
        with self.assertRaises(ValueError):
            gr.validate_payload({"advice": {}})

    def test_arbitration_headers_must_be_fixed_six(self):
        with self.assertRaises(ValueError):
            gr.validate_payload({"arbitration": {"headers": ["流派", "结论"]}})

    def test_arbitration_headers_accept_canonical(self):
        payload = {"arbitration": {"headers": list(gr.ARBITRATION_HEADERS)}}
        self.assertEqual(gr.validate_payload(payload), payload)


class TestRender(unittest.TestCase):
    """渲染行为。"""

    def test_render_returns_complete_html(self):
        html = gr.render(sample_payload())
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertTrue(html.rstrip().endswith("</html>"))
        self.assertEqual(html.count(gr.PLACEHOLDER_PREFIX), 1)
        self.assertNotIn(gr.PLACEHOLDER_PREFIX + "{...};", html)

    def test_render_empty_payload_does_not_raise(self):
        html = gr.render({})
        self.assertEqual(html.count(gr.PLACEHOLDER_PREFIX), 1)

    def test_render_injects_only_given_keys(self):
        html = gr.render({"gua": {"engine": "qi_gua"}})
        self.assertIn('"engine": "qi_gua"', html)
        self.assertNotIn('"palaces"', html)

    def test_render_escapes_closing_script_tag(self):
        html = gr.render({"meta": {"title": "</script><b>x</b>"}})
        self.assertNotIn("</script><b>x</b>", html)
        self.assertIn("<\\/script>", html)

    def test_render_keeps_chinese_readable(self):
        html = gr.render(sample_payload())
        self.assertIn("泽天夬", html)
        self.assertIn("用生体", html)
        self.assertIn("速喜", html)

    def test_render_with_custom_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "custom.html"
            custom.write_text(
                "<html><body><script>\nconst REPORT_DATA = {...};\n</script></body></html>",
                encoding="utf-8")
            html = gr.render({"meta": {"title": "自定义"}}, str(custom))
        self.assertIn('"title": "自定义"', html)
        self.assertNotIn("六、结语", html)

    def test_render_template_without_placeholder_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.html"
            bad.write_text("<html><body>无占位</body></html>", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                gr.render({}, str(bad))
        self.assertIn("占位对象", str(ctx.exception))

    def test_render_template_with_two_placeholders_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "twice.html"
            bad.write_text(
                "const REPORT_DATA = {...};\nconst REPORT_DATA = {...};\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                gr.render({}, str(bad))

    def test_render_missing_template_raises(self):
        with self.assertRaises(ValueError):
            gr.render({}, str(SKILL_DIR / "assets" / "not-exist.html"))

    def test_render_revalidates_payload(self):
        with self.assertRaises(ValueError):
            gr.render({"bad_key": 1})


class TestMinimalPayload(unittest.TestCase):
    """内置最小样例。"""

    def test_shape(self):
        payload = gr.build_minimal_payload()
        self.assertEqual(set(payload.keys()), {"meta", "gua"})
        self.assertEqual(payload["gua"]["engine"], "qi_gua")
        self.assertEqual(payload["gua"]["result"]["changing_positions"], [2, 5])

    def test_renders(self):
        html = gr.render(gr.build_minimal_payload())
        self.assertIn("地天泰", html)


class TestCli(unittest.TestCase):
    """命令行行为。"""

    def run_cli(self, *args):
        return subprocess.run([sys.executable, GEN_REPORT_CLI, *args],
                              capture_output=True, text=True, env=RUN_ENV)

    def test_example_to_stdout(self):
        proc = self.run_cli("--example")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.startswith("<!DOCTYPE html>"))

    def test_payload_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload_path = Path(tmp) / "payload.json"
            payload_path.write_text(json.dumps(sample_payload(), ensure_ascii=False), encoding="utf-8")
            out_path = Path(tmp) / "report.html"
            proc = self.run_cli("--payload", str(payload_path), "--out", str(out_path))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("已生成报告", proc.stdout)
            self.assertTrue(out_path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))

    def test_missing_payload_argument_exits_two(self):
        proc = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--payload", proc.stderr)

    def test_mutually_exclusive_arguments_exits_two(self):
        proc = self.run_cli("--example", "--payload", "x.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("互斥", proc.stderr)

    def test_invalid_payload_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload_path = Path(tmp) / "payload.json"
            payload_path.write_text('{"bad_key": 1}', encoding="utf-8")
            proc = self.run_cli("--payload", str(payload_path))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("未知顶层键", proc.stderr)

    def test_missing_file_exits_two(self):
        proc = self.run_cli("--payload", "no-such-file.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("无法读取", proc.stderr)

    def test_help_documents_no_cross_skill_read(self):
        proc = self.run_cli("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("payload", proc.stdout)


class TestSourceHygiene(unittest.TestCase):
    """源码卫生。"""

    def test_no_absolute_path_literals(self):
        source = (SKILL_DIR / "scripts" / "cyber_gen_report.py").read_text(encoding="utf-8")
        for marker in ("/Us" + "ers/", "C:" + chr(92) + "Users", chr(92) + "Users"):
            self.assertNotIn(marker, source)

    def test_no_third_party_imports(self):
        source = (SKILL_DIR / "scripts" / "cyber_gen_report.py").read_text(encoding="utf-8")
        for forbidden in ("import requests", "import jinja2", "from jinja2", "import yaml"):
            self.assertNotIn(forbidden, source)

    def test_template_path_resolved_from_file(self):
        self.assertTrue(str(gr.DEFAULT_TEMPLATE).startswith(str(SKILL_DIR)))
        self.assertTrue(gr.DEFAULT_TEMPLATE.is_file())


if __name__ == "__main__":
    unittest.main()