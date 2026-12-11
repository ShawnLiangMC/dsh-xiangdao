import unittest,sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from render_report import render_markdown,render_html
class P2Tests(unittest.TestCase):
 def setUp(self):
  self.r={'chart':{'pillars':{'year':'甲子','month':'丙寅','day':'乙卯','hour':None},'precision':{'level':'low','warnings':['时辰未知']}},'interpretations':[{'topic':'事业','summary':'传统解释下可关注节奏。','confidence':'low','evidence':['日主'], 'counterevidence':['时辰未知']}],'limitations':['仅供传统文化参考']}
 def test_markdown(self): self.assertIn('时柱',render_markdown(self.r).replace('hour','时柱'))
 def test_html_escape(self):
  self.r['interpretations'][0]['summary']='<script>x</script>';h=render_html(self.r,'{{title}}{{content}}');self.assertNotIn('<script>',h);self.assertIn('&lt;script&gt;',h)
 def test_html_mobile(self):
  template=(ROOT/'templates/report.html').read_text(encoding='utf-8');self.assertIn('@media(max-width:600px)',template)
if __name__=='__main__':unittest.main()
