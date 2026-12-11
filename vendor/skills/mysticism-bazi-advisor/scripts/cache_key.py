#!/usr/bin/env python3
"""缓存键生成。作者：小浣熊肖恩。

v1.0.0：由 7 行骨架补全。
缓存键 = 脱敏输入哈希 + 引擎版本 + schema 版本；任一变化则键变化，实现自动失效。

与 scripts/cache_store.py 的分工
----------------------------
本模块只负责「键怎么算」：`ALLOWED` 白名单、`sanitize()` 脱敏、`make_key()` 摘要。
存储读写、缓存目录管理由 cache_store.py 负责。
`ALLOWED` 是脱敏的唯一事实来源：不在名单内的字段一律丢弃，
因此新增 PII 字段默认不会被写入缓存键。
"""
import hashlib,json

# 白名单：仅保留可复现计算所需的最小输入。
# 出生地只保留经纬度（真太阳时必需），不保留城市名与详细地址。
ALLOWED=(
 'calendar','is_leap_month','birth_datetime','time_precision','timezone',
 'birth_place_longitude','birth_place_latitude',
 'gender_for_luck_cycle','day_boundary_sect','solar_time_policy',
)

def sanitize(data):
 """按白名单抽取计算必需字段，剔除姓名、地址、联系方式等 PII。

 白名单机制意味着：未列入的字段（含将来新增的 PII 字段）默认不参与缓存键。
 """
 if not isinstance(data,dict):
  return {}
 clean={k:data[k] for k in sorted(ALLOWED) if k in data}
 bp=data.get('birth_place')
 if isinstance(bp,dict):
  # 归一化嵌套出生地为扁平经纬度，避免城市名与详细地址进入键
  if bp.get('longitude') is not None:
   clean['birth_place_longitude']=bp['longitude']
  if bp.get('latitude') is not None:
   clean['birth_place_latitude']=bp['latitude']
 return {k:v for k,v in clean.items() if v is not None}

def make_key(chart_input,engine_version=None,schema_version=None):
 """生成脱敏缓存键。相同输入与相同版本 → 相同键；版本或输入变化 → 不同键。"""
 payload={'input':sanitize(chart_input),
          'engine_version':engine_version,'schema_version':schema_version}
 blob=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'))
 return hashlib.sha256(blob.encode('utf-8')).hexdigest()

def key_parts(chart_input,engine_version=None,schema_version=None):
 """返回键的可读组成部分，便于审计与排查。"""
 return {'input':sanitize(chart_input),
        'engine_version':engine_version,'schema_version':schema_version}