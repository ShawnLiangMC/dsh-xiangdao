#!/usr/bin/env python3
"""输入标准化工具。作者：小浣熊肖恩。"""
import argparse, json
from datetime import date

TASKS={"quick_chart","full_report","hour_compare","naming","wuge_only","calendar_query"}

def normalize(data):
    if not isinstance(data, dict): raise ValueError("输入必须为 JSON 对象")
    out={
      "task":data.get("task","quick_chart"),"calendar":data.get("calendar","solar"),
      "is_leap_month":bool(data.get("is_leap_month",False)),"birth_datetime":data.get("birth_datetime"),
      "time_precision":data.get("time_precision","unknown"),"timezone":data.get("timezone"),
      "birth_place":data.get("birth_place") or {},"gender_for_luck_cycle":data.get("gender_for_luck_cycle","unspecified"),
      "day_boundary_sect":data.get("day_boundary_sect","compare"),"solar_time_policy":data.get("solar_time_policy","ask"),
      "focus_topics":data.get("focus_topics") or [],"name":data.get("name"),"privacy_mode":data.get("privacy_mode","anonymous"),
      "third_party_authorized":bool(data.get("third_party_authorized",False)),"subject_is_minor":bool(data.get("subject_is_minor",False)),
      "high_impact_use":bool(data.get("high_impact_use",False)),"analysis_as_of":data.get("analysis_as_of") or date.today().isoformat()
    }
    if out["task"] not in TASKS: raise ValueError("不支持的 task")
    if out["calendar"] not in {"solar","lunar"}: raise ValueError("calendar 必须为 solar 或 lunar")
    if out["task"] not in {"naming","wuge_only"}: out["name"]=None
    warnings=[]
    if out["time_precision"]=="unknown": warnings.append("时辰未知：只允许三柱或候选分析")
    if not out["timezone"]: warnings.append("时区缺失：不得执行正式跨时区排盘")
    if out["solar_time_policy"] in {"apply","compare"} and not out["birth_place"].get("longitude"):
        warnings.append("缺经度：不得应用真太阳时")
    out["normalization_warnings"]=warnings
    return out

def main():
    p=argparse.ArgumentParser(); p.add_argument("input"); p.add_argument("--out")
    a=p.parse_args(); data=json.load(open(a.input,encoding="utf-8")); out=normalize(data)
    text=json.dumps(out,ensure_ascii=False,indent=2)
    if a.out: open(a.out,"w",encoding="utf-8").write(text+"\n")
    else: print(text)
if __name__=="__main__": main()
