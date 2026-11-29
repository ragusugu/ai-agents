"""No-network verification of the shared hard live-request budget."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).parent))
from live_validation import Budget,CountedClient,ENDPOINT,ROUTES
from model import DeskError


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'.desk')
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.binding={'cap':16,'cases':{'case':{'purpose':'chat'}}}
        self.payload={'modelId':ROUTES['chat']['model'],'inferenceConfig':{'maxTokens':1024},'messages':[]}

    def test_resumable_shared_cap_is_16_not_per_client(self):
        b=Budget(self.folder,self.binding)
        for _ in range(16):b.reserve(case='case',purpose='chat',payload=self.payload)
        restarted=Budget(self.folder,self.binding)
        self.assertEqual(len(restarted.read()['requests']),16)
        with self.assertRaises(DeskError):restarted.reserve(case='case',purpose='chat',payload=self.payload)

    def test_reject_output_model_and_binding_changes(self):
        b=Budget(self.folder,self.binding)
        for value in [{**self.payload,'modelId':'wrong'},{**self.payload,'inferenceConfig':{'maxTokens':1025}}]:
            with self.assertRaises(DeskError):b.reserve(case='case',purpose='chat',payload=value)
        with self.assertRaises(DeskError):Budget(self.folder,{'cap':99})
        self.assertEqual(len(b.read()['requests']),0)

    def test_sdk_failure_charged_before_call_no_retry(self):
        b=Budget(self.folder,self.binding);client=Mock()
        client.meta.endpoint_url=ENDPOINT;client.meta.config.retries={'total_max_attempts':1}
        def fail(**kwargs):
            self.assertEqual(len(b.read()['requests']),1)
            raise RuntimeError('offline fixture')
        client.converse_stream.side_effect=fail
        wrapper=CountedClient(client,b,'case','chat')
        with self.assertRaises(DeskError):wrapper.converse_stream(**self.payload)
        self.assertEqual(client.converse_stream.call_count,1)
        self.assertEqual(b.read()['requests'][0]['state'],'sdk_error')

    def test_endpoint_and_hidden_retries_rejected(self):
        client=Mock();client.meta.endpoint_url=ENDPOINT;client.meta.config.retries={'total_max_attempts':2}
        with self.assertRaises(DeskError):CountedClient(client,Budget(self.folder,self.binding),'case','chat')

    def test_supplemental_two_call_cap_does_not_reopen_original_ledger(self):
        original=Budget(self.folder,self.binding)
        for _ in range(16):original.reserve(case='case',purpose='chat',payload=self.payload)
        original_bytes=original.path.read_bytes()
        separate=Budget(self.folder/'supplemental',{'cap':2,'cases':self.binding['cases']})
        for _ in range(2):separate.reserve(case='case',purpose='chat',payload=self.payload)
        with self.assertRaises(DeskError):separate.reserve(case='case',purpose='chat',payload=self.payload)
        restarted=Budget(self.folder/'supplemental',separate.binding)
        self.assertEqual(len(restarted.read()['requests']),2)
        self.assertEqual(original.path.read_bytes(),original_bytes)
