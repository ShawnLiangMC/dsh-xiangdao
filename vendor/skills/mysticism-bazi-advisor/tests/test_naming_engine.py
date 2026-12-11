import unittest,pathlib,sys,tempfile,json
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from naming_engine import generate,gb18030_ok
class NamingTests(unittest.TestCase):
 def test_generate(self):
  r=generate('张',['水'],5);self.assertEqual(len(r['candidates']),5);self.assertTrue(all(x['frequency']['status']=='unverified' for x in r['candidates']))
 def test_encoding(self):self.assertTrue(gb18030_ok('张安宁'))
 def test_frequency_dataset(self):
  chars=None
  data={'dataset':'name-frequency','version':'v1','source':'synthetic-test','collected_at':'2026-01-01','scope':'synthetic','total':100,'names':{'张安宁':2}}
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'f.json';p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
   from naming_engine import load_optional,evaluate
   meta=[{'pinyin':'an','tone':1,'meaning':'安定','element_hint':'土'},{'pinyin':'ning','tone':2,'meaning':'安宁','element_hint':'火'}]
   self.assertEqual(evaluate('张安宁',meta,frequency=load_optional(str(p)))['frequency']['rate'],0.02)
 def test_incomplete_dataset_stays_unverified(self):
  from naming_engine import evaluate
  meta=[{'pinyin':'an','tone':1,'meaning':'安定','element_hint':'土'},{'pinyin':'ning','tone':2,'meaning':'安宁','element_hint':'火'}]
  self.assertEqual(evaluate('张安宁',meta,dialect={'regions':{'粤语':{}}})['dialect']['status'],'unverified')
 def test_invalid_frequency_rejected(self):
  from naming_engine import evaluate
  meta=[{'pinyin':'an','tone':1,'meaning':'安定','element_hint':'土'},{'pinyin':'ning','tone':2,'meaning':'安宁','element_hint':'火'}]
  bad={'dataset':'x','version':'1','source':'s','collected_at':'2026','scope':'x','total':10,'names':{'张安宁':20}}
  with self.assertRaises(ValueError):evaluate('张安宁',meta,frequency=bad)
if __name__=='__main__':unittest.main()
