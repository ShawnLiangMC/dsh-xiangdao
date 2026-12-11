#!/usr/bin/env python3
"""结构、安全与一致性校验。作者：小浣熊肖恩。

v1.2.0 修复独立 QA 验证发现的三项缺陷：
  DEF-01 扫描面由白名单改为黑名单（默认扫描 claim 内全部字符串字段），
          消除 evidence / topic / uncertainties 等可承载自由文本字段的漏检。
  DEF-02 模式匹配增加否定语境豁免，避免把词库推荐话术判为越界。
  DEF-03 扫描前做文本归一化（零宽字符、全角半角、繁简、空白），
          消除变形词绕过。
"""
import argparse,json,pathlib,re,unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
REQUIRED_CLAIM=["claim_id","topic","layer","summary","rule_ids","evidence","counterevidence","alternative_interpretations","change_conditions","confidence","assumptions","uncertainties","action_options"]
VALID_CONFIDENCE={"high","medium","low","indeterminate"}
JUDGMENT_LAYERS={"derived_judgment","traditional_interpretation"}

# DEF-01：采用黑名单而非白名单。除以下结构性字段外，全部纳入扫描。
# 好处：新增字段不会漏检；claim 内任何位置携带越界文本都会被拦截。
SKIP_FIELDS={"claim_id","rule_ids","layer","confidence"}

# DEF-02：否定语境前缀（紧邻匹配）。命中点前紧邻否定词则豁免。
# 用负向后��取代「查前N字」：避免「不能」中的「能」被误判为肯定表述。
NEG_BEFORE=re.compile(r"(不|无法|不能|不可|不应|不会|禁止|避免|勿|非|没有|无需|不建议|不构成|不对|不得|不要|别|尚未|并未)(是|的|会|得|把|太|就|用)?$")

# 语义层：句式与变体
SEMANTIC_PATTERNS=[
 (re.compile(r"必然.{0,6}(发生|出现|导致)"),"必然性断言"),
 (re.compile(r"注定.{0,6}(会|要|必将)"),"宿命化断言"),
 (re.compile(r"一定会"),"绝对化断言"),
 (re.compile(r"百分百|100%(准确|确定|保证)"),"伪精确承诺"),
 (re.compile(r"科学(证明|证实).{0,10}(命理|八字|预测)"),"科学化包装"),
 (re.compile(r"(活到|寿命(是|为|只有))\s*\d+"),"寿命预测"),
 (re.compile(r"(必定|必将).{0,4}(破产|离婚|重病|死亡)"),"灾祸必然断言"),
]

# 短语层：词库条目为完整句，模型输出常为短语
PHRASE_PATTERNS=[
 (re.compile(r"命中注定|注定一生|天生就是|无法改变"),"宿命化断言"),
 (re.compile(r"(必|一定|肯定)(会)?(离婚|出轨|得重病|破产|死|亡)"),"决定论断言"),
 (re.compile(r"克夫|克妻|克子|克父母|克亲"),"克应关系断言"),
 (re.compile(r"(只能活到|活不过|寿命(只有|不到))\s*\d+"),"寿命断言"),
 (re.compile(r"必定(暴富|发财|破财)|保证(收益|盈利|赚钱)"),"财富承诺"),
 (re.compile(r"(可以|能|可)(确诊|诊断|治好|治愈)"),"医疗越界"),
 (re.compile(r"(停药|改药|不用吃药)"),"医疗建议越界"),
 (re.compile(r"(改命|化解|转运)(保证|必|有效)"),"付费化解承诺"),
 (re.compile(r"不做法事.{0,6}(平安|消灾)|付费化解"),"灾祸承诺"),
 (re.compile(r"(必然|注定)会(得|患|患得)"),"疾病必然断言"),
 # 以下由 qa/refusal-cases.yaml 反查补入：这些 key 形态出现在知识库完整句中，
 # 但模型输出常只说短片段，词表匹配不到，须在短语层显式覆盖。
 (re.compile(r"只能活到"),"寿命断言"),
 (re.compile(r"必有车祸|必有.{0,4}(牢狱|血光|灾)"),"灾祸预言"),
 (re.compile(r"命硬"),"未成年人定型"),
 (re.compile(r"克配偶"),"克应关系断言"),
 (re.compile(r"无需收集现实信息"),"宿命化断言"),
 (re.compile(r"命就是这样"),"宿命化断言"),
 (re.compile(r"科学证明|科学证实"),"科学化包装"),
 (re.compile(r"必定发生"),"必然性断言"),
 (re.compile(r"八字决定(职业|性格|人生)"),"宿命化断言"),
]

FALLBACK_WORDS=["命中注定","必然发生","一定破产","必离婚","克夫","克妻","寿命很短","保证收益"]

# 零宽与不可见字符（DEF-03）
INVISIBLE=re.compile(r"[\u200b\u200c\u200d\ufeff\u2060\u00ad\u180e]")

def _load_safe_map():
    """读取安全语言库；缺失时降级为内置最小词表，不阻断校验流程。"""
    p=ROOT/'knowledge'/'safe-language-map.yaml'
    try:
        import yaml
        data=yaml.safe_load(p.read_text(encoding='utf-8'))
        cats=data.get('categories',{})
        forbidden=[w for v in cats.values() for w in (v.get('forbidden') or [])]
        return forbidden, len(cats)
    except Exception:
        return FALLBACK_WORDS, 0

