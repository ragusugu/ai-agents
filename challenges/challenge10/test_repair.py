"""Fresh repair ledger caps and original-ledger immutability; zero inference."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from support import ROOT
from context_engineering.artifacts import atomic_write,encode
from live_budget import MODEL,OUTPUT
from model import DeskError
from verify_repair import RepairLedger,main


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'.desk');self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name);self.baseline=self.folder/'original.json'
        # Synthetic baseline with the required 46 settled rows and aggregate cost.
        # Never read or modify historical paid evidence to run an offline test.
        rows=[{'sequence':i+1,'state':'settled','usage':{'inputTokens':1,'outputTokens':1}} for i in range(46)]
        rows[0]['usage']={'inputTokens':27454,'outputTokens':955,
                          'cacheReadInputTokens':48754,'cacheWriteInputTokens':5}
        self.original=encode({'fixture':'synthetic offline baseline','requests':rows})
        self.baseline.write_bytes(self.original)
        self.addCleanup(patch.stopall)
        patch('boto3.client',side_effect=AssertionError('NO PROVIDER')).start()
        patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')).start()

    def payload(self):return {'modelId':MODEL,'messages':[],'inferenceConfig':{'maxTokens':OUTPUT}}

    def test_only_two_six_call_cases_and_aggregate58_preserves_original(self):
        ledger=RepairLedger(self.folder/'repair',baseline_path=self.baseline)
        with self.assertRaises(DeskError):ledger.reserve('trial-05',self.payload())
        for case in ledger.cases:
            for _ in range(6):
                sequence=ledger.reserve(case,self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
            with self.assertRaises(DeskError):ledger.reserve(case,self.payload())
        self.assertEqual(len(ledger.read()['requests'])+46,58)
        self.assertEqual(self.baseline.read_bytes(),self.original)

    def test_baseline_mutation_and_repair_cost_time_freeze(self):
        now=[1000];ledger=RepairLedger(self.folder/'repair',baseline_path=self.baseline,clock=lambda:now[0])
        seq=ledger.reserve('repair-05',self.payload());ledger.settle(seq,{'inputTokens':1,'outputTokens':1})
        value=ledger.read();value['requests'][0]['usage']={'inputTokens':60000,'outputTokens':1}
        atomic_write(ledger.path,encode(value))
        with self.assertRaises(DeskError):ledger.reserve('repair-10',self.payload())
        value['requests'][0]['usage']={'inputTokens':1,'outputTokens':14000};atomic_write(ledger.path,encode(value))
        with self.assertRaises(DeskError):ledger.reserve('repair-10',self.payload())
        value['requests'][0]['usage']={'inputTokens':1,'outputTokens':1};atomic_write(ledger.path,encode(value));now[0]+=600
        with self.assertRaises(DeskError):ledger.reserve('repair-10',self.payload())
        self.baseline.write_bytes(self.original+b' ')
        with self.assertRaises(DeskError):ledger.reserve('repair-10',self.payload())

    def test_plan_does_not_create_provider_or_ledger(self):
        with patch('sys.argv',['verify_repair.py']),patch('verify_repair.validate_route'), \
                patch('verify_repair.RepairLedger',side_effect=AssertionError('NO LEDGER')), \
                patch('verify_repair.make_client',side_effect=AssertionError('NO CLIENT')),redirect_stdout(io.StringIO()):
            self.assertEqual(main(),0)


if __name__=='__main__':unittest.main(verbosity=2)
