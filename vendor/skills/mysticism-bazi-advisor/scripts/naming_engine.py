#!/usr/bin/env python3
"""候选名字生成与真实使用评估。作者：小浣熊肖恩。"""
import argparse,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vendor'))
import yaml

def load_chars():return yaml.safe_load((ROOT/'knowledge/naming-characters.yaml').read_text(encoding='utf-8'))['characters']
def gb18030_ok(text):
 try:text.encode('gb18030');return True
 except UnicodeEncodeError:return False

def load_homophone_rules():
 """谐音风险规则：知识库为唯一真源，缺失时降级为空规则集。"""
 try:
  d=yaml.safe_load((ROOT/'knowledge/homophone-rules.yaml').read_text(encoding='utf-8'))
  return d.get('blocked_syllable_sequences',[]) or []
 except Exception:
  return []

def homophone_risk(syllables):
 """按拼音音节序列匹配阻断规则。返回命中的风险项列表。

 规则示例：si-wang（死亡类联想）。仅覆盖普通话示范音节，
 不替代方言数据集——方言命中须由外部数据集核验。
 """
 hits=[]
 for item in load_homophone_rules():
  seq=item.get('sequence')
  if not seq:continue
  if syllables==seq or syllables.endswith('-'+seq) or syllables.startswith(seq+'-') or f'-{seq}-' in syllables:
   hits.append({'sequence':seq,'note':item.get('note',''),'scope':'普通话示范规则'})
 return hits

def load_optional(path):
 if not path:return None
 return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))

def _dataset_meta_ok(data,required):return isinstance(data,dict) and all(data.get(k) not in (None,'') for k in required)
def evaluate(name,meta,dialect=None,frequency=None):
 syllables='-'.join(x['pinyin'] for x in meta);tones=[x['tone'] for x in meta];risks=[]
 if len(set(tones))==1:risks.append('声调变化较少，建议人工朗读')
 if not gb18030_ok(name):risks.append('含 GB18030 不支持字符，系统录入或证件登记可能受限')
 result={'name':name,'pinyin':syllables,'tones':tones,'meanings':[x['meaning'] for x in meta],'element_hints':[x['element_hint'] for x in meta],'gb18030_compatible':gb18030_ok(name),'risks':risks,'homophone':{'status':'no_match','hits':[]},'dialect':{'status':'unverified'},'frequency':{'status':'unverified'}}
 hh=homophone_risk(syllables)
 if hh:
  result['homophone']={'status':'rule_match','hits':hh}
  for h in hh:risks.append(f"谐音风险：{h['note']}（{h['sequence']}）")
 if _dataset_meta_ok(dialect,['dataset','version','source','collected_at','regions']):
  hits={r:items.get(name) for r,items in dialect['regions'].items() if isinstance(items,dict) and name in items}
  if hits:result['dialect']={'status':'verified_by_dataset','dataset':dialect['version'],'source':dialect['source'],'collected_at':dialect['collected_at'],'hits':hits}
 if _dataset_meta_ok(frequency,['dataset','version','source','collected_at','scope','total','names']):
  total=frequency['total'];count=frequency['names'].get(name) if isinstance(frequency['names'],dict) else None
  if not isinstance(total,(int,float)) or total<=0:raise ValueError('重名数据 total 必须为正数')
  if count is not None:
   if not isinstance(count,(int,float)) or count<0 or count>total:raise ValueError('重名数据 count 非法')
   result['frequency']={'status':'verified_by_dataset','dataset':frequency['version'],'source':frequency['source'],'collected_at':frequency['collected_at'],'scope':frequency['scope'],'count':count,'total':total,'rate':count/total}
 return result

def generate(surname,elements=None,count=10,style=None,dialect=None,frequency=None):
 chars=load_chars();elements=set(elements or []);style=set(style or [])
 if elements:chars=[x for x in chars if x['element_hint'] in elements]
 if style:chars=[x for x in chars if style.intersection(x.get('style',[]))]
 names=[]
 for a in chars:
  for b in chars:
   if a['char']==b['char']:continue
   full=surname+a['char']+b['char'];names.append(evaluate(full,[a,b],dialect,frequency))
   if len(names)>=count:return {'candidates':names,'data_limits':['方言与重名率仅在提供数据集时核验','五行属性为传统字义提示，不保证改变结果']}
 return {'candidates':names,'data_limits':['候选字库规模有限','方言与重名率仅在提供数据集时核验']}

def main():
 p=argparse.ArgumentParser();p.add_argument('--surname',required=True);p.add_argument('--elements',default='');p.add_argument('--styles',default='');p.add_argument('--count',type=int,default=10);p.add_argument('--dialect-data');p.add_argument('--frequency-data');p.add_argument('--out');a=p.parse_args();out=generate(a.surname,[x for x in a.elements.split(',') if x],[x for x in a.styles.split(',') if x],max(1,min(a.count,100)),load_optional(a.dialect_data),load_optional(a.frequency_data));text=json.dumps(out,ensure_ascii=False,indent=2)
 if a.out:pathlib.Path(a.out).write_text(text+'\n',encoding='utf-8')
 else:print(text)
if __name__=='__main__':main()
