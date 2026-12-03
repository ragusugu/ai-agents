"""Finite new paid-case guard rejects before dispatch and freezes uncertainty."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from live_guard import GuardedClient,MODEL
from model import DeskError


class GuardTests(unittest.TestCase):
    def test_rejects_route_size_output_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            sdk=Mock();c=GuardedClient(sdk,d)
            base={'modelId':MODEL,'inferenceConfig':{'maxTokens':1024},'messages':[]}
            for p in [base|{'modelId':'wrong'},base|{'messages':['x'*64001]},base|{'inferenceConfig':{'maxTokens':1025}}]:
                with self.assertRaises(DeskError):c.converse(**p)
            sdk.converse.assert_not_called()
            with self.assertRaises(DeskError):GuardedClient(sdk,d)

    def test_settlement_and_unknown_freeze(self):
        with tempfile.TemporaryDirectory() as d:
            sdk=Mock();sdk.converse.side_effect=[{'usage':{'inputTokens':10,'outputTokens':5}},RuntimeError('unknown request outcome')]
            c=GuardedClient(sdk,d);p={'modelId':MODEL,'inferenceConfig':{'maxTokens':1024},'messages':[]}
            c.converse(**p)
            with self.assertRaises(RuntimeError):c.converse(**p)
            with self.assertRaises(DeskError):c.converse(**p)
            self.assertEqual(sdk.converse.call_count,2)
            rows=json.loads((Path(d)/'allowance.json').read_text())['requests']
            self.assertEqual([r['state'] for r in rows],['settled','reserved'])

    def test_expired_allowance(self):
        with tempfile.TemporaryDirectory() as d:
            sdk=Mock();c=GuardedClient(sdk,d,clock=lambda:0);c.clock=lambda:1201
            with self.assertRaises(DeskError):c.converse(modelId=MODEL,inferenceConfig={'maxTokens':1024},messages=[])
            sdk.converse.assert_not_called()


if __name__=='__main__':unittest.main()
