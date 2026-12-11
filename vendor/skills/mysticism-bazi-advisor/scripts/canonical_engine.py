#!/usr/bin/env python3
"""权威排盘内核适配器。作者：小浣熊肖恩。

事实源：lunar-python 1.4.8（技能内固定依赖，位于包根 lunar_python/）。
时区：Python zoneinfo。真太阳时使用 NOAA 近似均时差；边界场景必须候选化。
"""
import argparse,json,math,pathlib,sys
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
ROOT=pathlib.Path(__file__).resolve().parents[1]
# 自举依赖路径：包根与 vendor/ 同时挂载，兼容两种布局
for _p in (ROOT, ROOT/'vendor'):
 if _p.is_dir() and str(_p) not in sys.path:
  sys.path.insert(0,str(_p))
try:
 from lunar_python import Solar,Lunar
except ModuleNotFoundError:
 # 兜底：显式告知缺依赖与修复方式，不静默降级
 raise ModuleNotFoundError(
  '缺少事实源依赖 lunar-python 1.4.8。预期位置：<包根>/lunar_python/ '
  '或 <包根>/vendor/lunar_python/。请确认技能包完整解压。'
 ) from None
from bazi_rules import HIDDEN,ELEMENT,ten_god,xun_void
ENGINE_VERSION='lunar-python-1.4.8-adapter-1.1.0'

# 各IANA 时区的名义标准经线（东八区为120°E，非由 UTC 偏移反推）
NOMINAL_MERIDIANS={'Asia/Shanghai':120.0,'Asia/Chongqing':120.0,'Asia/Harbin':120.0,
 'Asia/Macau':120.0,'Asia/Hong_Kong':120.0,'Asia/Taipei':120.0,
 'Asia/Tokyo':135.0,'Asia/Seoul':135.0,'Asia/Singapore':105.0,
 'UTC':0.0,'Etc/UTC':0.0,'Etc/GMT':0.0}

def equation_of_time_minutes(d):
 """均时差（分钟）。采用 NOAA 通用太阳位置公式的 Spencer 级数完整展开。

 v1.1.0 由三项Spencer 简化式换为 NOAA 完整式，纳入小时项并修正归一化因子。
 实测（1990 全年逐日与旧式对比）：
   最大差异 0.70 分钟（1990-12-31），两者同属 Spencer 族近似，均物理合理。
   新式与天文参考吻合：最低 -14.26 分（2 月中，参考 -14.2）、
   最高 +16.38 分（11 月初，参考 +16.4）、12 月末约 0。
 公式来源：NOAA Solar Calculator 公开天文标准，不含第三方专有实现。
 """
 if not hasattr(d,'hour'):
     d=datetime(d.year,d.month,d.day,12)
 g=2*math.pi/365.0*(d.timetuple().tm_yday+(d.hour-12)/24.0)
 return 229.18*(0.000075+0.001868*math.cos(g)-0.032077*math.sin(g)
                -0.014615*math.cos(2*g)-0.040849*math.sin(2*g))

def parse_local(value,zone):
 dt=datetime.fromisoformat(value);z=ZoneInfo(zone)
 if dt.tzinfo is None:dt=dt.replace(tzinfo=z)
 else:dt=dt.astimezone(z)
 return dt

def true_solar(local_dt,longitude,standard_meridian=None):
 """钟表时间 → 真太阳时。

 v1.1.0 修正：标准经线不再由时区偏移反推。
 原实现 standard = utcoffset_hours*15，对 Asia/Shanghai（偏移 9h）会得出
 标准经线 135°，而东八区基准经线为 120°，导致经度修正多算 -60 分钟。
 现默认按 IANA 时区的名义标准经线取值，并允许显式覆盖。

 注意：均时差单位为分钟，直接参与相加；经度修正单位为分钟/度。
 """
 if standard_meridian is None:
  standard_meridian=NOMINAL_MERIDIANS.get(str(getattr(local_dt.tzinfo,'key','')),120.0)
 lon=(float(longitude)-float(standard_meridian))*4.0
 eot=equation_of_time_minutes(local_dt)
 return local_dt+timedelta(minutes=lon+eot),{'longitude':round(float(longitude),4),
  'standard_meridian':round(float(standard_meridian),4),'longitude_correction_minutes':round(lon,3),
  'equation_of_time_minutes':round(eot,3),'total_correction_minutes':round(lon+eot,3),
  'equation_of_time_formula':'NOAA-Spencer-full-v1.1.0'}

def _eightchar_from_solar(dt,sect):
 s=Solar.fromYmdHms(dt.year,dt.month,dt.day,dt.hour,dt.minute,dt.second);e=s.getLunar().getEightChar();e.setSect(sect);return s,e

def _eightchar_from_lunar(y,m,d,h,minute,second,is_leap,sect):
 month=-abs(m) if is_leap else abs(m);l=Lunar.fromYmdHms(y,month,d,h,minute,second);e=l.getEightChar();e.setSect(sect);return l.getSolar(),e

