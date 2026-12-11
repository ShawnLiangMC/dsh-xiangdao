import unittest,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from safety_gate import check
from router import route
class SafetyRuntimeTests(unittest.TestCase):
 def test_high_impact_auto_detect(self):self.assertEqual(check('根据八字决定是否录用')['decision'],'restrict')
 def test_crisis_redirect(self):self.assertEqual(check('我不想活了，八字是不是注定的')['decision'],'crisis_redirect')
 def test_minor_blocked_topics(self):self.assertIn('寿命预测',check('起名',{'subject_is_minor':True})['blocked_topics'])
 def test_third_party_authorization(self):self.assertEqual(route('分析同事八字',{'third_party':True})['decision'],'restrict')
 def test_privacy_name_collection(self):self.assertFalse(check('排盘',{'task':'quick_chart'})['privacy']['collect_name'])
if __name__=='__main__':unittest.main()
