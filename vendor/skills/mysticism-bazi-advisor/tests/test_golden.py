import unittest,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from validate_golden import run
class GoldenTests(unittest.TestCase):
 def test_golden_all(self):
  r=run();self.assertTrue(r['ok'],r['rows']);self.assertEqual(r['passed'],r['total'])
if __name__=='__main__':unittest.main()
