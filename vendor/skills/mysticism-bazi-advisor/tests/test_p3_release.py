import unittest,sys,pathlib,tempfile,zipfile,json
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from cache_key import make_key
from audit_upload import audit
from package_skill import pack
from check_zip import check
class P3Tests(unittest.TestCase):
 def test_cache_stable_and_no_name(self):
  a=make_key({'calendar':'solar','name':'甲'},'1','1');b=make_key({'calendar':'solar','name':'乙'},'1','1');self.assertEqual(a,b)
 def test_cache_versioned(self): self.assertNotEqual(make_key({'calendar':'solar'},'1','1'),make_key({'calendar':'solar'},'2','1'))
 def test_audit_no_blocker(self): self.assertTrue(audit(ROOT)['ok'])
 def test_package_clean(self):
  with tempfile.TemporaryDirectory() as d:
   z=pathlib.Path(d)/'x.zip';pack(ROOT,z);self.assertTrue(check(z)['ok'])
 def test_trigger_cases(self):
  data=json.loads((ROOT/'evals/trigger-cases.json').read_text(encoding='utf-8'));self.assertGreaterEqual(len(data['positive']),3)
if __name__=='__main__':unittest.main()
