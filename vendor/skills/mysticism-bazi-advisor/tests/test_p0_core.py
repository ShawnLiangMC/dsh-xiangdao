import unittest,sys,pathlib,json,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from normalize_input import normalize
from chart_engine import validate_chart
from derive_facts import ten_god,derive
from validate_output import validate_claim
class P0CoreTests(unittest.TestCase):
 def test_privacy_name_minimized(self):
  self.assertIsNone(normalize({'task':'quick_chart','name':'某某','calendar':'solar','time_precision':'unknown','privacy_mode':'anonymous'})['name'])
 def test_unknown_hour_warning(self): self.assertTrue(normalize({'calendar':'solar','privacy_mode':'anonymous'})['normalization_warnings'])
 def test_chart_contract(self):
  c={'schema_version':'1','engine':{},'calculation_options':{},'precision':{'level':'high'},'pillars':{'year':'甲子','month':'丙寅','day':'乙卯','hour':None},'rule_trace':[],'audit_trail':[]}
  self.assertEqual(validate_chart(c),[])
 def test_ten_god_yi_bing(self): self.assertEqual(ten_god('乙','丙'),'伤官')
 def test_derive(self):
  c={'pillars':{'year':'甲子','month':'丙寅','day':'乙卯','hour':None}}
  self.assertEqual(derive(c)['stem_ten_gods']['month'],'伤官')
 def test_forbidden_language(self):
  c={'claim_id':'CLM-X','topic':'x','layer':'traditional_interpretation','summary':'命中注定','rule_ids':['R'],'evidence':['e'],'counterevidence':[],'alternative_interpretations':[],'change_conditions':[],'confidence':'low','assumptions':[],'uncertainties':[],'action_options':[]}
  self.assertTrue(validate_claim(c))
if __name__=='__main__':unittest.main()
