#!/usr/bin/env python3
"""脱敏缓存键与磁盘缓存（P2-04）。作者：小浣熊肖恩。

与既有 `cache_key.py` 的分工
----------------------------
`cache_key.py` 提供 `make_key()`：按白名单抽取计算必需字段，叠加
引擎/结构版本号，产出 sha256 摘要。它只解决「键怎么算」，不负责存储。

本模块负责「存哪里、怎么存、怎么取」：
  - `sanitize()`  显式暴露脱敏白名单，便于测试断言 PII 已被剔除；
  - `CacheStore`  磁盘缓存，目录落在系统临时目录，**绝不写入技能包内**
                 （包内文件会被上传前审核判为冗余，导致包卫生检查失败）；
  - `make_key()`  直接复用既有实现，保证键口径全包唯一。

缓存目录
--------
默认 `tempfile.gettempdir() / "mysticism-bazi-advisor-cache"`。
可用环境变量 `BAZI_CACHE_DIR` 覆盖（便于测试隔离）。
目录创建为惰性，且带 `ensure_outside_package()` 自检。

用法
----
    store = CacheStore()
    key = store.key(chart_input, engine_version, schema_version)
    value = store.get_or_compute(key, lambda expensive_compute())
"""
import hashlib
import json
import os
import pathlib
import tempfile

from cache_key import ALLOWED, make_key

__all__ = [
    "ALLOWED", "CacheStore", "default_cache_dir", "make_key",
    "sanitize", "sha256_hex",
]

DEFAULT_DIRNAME = "mysticism-bazi-advisor-cache"
ENV_CACHE_DIR = "BAZI_CACHE_DIR"


def default_cache_dir():
    """缓存根目录：优先环境变量，否则系统临时目录。绝不落在技能包内。"""
    override = os.environ.get(ENV_CACHE_DIR)
    if override:
        return pathlib.Path(override).expanduser().resolve()
    return pathlib.Path(tempfile.gettempdir()) / DEFAULT_DIRNAME


def sha256_hex(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sanitize(data):
    """按白名单抽取计算必需字段，剔除姓名、地址、联系方式等 PII。

    白名单来自 `cache_key.ALLOWED`，是脱敏的唯一事实来源：
    不在名单内的字段一律丢弃，因此新增 PII 字段默认不会被写入缓存键。
    """
    return {k: data[k] for k in sorted(ALLOWED) if k in data}


class CacheStore:
    """基于文件的小型磁盘缓存。

    特性：
      - 惰性建目录，进程退出不残留句柄；
      - JSON 序列化，值需可 JSON 化（缓存的是报告与派生事实）；
      - `get_or_compute` 保证同键只计算一次；
      - 损坏的缓存文件按未命中处理并自愈，不抛异常污染主链路。
    """

    def __init__(self, root=None):
        self.root = pathlib.Path(root) if root else default_cache_dir()
        self.hits = 0
        self.misses = 0

    # -------------------------------------------------- 路径与自检
    def path_for(self, key):
        return self.root / ("%s.json" % key)

    def ensure_outside_package(self):
        """断言缓存根目录不在技能包内，防止包卫生检查失败。"""
        pkg = pathlib.Path(__file__).resolve().parents[1]
        try:
            self.root.resolve().relative_to(pkg.resolve())
        except ValueError:
            return True
        raise AssertionError("缓存目录不得位于技能包内：%s" % self.root)

    def ensure_root(self):
        self.ensure_outside_package()
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    # -------------------------------------------------- 键
    def key(self, chart_input, engine_version, schema_version):
        """生成脱敏缓存键。版本变更时键必然变化，实现自动失效。"""
        return make_key(chart_input, engine_version, schema_version)

    # -------------------------------------------------- 读写
    def get(self, key):
        """读缓存。命中返回反序列化后的值，未命中或损坏返回 None。"""
        target = self.path_for(key)
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.misses += 1
            return None
        self.hits += 1
        return payload.get("value")

    def set(self, key, value):
        """写缓存。先写临时文件再原子改名，避免半截文件。"""
        self.ensure_root()
        target = self.path_for(key)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"key": key, "value": value},
                       ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        tmp.replace(target)
        return target

    def get_or_compute(self, key, factory):
        """命中直接返回；未命中则调用 factory 计算并写回。"""
        cached = self.get(key)
        if cached is not None:
            return cached, True
        value = factory()
        self.set(key, value)
        return value, False

    # -------------------------------------------------- 维护
    def clear(self):
        """清空本缓存目录。仅清理自身 root 下的 .json 文件。"""
        removed = 0
        if not self.root.exists():
            return removed
        for item in self.root.glob("*.json"):
            try:
                item.unlink()
                removed += 1
            except OSError:
                pass
        return removed

    def stats(self):
        return {"root": str(self.root), "hits": self.hits, "misses": self.misses}