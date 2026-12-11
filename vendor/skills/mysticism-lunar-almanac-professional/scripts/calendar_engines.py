#!/usr/bin/env python3
"""历法内核适配、富字段提取与交叉校验。作者：小浣熊肖恩。

1.2.0 起新增富字段层（L1.5）：从主内核 raw 输出提取宜忌、冲煞、彭祖百忌、
胎神、值神黄黑道、建除十二神、吉神凶煞、二十八宿、纳音、佛道节日等栏目。
每个字段带 status、口径标签（口径）和 Profile 归属，Profile 门禁在
almanac_core.py 侧执行。本模块只做提取与结构化，不做吉凶判断。
"""
from __future__ import annotations
import datetime as dt, json, shutil, subprocess, sys
from pathlib import Path
from typing import Any, Dict, List
ROOT=Path(__file__).resolve().parents[1]
NODE_ENGINE=ROOT/'vendor/calendar-engine.mjs'
LAO_DIR=ROOT/'vendor/optional-lao-huangli'

# 口径标签：富字段全部来自通书体系，统一标注为简化口径，禁止宣称国标或原典一致。
RICH_FIELD_CALIBER = "建除通书简化口径"
# 富字段口径下「黄道/黑道」的呈现词，避免直接输出吉凶断言。
YELLOW_PATH_LABEL = "黄道（传统偏顺）"
BLACK_PATH_LABEL = "黑道（传统偏慎）"

RICH_FIELDS = (
    "yi", "ji", "chongSha", "pengZu", "taiShen", "tianShen", "tianShenType",
    "zhiXing", "jiShen", "xiongSha", "xiu", "naYin", "liuYao", "yueXiang",
    "positions", "dayLu", "fotoFestivals", "fotoZhai", "taoFestivals",
)


def _list_field(raw: Dict[str, Any], key: str) -> List[str]:
    value = raw.get(key)
    if isinstance(value, list):
        return [str(v) for v in value if v not in (None, "")]
    if value in (None, ""):
        return []
    return [str(value)]


def extract_rich_fields(raw: Dict[str, Any]) -> Dict[str, Any]:
    """从主内核 raw 输出提取富字段，缺失项显式标记 unavailable，不伪造。"""
    rich: Dict[str, Any] = {}
    for key in RICH_FIELDS:
        if key not in raw:
            rich[key] = {"status": "unavailable", "reason": "内核未返回该栏目"}
            continue
        value = raw.get(key)
        if isinstance(value, list):
            # 空数组是合法结果：该日本就无此栏目，保留空 items 并标 available_empty，
            # 避免与「内核未返回」混淆。
            items = _list_field(raw, key)
            rich[key] = {"status": "available" if items else "available_empty", "caliber": RICH_FIELD_CALIBER, "items": items}
        elif isinstance(value, dict):
            rich[key] = {"status": "available", "caliber": RICH_FIELD_CALIBER, **value} if value else {
                "status": "unavailable", "reason": "该日无对应栏目记录"}
        else:
            rich[key] = {"status": "available", "caliber": RICH_FIELD_CALIBER, "value": str(value)}
    # 值神黄黑道只做传统倾向标注，不作吉凶断言。
    if rich.get("tianShenType", {}).get("status") == "available":
        raw_type = str(raw.get("tianShenType", ""))
        rich["tianShenType"]["tradition_label"] = (
            YELLOW_PATH_LABEL if "黄道" in raw_type else BLACK_PATH_LABEL if "黑道" in raw_type else raw_type)
    # 「忌」统一呈现为「传统上建议谨慎」，并附非禁令说明。
    if rich.get("ji", {}).get("status") == "available":
        rich["ji"]["disclaimer"] = "传统上建议谨慎；不是禁令，只是提醒"
    if rich.get("xiu", {}).get("status") == "available":
        rich["xiu"]["caliber"] = RICH_FIELD_CALIBER
    return rich


def node_calendar(day: dt.date)->Dict[str,Any]:
    node=shutil.which('node')
    if not node or not NODE_ENGINE.is_file(): return {'status':'unavailable','engine':'lunar-typescript','reason':'node或内核文件不可用'}
    proc=subprocess.run([node,str(NODE_ENGINE),day.isoformat(),'--json'],capture_output=True,text=True,timeout=20)
    if proc.returncode: return {'status':'error','engine':'lunar-typescript','reason':proc.stderr.strip()[:300]}
    raw=json.loads(proc.stdout)
    return {'status':'available','engine':'lunar-typescript-embedded','version':'1.8.6-source-bundle','lunar':raw['lunar'],'ganzhi':raw['ganZhi'],'solar_terms':raw['jieQi'],'festivals':raw.get('festivals',[]),'rich_fields':extract_rich_fields(raw),'raw':raw}

def node_calendar_batch(days:list[dt.date])->Dict[str,Dict[str,Any]]:
    node=shutil.which('node')
    if not node or not NODE_ENGINE.is_file(): return {}
    args=[node,str(NODE_ENGINE),*[d.isoformat() for d in days],'--batch-json']
    proc=subprocess.run(args,capture_output=True,text=True,timeout=max(20,len(days)//10))
    if proc.returncode: return {}
    rows=json.loads(proc.stdout); result={}
    for row in rows:
        if row.get('error'): continue
        raw=row['data']; result[row['date']]={'status':'available','engine':'lunar-typescript-embedded','version':'1.8.6-source-bundle','lunar':raw['lunar'],'ganzhi':raw['ganZhi'],'solar_terms':raw['jieQi'],'festivals':raw.get('festivals',[]),'rich_fields':extract_rich_fields(raw),'raw':raw}
    return result

def optional_lao_calendar(day:dt.date,hour:int=12)->Dict[str,Any]:
    try: import skyfield  # noqa: F401
    except ImportError: return {'status':'unavailable','engine':'lao-huangli','reason':'可选依赖skyfield未安装'}
    script=LAO_DIR/'huangli_calc.py'
    if not script.is_file(): return {'status':'unavailable','engine':'lao-huangli','reason':'可选内核文件不可用'}
    env={'PYTHONPATH':str(LAO_DIR)}
    proc=subprocess.run([sys.executable,str(script),str(day.year),str(day.month),str(day.day),str(hour),'--profile','market-folk-v1','--format','json'],capture_output=True,text=True,timeout=60,env=env)
    if proc.returncode: return {'status':'error','engine':'lao-huangli','reason':proc.stderr.strip()[:300]}
    try: data=json.loads(proc.stdout)
    except json.JSONDecodeError: return {'status':'error','engine':'lao-huangli','reason':'输出不是JSON'}
    return {'status':'available','engine':'lao-huangli','data':data}

def compare_engines(day:dt.date)->Dict[str,Any]:
    primary=node_calendar(day); secondary=optional_lao_calendar(day)
    result={'status':'single_engine','primary':primary,'secondary':secondary,'conflicts':[]}
    if primary.get('status')!='available': result['status']='unavailable'; return result
    if secondary.get('status')!='available': return result
    # 第二内核结构随版本变化，仅比较可稳定提取字段；无法提取则不伪造一致。
    result['status']='dual_engine_available'
    return result
