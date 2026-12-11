# -*- coding: utf-8 -*-
"""路由命中日志（P2-1）的 unittest 用例。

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

import route_log  # noqa: E402
import router as rt  # noqa: E402

RUN_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}
ROUTER_CLI = str(SKILL_DIR / "scripts" / "router.py")
DIVINE_CLI = str(SKILL_DIR / "scripts" / "divine.py")


class BuildRecordTest(unittest.TestCase):
    """build_record 的字段白名单与默认值。"""

    def test_fields_exact_whitelist(self):
        """记录键集合必须与 RECORD_FIELDS 逐项相等（隐私红线）。"""
        decision = rt.route("帮我看看这次面试能不能通过")
        record = route_log.build_record("帮我看看这次面试能不能通过", decision, "router")
        self.assertEqual(set(record), set(route_log.RECORD_FIELDS))
        self.assertEqual(record["source"], "router")
        self.assertEqual(record["mode"], "auto")
        self.assertEqual(record["domain"], "single_verdict")
        self.assertEqual(record["modules"], ["gua", "liuyao"])
        self.assertEqual(record["primary"], "liuyao")
        self.assertTrue(record["arbitration_required"])
        self.assertTrue(record["receipt_visible"])
        self.assertTrue(record["ts"])

    def test_missing_fields_get_safe_defaults(self):
        """空决策不得抛异常，布尔字段回落 False。"""
        record = route_log.build_record("问句", {}, "router")
        self.assertEqual(record["mode"], "")
        self.assertEqual(record["modules"], [])
        self.assertFalse(record["arbitration_required"])
        self.assertFalse(record["speed_layer"])

    def test_unknown_source_recorded_as_is(self):
        """未知来源原样记入，不静默吞掉。"""
        record = route_log.build_record("问句", {"mode": "auto"}, "mystery")
        self.assertEqual(record["source"], "mystery")


class AppendRecordTest(unittest.TestCase):
    """append_record 的追加语义与失败安全。"""

    def setUp(self):
        self.workdir = Path(tempfile.mkdtemp(prefix="yijing-tlog-"))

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

    def test_append_two_lines(self):
        """两次追加得两行 JSONL，各含一个完整 JSON 对象。"""
        target = self.workdir / "hits.jsonl"
        first = route_log.build_record("问句一", {"mode": "auto"}, "router")
        second = route_log.build_record("问句二", {"mode": "named"}, "divine")
        self.assertTrue(route_log.append_record(target, first))
        self.assertTrue(route_log.append_record(target, second))
        lines = [ln for ln in target.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["question"], "问句一")
        self.assertEqual(json.loads(lines[1])["source"], "divine")

    def test_creates_parent_dirs(self):
        """日志路径的父目录不存在时自动创建（调用方给的路径）。"""
        target = self.workdir / "nested" / "dir" / "hits.jsonl"
        record = route_log.build_record("问句", {"mode": "auto"}, "router")
        self.assertTrue(route_log.append_record(target, record))
        self.assertTrue(target.is_file())

    def test_bad_path_returns_false_not_raise(self):
        """把普通文件当目录用：必须返回 False 且不抛异常。"""
        blocker = self.workdir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        record = route_log.build_record("问句", {"mode": "auto"}, "router")
        self.assertFalse(route_log.append_record(blocker / "child.log", record))

    def test_empty_path_returns_false(self):
        """空路径直接返回 False。"""
        record = route_log.build_record("问句", {"mode": "auto"}, "router")
        self.assertFalse(route_log.append_record("", record))


class RouterLogCliTest(unittest.TestCase):
    """router.py --log 的 CLI 行为。"""

    def setUp(self):
        self.workdir = Path(tempfile.mkdtemp(prefix="yijing-tcli-"))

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

    def run_cli(self, args, cwd=None):
        return subprocess.run([sys.executable, ROUTER_CLI] + args,
                              cwd=str(cwd or SCRIPT_DIR), capture_output=True,
                              text=True, env=RUN_ENV)

    def test_log_writes_one_line(self):
        """显式 --log 后写一行，内容与同句决策一致。"""
        target = self.workdir / "hits.jsonl"
        question = "帮我看看这次面试能不能通过"
        proc = self.run_cli([question, "--log", str(target)])
        self.assertEqual(proc.returncode, 0)
        lines = [ln for ln in target.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual(record["question"], question)
        self.assertEqual(record["domain"], "single_verdict")

    def test_default_off_no_files(self):
        """不带 --log：空 cwd 里跑完仍零落盘（默认关闭）。"""
        before = sorted(p.name for p in self.workdir.iterdir())
        proc = self.run_cli(["帮我看看这次面试能不能通过"], cwd=self.workdir)
        after = sorted(p.name for p in self.workdir.iterdir())
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(before, [])
        self.assertEqual(after, [])

    def test_log_failure_does_not_break_routing(self):
        """写失败只提示，退出码仍 0 且回执在。"""
        blocker = self.workdir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        proc = self.run_cli(["帮我看看这次面试能不能通过",
                             "--log", str(blocker / "child.log")])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("本次路由", proc.stdout)

    def test_log_without_value_is_usage_error(self):
        """--log 不带值返回用法错误 2。"""
        proc = self.run_cli(["帮我看看这次面试能不能通过", "--log"])
        self.assertEqual(proc.returncode, 2)
        proc_empty = self.run_cli(["帮我看看这次面试能不能通过", "--log", ""])
        self.assertEqual(proc_empty.returncode, 2)

    def test_divine_log_source_tag(self):
        """divine.py 的 --log 记录 source=divine。"""
        target = self.workdir / "divine.jsonl"
        proc = subprocess.run(
            [sys.executable, DIVINE_CLI, "帮我看看这次面试能不能通过",
             "--seed", "20261015", "--log", str(target)],
            cwd=str(SCRIPT_DIR), capture_output=True, text=True, env=RUN_ENV)
        self.assertEqual(proc.returncode, 0)
        lines = [ln for ln in target.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["source"], "divine")


if __name__ == "__main__":
    unittest.main()
