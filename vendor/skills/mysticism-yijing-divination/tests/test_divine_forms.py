# -*- coding: utf-8 -*-
"""交付形态（P2-3）的 unittest 用例。

运行：python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import cyber_gen_report as gr  # noqa: E402
import divine  # noqa: E402
import router as rt  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
DIVINE_CLI = str(SKILL_DIR / "scripts" / "divine.py")

QUESTION = "帮我看看这次面试能不能通过"

#: 手工构造的一批信封（不起卦，只测拼装逻辑；真实链路由 selftest_all 第四段覆盖）
FAKE_ENVELOPES = {
    "gua": {"ok": True, "result": {
        "gua_full_name": "泽雷随", "binary_sequence": [1, 0, 0, 1, 1, 0],
        "changing_positions": [2, 5],
        "selected_texts": {"rule": 3, "rule_name": "二爻变",
                           "basis": [{"source": "泽雷随·九二", "label": "九二",
                                      "text": "包荒，用冯河"}]},
    }, "error": "", "argv": []},
    "liuyao": {"ok": True, "result": {
        "hexagram": "泽雷随", "palace": "震宫",
        "shi": {"position": 4, "liuqin": "妻财"},
        "xunkong": "子丑",
    }, "error": "", "argv": []},
    "meihua": {"ok": False, "result": {}, "error": "本次未起", "argv": []},
    "xiaoliuren": {"ok": False, "result": {}, "error": "本次未起", "argv": []},
}


def fake_decision():
    """一条 single_verdict 档的决策（不落盘、不随机）。"""
    return rt.route(QUESTION)


class OutputFormEnumTest(unittest.TestCase):
    """形态枚举三处一致。"""

    def test_enum_matches_router(self):
        self.assertEqual(divine.OUTPUT_FORMS, rt.OUTPUT_FORMS)

    def test_enum_matches_route_rules(self):
        rules = json.loads((SKILL_DIR / "config" / "route-rules.json")
                           .read_text(encoding="utf-8"))
        declared = tuple((rules.get("enum_sync") or {}).get("output_forms") or ())
        self.assertEqual(declared, rt.OUTPUT_FORMS)

    def test_all_plans_use_legal_form(self):
        rules = json.loads((SKILL_DIR / "config" / "route-rules.json")
                           .read_text(encoding="utf-8"))
        plans = rt.load_domain_plans(rules)
        for domain in rt.DOMAINS:
            form = (plans.get(domain) or {}).get("output_form")
            self.assertIn(form, rt.OUTPUT_FORMS, "分域 {} 取值非法".format(domain))


class PayloadBuildTest(unittest.TestCase):
    """build_report_payload 的结构契约。"""

    def setUp(self):
        self.decision = fake_decision()
        self.payload = divine.build_report_payload(
            self.decision, FAKE_ENVELOPES, QUESTION)

    def test_top_level_keys_within_contract(self):
        """顶层键必须是 cyber_gen_report 白名单的子集。"""
        unknown = [k for k in self.payload if k not in gr.ALLOWED_KEYS]
        self.assertEqual(unknown, [])

    def test_payload_passes_renderer_validation(self):
        """payload 必须通过渲染器的严格校验（未知键即炸）。"""
        gr.validate_payload(self.payload)

    def test_envelopes_only_for_ok_layers(self):
        """只有起卦成功的层进信封键；meihua/xiaoliuren 本次未起。"""
        self.assertIn("gua", self.payload)
        self.assertIn("liuyao", self.payload)
        self.assertNotIn("meihua", self.payload)
        self.assertNotIn("xiaoliuren", self.payload)

    def test_layers_groups(self):
        """主判层是 liuyao；速断层未参与。"""
        layers = self.payload["layers"]
        self.assertEqual(len(layers["principal"]), 1)
        self.assertEqual(layers["principal"][0][0], "六爻纳甲")
        self.assertEqual(layers["speed"], [])

    def test_fixed_sections(self):
        """第四/五/六段固定文案与 markdown 报告同源。"""
        self.assertEqual(len(self.payload["advice"]), 3)
        self.assertEqual(self.payload["advice"][0][0], "你自己")
        self.assertEqual(self.payload["yingqi"]["range"], divine.YINGQI_RANGE)
        self.assertEqual(len(self.payload["epilogue"]["poem"]), 4)
        self.assertTrue(self.payload["epilogue"]["disclaimer"])

    def test_arbitration_header_fixed(self):
        """仲裁表头固定六列，与渲染器常量一致。"""
        arbitration = self.payload["arbitration"]
        self.assertEqual(arbitration["headers"], gr.ARBITRATION_HEADERS)
        self.assertEqual(len(arbitration["rows"]), len(rt.MODULE_IDS))
        # 未参与的层如实填「本次未起」
        not_cast_rows = [r for r in arbitration["rows"] if r[1] == "本次未起"]
        self.assertEqual(len(not_cast_rows), 4)

    def test_arbitration_required_true_for_non_gray(self):
        """非灰区决策的 payload 必带仲裁表。"""
        self.assertTrue(self.decision.arbitration_required)
        self.assertIn("arbitration", self.payload)

    def test_gray_decision_has_no_arbitration(self):
        """灰区决策不起卦，payload 不带仲裁表。"""
        gray = rt.route("摇一卦看看")
        self.assertEqual(gray.domain, "clarify")
        payload = divine.build_report_payload(gray, {}, "摇一卦看看")
        self.assertNotIn("arbitration", payload)
        self.assertEqual(payload["layers"]["principal"], [])


class FormRenderTest(unittest.TestCase):
    """render_form 的三种产物。"""

    def setUp(self):
        self.workdir = Path(tempfile.mkdtemp(prefix="yijing-tform-"))
        self.decision = fake_decision()
        self.envelopes = dict(FAKE_ENVELOPES)

    def tearDown(self):
        for item in sorted(self.workdir.rglob("*"), reverse=True):
            try:
                item.rmdir() if item.is_dir() else item.unlink()
            except OSError:
                pass
        try:
            self.workdir.rmdir()
        except OSError:
            pass

    def test_markdown_form_has_six_sections(self):
        """markdown 形态：六段标题齐备（默认形态不回退）。"""
        import io
        import contextlib
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = divine.render_form(self.decision, self.envelopes,
                                      QUESTION, "markdown")
        self.assertEqual(code, 0)
        for title in divine.SECTION_TITLES:
            self.assertIn("## {}".format(title), buffer.getvalue())

    def test_html_form_renders_payload(self):
        """html 形态：注入 REPORT_DATA 且含占问句。"""
        import io
        import contextlib
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = divine.render_form(self.decision, self.envelopes,
                                      QUESTION, "html")
        self.assertEqual(code, 0)
        html = buffer.getvalue()
        self.assertIn("const REPORT_DATA", html)
        self.assertIn(QUESTION, html)

    def test_share_card_uses_own_template(self):
        """share_card 形态用分享卡模板（1080x1440 定尺）。"""
        import io
        import contextlib
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = divine.render_form(self.decision, self.envelopes,
                                      QUESTION, "share_card")
        self.assertEqual(code, 0)
        self.assertIn("1080px", buffer.getvalue())

    def test_docx_form_writes_real_ooxml(self):
        """docx 形态：五部件 OOXML 包。"""
        target = self.workdir / "report.docx"
        code = divine.render_form(self.decision, self.envelopes,
                                  QUESTION, "docx", str(target))
        self.assertEqual(code, 0)
        self.assertTrue(target.is_file())
        with zipfile.ZipFile(target) as bundle:
            names = sorted(bundle.namelist())
            document = bundle.read("word/document.xml").decode("utf-8")
        for part in ("[Content_Types].xml", "_rels/.rels", "word/document.xml",
                     "word/_rels/document.xml.rels", "word/styles.xml"):
            self.assertIn(part, names)
        for title in divine.SECTION_TITLES:
            self.assertIn(title, document)

    def test_docx_without_out_is_usage_error(self):
        """docx 缺 --out 返回用法错误 2。"""
        code = divine.render_form(self.decision, self.envelopes,
                                  QUESTION, "docx", None)
        self.assertEqual(code, 2)


class FormCliTest(unittest.TestCase):
    """divine.py --form 的 CLI 行为（真实链路，带 seed 可复现）。"""

    def setUp(self):
        self.workdir = Path(tempfile.mkdtemp(prefix="yijing-tcli2-"))

    def tearDown(self):
        for item in sorted(self.workdir.rglob("*"), reverse=True):
            try:
                item.rmdir() if item.is_dir() else item.unlink()
            except OSError:
                pass
        try:
            self.workdir.rmdir()
        except OSError:
            pass

    def run_cli(self, args):
        return subprocess.run([sys.executable, DIVINE_CLI] + args,
                              cwd=str(SCRIPT_DIR), capture_output=True,
                              text=True, env=RUN_ENV)

    def test_html_cli(self):
        proc = self.run_cli([QUESTION, "--seed", "20261015", "--form", "html"])
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(proc.stdout.lstrip().startswith("<!DOCTYPE html>"))
        self.assertIn("const REPORT_DATA", proc.stdout)
        self.assertIn("本次路由", proc.stderr)

    def test_docx_cli(self):
        target = self.workdir / "out.docx"
        proc = self.run_cli([QUESTION, "--seed", "20261015",
                             "--form", "docx", "--out", str(target)])
        self.assertEqual(proc.returncode, 0)
        self.assertTrue(target.is_file())

    def test_illegal_form_rejected(self):
        proc = self.run_cli([QUESTION, "--form", "pdf"])
        self.assertEqual(proc.returncode, 2)

    def test_json_and_form_conflict(self):
        proc = self.run_cli([QUESTION, "--json", "--form", "html"])
        self.assertEqual(proc.returncode, 2)

    def test_dry_run_and_form_conflict(self):
        proc = self.run_cli([QUESTION, "--dry-run", "--form", "html"])
        self.assertEqual(proc.returncode, 2)

    def test_arbitration_independent_of_form(self):
        """形态与仲裁正交：json 与 html 两种形态下仲裁内容都在。"""
        proc_json = self.run_cli([QUESTION, "--seed", "20261015", "--json"])
        payload = json.loads(proc_json.stdout)
        self.assertTrue(payload["arbitration"]["required"])
        self.assertEqual(payload["arbitration"]["table"][0],
                         "| 流派 | 结论 | 依据（脚本字段） | 权重层级 | 采纳与否 | 理由 |")
        proc_html = self.run_cli([QUESTION, "--seed", "20261015", "--form", "html"])
        self.assertIn("采纳（主判）", proc_html.stdout)


if __name__ == "__main__":
    unittest.main()
