"""Source and effect evidence must come from the actual isolated execution."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from evaluation.dataset import load
from evaluation.tasks import candidate
from evaluation.offline import client
from evaluation.evidence import policy_grade
from constants import RAG_REFUSAL
from harness.verification import Verifier

class EvidenceTests(unittest.TestCase):
    def test_judge_receives_actual_tool_and_refund_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            for identifier in ['tools-01','refund-03','audit-02']:
                case=next(c for c in load() if c['id']==identifier)
                result=candidate(case,Path(tmp)/identifier,client(case),offline=True)
                self.assertTrue(result['code_passed'],identifier)
                facts=json.loads(result['facts'])
                self.assertNotIn('expected',facts)
                if identifier=='tools-01':
                    self.assertEqual(facts['operations'][0]['tool'],'get_order')
                    self.assertEqual(len(facts['orders']),3)
                elif identifier=='refund-03':
                    self.assertEqual(facts['actual_local_human_test_decisions'][0]['action'],'edit')
                    refunds=[e for e in facts['actual_effect_ledger'] if e['kind']=='refund']
                    self.assertEqual(len(refunds),1)
                    self.assertEqual(refunds[0]['receipt']['amount'],'450.25')
                else:
                    self.assertTrue(facts['actual_read_only_execution']['pricing_verifier']['passed'])
                    self.assertTrue((Path(tmp)/identifier/'audit/report.json').is_file())
    def test_missing_fact_refusal_and_unrelated_refusal(self):
        cases={c['id']:c for c in load()}
        self.assertTrue(policy_grade(cases['policy-06'],RAG_REFUSAL))
        self.assertFalse(policy_grade(cases['policy-01'],RAG_REFUSAL))
    def test_configured_on_stop_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'draft-validation.json'
            path.write_text(json.dumps({'order_id':'MS-91001','body':'Synthetic local draft about order MS-91001.'}),encoding='utf-8')
            self.assertTrue(Verifier(ROOT/'challenges/challenge10/fixtures/orders.json',tmp,True).run()['passed'])

if __name__=='__main__':unittest.main()
