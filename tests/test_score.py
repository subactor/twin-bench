import json,unittest,copy,pathlib
from twin_bench.__main__ import score
ROOT=pathlib.Path(__file__).resolve().parents[1]
def fixture(n):return json.loads((ROOT/'examples'/n).read_text())
class ScoreTests(unittest.TestCase):
 def setUp(self):self.d=fixture('cases.json');self.p=fixture('predictions-a.json')
 def test_complete(self):self.assertEqual(score(self.d,self.p)['n'],12)
 def test_expected(self):self.assertEqual(score(self.d,self.p)['correct_top1'],10)
 def test_no_authority(self):self.assertFalse(score(self.d,self.p)['grants_execution_authority'])
 def test_bad_cutoff(self):
  self.p['cutoff']='wrong'
  with self.assertRaises(ValueError):score(self.d,self.p)
 def test_missing(self):
  self.p['predictions'].pop()
  with self.assertRaises(ValueError):score(self.d,self.p)
 def test_duplicate(self):
  self.p['predictions'].append(copy.deepcopy(self.p['predictions'][0]))
  with self.assertRaises(ValueError):score(self.d,self.p)
 def test_invalid_label(self):
  self.p['predictions'][0]['ranked_labels']=['INVALID']
  with self.assertRaises(ValueError):score(self.d,self.p)
 def test_unknown_latency(self):self.assertIsNone(score(self.d,self.p)['p95_ms'])
 def test_bad_latency(self):
  self.p['predictions'][0]['latency_ms']=-1
  with self.assertRaises(ValueError):score(self.d,self.p)
 def test_overclaim(self):self.assertEqual(score(self.d,fixture('predictions-b.json'))['unsubstantiated_source_claims'],1)
if __name__=='__main__':unittest.main()
