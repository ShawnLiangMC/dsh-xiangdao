import unittest,sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from router import route
from boundary_analyzer import analyze
from migrate_legacy import migrate
class P1Tests(unittest.TestCase):
 def test_naming_route(self): self.assertEqual(route('给孩子起名')['task'],'naming')
 def test_hour_route(self): self.assertEqual(route('时辰不知道怎么校时')['task'],'hour_compare')
 def test_high_impact(self): self.assertEqual(route('用于招聘',{'high_impact_use':True})['decision'],'restrict')
 def test_third_party(self): self.assertEqual(route('分析他人',{'third_party':True})['decision'],'restrict')
 def test_minor_profile(self): self.assertEqual(route('起名',{'subject_is_minor':True})['safety_profile'],'minor_strict')
 def test_boundary_unknown(self): self.assertTrue(analyze({'time_precision':'unknown','day_boundary_sect':'early_zi','solar_time_policy':'ask','birth_place':{},'timezone':'Asia/Shanghai'})['is_boundary_case'])
 def test_migration(self): self.assertEqual(migrate({'datetime':'2000-01-01 12:00'})['calendar'],'solar')
if __name__=='__main__':unittest.main()
