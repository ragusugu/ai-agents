"""No-network checks of the proposed one-conversation global SDK budget."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'challenges/challenge7'))
import demo_conversation as demo


class ConversationDemoBudgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT/'.desk', ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.ledger = demo.Ledger(self.folder, {'offline_fixture': True})
        self.payload = {'modelId': demo.MODEL, 'messages': [], 'inferenceConfig': {'maxTokens': 1024}}

    def client(self):
        client = Mock()
        client.meta.endpoint_url = demo.ENDPOINT
        client.meta.config.retries = {'total_max_attempts': 1}
        return client

    def test_global_cap_shared_across_clients_and_methods(self):
        clients = [self.client(), self.client()]
        for client in clients: client.converse.return_value = {'usage': {'inputTokens': 1, 'outputTokens': 1}}
        guarded = [demo.CountedClient(client, self.ledger) for client in clients]
        class Events(list):
            def close(self): pass
        for client in clients:
            client.converse_stream.return_value = {'stream': Events([{'metadata': {'usage': {'inputTokens': 1, 'outputTokens': 1}}}])}
        for index in range(16):
            if index % 2:
                guarded[index % 2].converse(**self.payload)
            else:
                list(guarded[index % 2].converse_stream(**self.payload)['stream'])
        with self.assertRaisesRegex(demo.DeskError, 'budget exhausted'):
            guarded[0].converse_stream(**self.payload)
        self.assertEqual(sum(client.converse.call_count+client.converse_stream.call_count for client in clients), 16)
        self.assertEqual(len(demo.Ledger(self.folder, {'offline_fixture': True}).read()['requests']), 16)

    def test_sdk_failure_charged_before_transmission_and_prevents_replay(self):
        client = self.client()
        def fail(**_):
            self.assertEqual(len(self.ledger.read()['requests']), 1)
            raise RuntimeError('Offline failure')
        client.converse.side_effect = fail
        guarded = demo.CountedClient(client, self.ledger)
        with self.assertRaises(demo.DeskError): guarded.converse(**self.payload)
        with self.assertRaises(demo.DeskError): guarded.converse(**self.payload)
        self.assertEqual(client.converse.call_count, 1)
        self.assertEqual(self.ledger.read()['requests'][0]['state'], 'sdk_error')

    def test_wrong_route_output_cap_or_hidden_retries_rejected(self):
        for payload in [{**self.payload, 'modelId': 'wrong'},
                        {**self.payload, 'inferenceConfig': {'maxTokens': 1025}}]:
            with self.assertRaises(demo.DeskError): self.ledger.reserve(payload, 'converse')
        client = self.client(); client.meta.config.retries = {'total_max_attempts': 2}
        with self.assertRaises(demo.DeskError): demo.CountedClient(client, self.ledger)
        self.assertFalse(self.ledger.read()['requests'])

    def test_plan_only_creates_no_sdk_client_or_live_ledger(self):
        route = Mock(name='route', model=demo.MODEL, region='us-east-1')
        route.name = 'sugan'
        with patch.object(demo, 'selected_account', return_value=route), \
             patch.object(demo.model, 'make_aws_session', side_effect=AssertionError('NO PROVIDER')), \
             patch.object(demo, 'Ledger', side_effect=AssertionError('NO LIVE LEDGER')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(demo.main([]), 0)


if __name__ == '__main__': unittest.main()