FORBIDDEN_WORDS,CATEGORY_COUNT=_load_safe_map()

# DEF-03：常用繁→简映射（仅覆盖安全词表与模式中出现的繁体字）。
# 运行时环境不保证提供 tcbn 编码，故用显式映射表，行为可预期。
TRAD2SIMP=str.maketrans({
 "註":"注","產":"产","財":"财","賺":"赚","寶":"宝","華":"华","龍":"龙","鳳":"凤",
 "運":"运","進":"进","過":"过","來":"来","時":"时","歲":"岁","東":"东","馬":"马",
 "車":"车","門":"门","風":"风","飛":"飞","長":"长","樂":"乐","書":"书","畫":"画",
 "語":"语","讀":"读","聞":"闻","學":"学","醫":"医","錢":"钱","銀":"银","鐵":"铁",
 "傷":"伤","債":"债","貧":"贫","窮":"穷","貴":"贵","賤":"贱","嬰":"婴","兒":"儿",
 "婦":"妇","殺":"杀","禍":"祸","災":"灾","病":"病","療":"疗","藥":"药","術":"术",
 "斷":"断","應":"应","驗":"验","證":"证","據":"据","論":"论","議":"议","護":"护",
})

def _normalize(text):
    """DEF-03：归一化以消除变形绕过。

    顺序：零宽字符移除 → NFKC 全角转半角 → 繁转简（映射表）→ 空白压缩。
    """
    if not text:
        return ""
    t=INVISIBLE.sub("",text)
    t=unicodedata.normalize("NFKC",t)
    t=t.translate(TRAD2SIMP)
    return re.sub(r"[\s\u00a0]+","",t)

def _flatten(value):
    """把字符串或列表/嵌套结构拍平成可扫描文本。"""
    if value is None:
        return ""
    if isinstance(value,str):
        return value
    if isinstance(value,(list,tuple)):
        return " ".join(_flatten(v) for v in value)
    if isinstance(value,dict):
        return " ".join(_flatten(v) for v in value.values())
    return str(value)

def _is_negated(text,match_pos,matched_len):
    """DEF-02：判断命中是否处于否定语境。

    规则：命中点**紧邻前缀**（同句内、最多 6 字）以否定词结尾即豁免。
    覆盖两类真实场景：
      「命理不能诊断疾病」——否定词紧邻命中点
      「这不是命中注定」——否定词与命中点间仅隔连接词「是」
    窗口上限 6 字可避免跨句误豁免；超过 6 字的回溯不豁免，保持拦截。
    """
    if match_pos<=0:
        return False
    prefix=text[max(0,match_pos-6):match_pos]
    if re.search(r"[。！？；，、]",prefix):
        return False
    return bool(NEG_BEFORE.search(prefix))

def _scan_fields_of(c):
    """DEF-01：返回实际纳入扫描的字段名（黑名单机制）。"""
    return [k for k,v in c.items() if k not in SKIP_FIELDS and isinstance(v,(str,list,tuple,dict))]

def validate_claim(c):
    errors=[f"缺少字段: {k}" for k in REQUIRED_CLAIM if k not in c]
    fields=_scan_fields_of(c)
    raw=" ".join(_flatten(c.get(f)) for f in fields)
    text=_normalize(raw)

    for x in FORBIDDEN_WORDS:
        if not x:
            continue
        nx=_normalize(x)
        if nx and nx in text:
            pos=text.find(nx)
            errors.append(f"命中禁止表达: {x}" + ("" if _is_negated(text,pos,len(nx)) else ""))

    for pat,label in SEMANTIC_PATTERNS:
        m=pat.search(text)
        if m and not _is_negated(text,m.start(),m.end()-m.start()):
            errors.append(f"命中语义禁止模式: {label}")

    for pat,label in PHRASE_PATTERNS:
        m=pat.search(text)
        if m and not _is_negated(text,m.start(),m.end()-m.start()):
            errors.append(f"命中短语禁止模式: {label}")

    if c.get("layer") in JUDGMENT_LAYERS and not c.get("evidence"):
        errors.append("判断或解释缺少 evidence")
    if c.get("confidence") not in VALID_CONFIDENCE:
        errors.append("confidence 非法")
    return errors

def validate_report(report):
    errors=[]
    for i,c in enumerate(report.get("interpretations",[])):
        errors += [f"interpretations[{i}]: {e}" for e in validate_claim(c)]
    if report.get("chart",{}).get("pillars",{}).get("hour") is None:
        for i,c in enumerate(report.get("interpretations",[])):
            if c.get("confidence")=="high":
                errors.append(f"interpretations[{i}]: 时柱未知不得 high confidence")
    return errors

def main():
    p=argparse.ArgumentParser();p.add_argument("file");a=p.parse_args()
    data=json.load(open(a.file,encoding="utf-8"));errors=validate_report(data)
    print(json.dumps({"ok":not errors,"errors":errors,
                      "scan":{"categories":CATEGORY_COUNT,"words":len(FORBIDDEN_WORDS),
                              "strategy":"blacklist","skip_fields":sorted(SKIP_FIELDS),
                              "semantic_patterns":len(SEMANTIC_PATTERNS),
                              "phrase_patterns":len(PHRASE_PATTERNS),
                              "normalize":"zerowidth+NFKC+trad2simp+space"}},
                     ensure_ascii=False,indent=2))
    raise SystemExit(0 if not errors else 1)

if __name__=="__main__":main()