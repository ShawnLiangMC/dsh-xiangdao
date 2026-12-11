#!/usr/bin/env python3
"""统一命盘事实源契约。作者：小浣熊肖恩。

本版本不伪造历法计算：接受受支持引擎产生的 chart JSON；没有引擎时明确阻塞。
"""
import argparse,json
REQUIRED=("schema_version","engine","calculation_options","precision","pillars","rule_trace","audit_trail")

def validate_chart(chart):
    if not isinstance(chart,dict): return ["chart 必须为对象"]
    errors=[f"缺少字段: {k}" for k in REQUIRED if k not in chart]
    pillars=chart.get("pillars",{})
    for k in ("year","month","day","hour"):
        if k not in pillars: errors.append(f"pillars 缺少: {k}")
    if chart.get("precision",{}).get("level") not in {"high","medium","low","indeterminate"}:
        errors.append("precision.level 非法")
    return errors

def load_canonical(path):
    chart=json.load(open(path,encoding="utf-8")); errors=validate_chart(chart)
    if errors: raise ValueError("; ".join(errors))
    return chart

def main():
    p=argparse.ArgumentParser(); p.add_argument("--chart"); p.add_argument("--out")
    a=p.parse_args()
    if not a.chart: raise SystemExit("BLOCKED: 未配置权威排盘引擎；请提供符合 chart.schema.json 的命盘")
    chart=load_canonical(a.chart); text=json.dumps(chart,ensure_ascii=False,indent=2)
    if a.out: open(a.out,"w",encoding="utf-8").write(text+"\n")
    else: print(text)
if __name__=="__main__": main()
