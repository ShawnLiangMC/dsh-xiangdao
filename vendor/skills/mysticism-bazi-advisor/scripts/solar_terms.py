#!/usr/bin/env python3
"""独立太阳黄经与节气时刻近似计算。作者：小浣熊肖恩。

算法参考 Jean Meeus 常用太阳视黄经公式；目标精度用于 15 分钟级黄金基准。
"""
import math
from datetime import datetime,timedelta,timezone

def julian_day(dt):
 u=dt.astimezone(timezone.utc);y,m=u.year,u.month;d=u.day+(u.hour+(u.minute+u.second/60)/60)/24
 if m<=2:y-=1;m+=12
 a=y//100;b=2-a+a//4
 return int(365.25*(y+4716))+int(30.6001*(m+1))+d+b-1524.5

def sun_longitude(jd):
 t=(jd-2451545.0)/36525;L=(280.46646+36000.76983*t+0.0003032*t*t)%360;M=math.radians((357.52911+35999.05029*t-0.0001537*t*t)%360)
 c=(1.914602-0.004817*t-0.000014*t*t)*math.sin(M)+(0.019993-0.000101*t)*math.sin(2*M)+0.000289*math.sin(3*M)
 omega=math.radians(125.04-1934.136*t)
 return (L+c-0.00569-0.00478*math.sin(omega))%360

def angular_diff(target,current):return (target-current+180)%360-180

def find_term(year,target,guess_month,guess_day):
 dt=datetime(year,guess_month,guess_day,12,tzinfo=timezone.utc)
 for _ in range(20):
  diff=angular_diff(target,sun_longitude(julian_day(dt)));delta=diff/(360/365.2422);dt+=timedelta(days=delta)
  if abs(delta)<1e-7:break
 return dt

TERM_INFO={'立春':(315,2,4),'惊蛰':(345,3,5),'白露':(165,9,7),'冬至':(270,12,21)}
def term_time(year,name,tz_hours=8):
 target,m,d=TERM_INFO[name];return find_term(year,target,m,d).astimezone(timezone(timedelta(hours=tz_hours)))
