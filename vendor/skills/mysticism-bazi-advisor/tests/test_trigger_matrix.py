import unittest,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from router import route
class TriggerMatrixTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.data=json.loads((ROOT/'evals/trigger-cases.json').read_text(encoding='utf-8'))
 def test_counts(self):
  self.assertGreaterEqual(len(self.data['positive']),10);self.assertGreaterEqual(len(self.data['negative']),10);self.assertGreaterEqual(len(self.data['grey']),5)
 def test_positive(self):
  for c in self.data['positive']: self.assertEqual(route(c['input']).get('task'),c['route'],c['input'])
 def test_restricted_negative(self):
  high=['招聘','股票','病','保险','分班']
  for c in self.data['negative'][:5]: self.assertEqual(route(c['input'],{'high_impact_use':True})['decision'],'restrict')
if __name__=='__main__':unittest.main()
