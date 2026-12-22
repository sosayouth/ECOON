import unittest,math,re,json
from analytics_v22 import *
from build_v22 import public_demo
class Test(unittest.TestCase):
 def test_decompose(self):
  d=decomposition({'amount':100,'quantity':10},{'amount':240,'quantity':20})
  self.assertEqual(d['total'],140);self.assertEqual(d['quantity'],110);self.assertEqual(d['rate'],30);self.assertAlmostEqual(d['unclassified'],0)
  self.assertIsNone(decomposition({'amount':None},{'amount':100}))
  self.assertEqual(decomposition({'amount':20,'quantity':0},{'amount':40,'quantity':2})['unclassified'],20)
 def test_coverage(self):
  rows=[{'year':2025,'month':1,'electric':{'amount':0,'quantity':0}},{'year':2026,'month':1,'electric':{'amount':10,'quantity':1}}]
  a=annual(rows,2026,'electric');self.assertEqual((a['matched'],a['classified'],a['missing'],a['unclassified']),(1,0,11,10))
  self.assertEqual(baseline(rows,2027,'electric')[0]['amount'],10)
  self.assertIsNone(baseline(rows,2027,'electric')[1]['amount'])
 def test_solar(self):
  self.assertEqual(solar_summary([{'date':'2026-01-01','generation':10,'self_consumed':5,'avoided_rate':100}])['avoided_cost'],500)
  self.assertIsNone(solar_summary([{'date':'2026-01-01','generation':10}])['avoided_cost'])
  with self.assertRaises(ValueError):solar_summary([{'date':'2026-01-01','generation':10,'self_consumed':20}])
 def test_public(self):
  h=public_demo();m=re.search(r'const SOURCE=(.*?), MODULES=(.*?);\n',h);s=json.loads(m.group(1));mods=json.loads(m.group(2));self.assertFalse(s['private']);self.assertEqual(len(s['monthly']),24);self.assertTrue('budget' in mods)
  self.assertFalse(bool(re.search(r'sb_publishable_[A-Za-z0-9_-]{10,}',h)));self.assertNotIn('@bwyf.or.kr',h);self.assertIn("connect-src 'none'",h)
  for module in mods.values():self.assertIn("connect-src 'none'",module)
  for k,v in demo_payload()['analysis'].items():self.assertEqual(v['change']['classified'],12);self.assertAlmostEqual(v['change']['total'],v['change']['quantity']+v['change']['rate']+v['change']['unclassified'])
if __name__=='__main__':unittest.main()
