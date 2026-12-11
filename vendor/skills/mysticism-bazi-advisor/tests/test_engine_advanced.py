import unittest,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from bazi_rules import STEMS,BRANCHES,ten_god,xun_void,HIDDEN
from canonical_engine import build_chart
from derive_facts import derive
from candidate_charts import generate
from luck_cycle_engine import analyze,year_ganzhi
class EngineAdvancedTests(unittest.TestCase):
 @classmethod
 def base(cls):return {'calendar':'solar','birth_datetime':'2000-01-01T12:00:00','time_precision':'minute','timezone':'Asia/Shanghai','birth_place':{'longitude':121.47},'gender_for_luck_cycle':'male','day_boundary_sect':'late_zi','solar_time_policy':'do_not_apply'}
 def test_ten_god_matrix(self):
  for a in STEMS:
   self.assertEqual(len({ten_god(a,b) for b in STEMS}),10)
 def test_xun_void_sixty(self):
  groups=[]
  for i in range(60):groups.append(xun_void(STEMS[i%10]+BRANCHES[i%12]))
  self.assertEqual(set(groups),{'戌亥','申酉','午未','辰巳','寅卯','子丑'})
 def test_hidden_all_branches(self):self.assertEqual(set(HIDDEN),set(BRANCHES))
 def test_chart_and_dayun(self):
  c=build_chart(self.base());self.assertEqual(c['pillars']['day'],'戊午');self.assertGreaterEqual(len(c['luck_cycles']),8);self.assertTrue(c['pillar_details']['month']['hidden_stems'])
 def test_derive_relations(self):
  c={'pillars':{'year':'甲子','month':'己丑','day':'戊午','hour':'癸未'}};d=derive(c);self.assertTrue(any(x['type']=='六合' for x in d['branch_relations']));self.assertEqual(d['pillars']['year']['xun_void'],'戌亥')
 def test_candidate_twelve(self):
  d=self.base();d['time_precision']='unknown';r=generate(d);self.assertEqual(r['candidate_count'],12);self.assertIn('hour',r['variable_fields'])
 def test_luck_facts(self):
  c=build_chart(self.base());r=analyze(c,2025,2027);self.assertEqual(len(r['annual_facts']),3);self.assertEqual(year_ganzhi(2026),'丙午')
if __name__=='__main__':unittest.main()