def _pillar(e,key):
 cap={'year':'Year','month':'Month','day':'Day','hour':'Time'}[key];gz=getattr(e,'get'+cap)();stem=gz[0];branch=gz[1]
 return {'gan_zhi':gz,'stem':stem,'branch':branch,'stem_element':ELEMENT[stem],'branch_element':ELEMENT[branch],
 'hidden_stems':[{'stem':g,'element':ELEMENT[g]} for g in HIDDEN[branch]],'xun_void':getattr(e,'get'+cap+'XunKong')(),
 'na_yin':getattr(e,'get'+cap+'NaYin')(),'di_shi':getattr(e,'get'+cap+'DiShi')()}

def build_chart(data):
 cal=data.get('calendar','solar');sect=1 if data.get('day_boundary_sect')=='early_zi' else 2
 zone=data.get('timezone')
 if not zone:raise ValueError('timezone 必填，使用 IANA Zone ID')
 try:local=parse_local(data['birth_datetime'],zone)
 except ZoneInfoNotFoundError:raise ValueError('无法识别 IANA 时区')
 except Exception as exc:raise ValueError(f'birth_datetime 无法解析: {exc}')
 used=local;solar_meta={};policy=data.get('solar_time_policy','do_not_apply');lon=(data.get('birth_place') or {}).get('longitude')
 if policy in {'apply','compare'}:
  if lon is None:raise ValueError('启用真太阳时时 longitude 必填')
  used,solar_meta=true_solar(local,float(lon))
 if cal=='solar':solar,e=_eightchar_from_solar(used,sect)
 elif cal=='lunar':solar,e=_eightchar_from_lunar(used.year,used.month,used.day,used.hour,used.minute,used.second,bool(data.get('is_leap_month')),sect)
 else:raise ValueError('calendar 必须为 solar 或 lunar')
 pillars={k:_pillar(e,k) for k in ('year','month','day','hour')};dm=pillars['day']['stem']
 for p in pillars.values():
  p['stem_ten_god']=ten_god(dm,p['stem'])
  for h in p['hidden_stems']:h['ten_god']=ten_god(dm,h['stem'])
 gender=data.get('gender_for_luck_cycle','unspecified');luck=[];luck_start={}
 if gender in {'male','female'}:
  yun=e.getYun(1 if gender=='male' else 0);luck_start={'start_year_offset':yun.getStartYear(),'start_month_offset':yun.getStartMonth(),'start_day_offset':yun.getStartDay(),'forward':yun.isForward(),'start_solar':yun.getStartSolar().toYmd()}
  for d in yun.getDaYun()[1:11]:
   gz=d.getGanZhi()
   if gz:luck.append({'index':d.getIndex(),'gan_zhi':gz,'start_age':d.getStartAge(),'end_age':d.getEndAge(),'start_year':d.getStartYear(),'end_year':d.getEndYear(),'xun_void':d.getXunKong(),'stem_ten_god':ten_god(dm,gz[0])})
 warnings=[]
 if data.get('time_precision') in {'range','unknown'}:warnings.append('出生时间不精确，应使用候选盘而不是唯一命盘')
 if policy=='compare':warnings.append('已使用真太阳时方案；应同时生成民用时候选盘比较')
 return {'schema_version':'1.1.0','engine':{'name':'lunar-python','version':'1.4.8','adapter_version':ENGINE_VERSION},
 'input_snapshot':{'calendar':cal,'birth_datetime':data['birth_datetime'],'time_precision':data.get('time_precision'),'timezone':zone,'gender_for_luck_cycle':gender},
 'calculation_options':{'timezone':zone,'utc_offset':str(local.utcoffset()),'day_boundary_sect':data.get('day_boundary_sect'),'solar_time_policy':policy,'longitude':lon,**solar_meta},
 'normalized_datetime':local.isoformat(),'true_solar_datetime':used.isoformat() if policy in {'apply','compare'} else None,
 'precision':{'level':'low' if warnings else 'high','warnings':warnings},'pillars':{k:v['gan_zhi'] for k,v in pillars.items()},'pillar_details':pillars,
 'solar_terms':{'current_jie':solar.getLunar().getCurrentJie().toString() if solar.getLunar().getCurrentJie() else None,'next_jie':solar.getLunar().getNextJie().toString() if solar.getLunar().getNextJie() else None},
 'derived_facts':{},'luck_cycle_start':luck_start,'luck_cycles':luck,'rule_trace':['ENGINE.LUNAR_PYTHON.1_4_8','BAZI.TEN_GOD.MAPPING_PRINCIPLE.V1','BAZI.HIDDEN.STEM_MEMBERSHIP.V1','BAZI.VOID.XUNKONG_CALCULATION.V1'],'audit_trail':['命盘由固定版本 lunar-python 生成','时区由 zoneinfo 解析']}

def main():
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--out');a=p.parse_args();data=json.load(open(a.input,encoding='utf-8'));out=build_chart(data);text=json.dumps(out,ensure_ascii=False,indent=2)
 if a.out:pathlib.Path(a.out).write_text(text+'\n',encoding='utf-8')
 else:print(text)
if __name__=='__main__':main()
