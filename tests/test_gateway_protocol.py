"""Gateway acceptance/caching boundaries with adversarial native event streams.

No SDK client or inference is involved. Real PostgreSQL scoping is checked by the
separate service/state integration suite, not inferred from this local ledger.
"""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import sys
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from gateway import Gateway, GatewayRequest, Route, STRONG
from identity import Principal
from model import DeskError


USAGE = {'inputTokens': 10, 'outputTokens': 2}


def events():
    return [
        {'messageStart': {'role': 'assistant'}},
        {'contentBlockDelta': {'contentBlockIndex': 0, 'delta': {'text': 'Synthetic reply.'}}},
        {'contentBlockStop': {'contentBlockIndex': 0}},
        {'messageStop': {'stopReason': 'end_turn'}},
        {'metadata': {'usage': dict(USAGE)}},
    ]


class LocalLedger:
    def __init__(self):
        self.states = {}; self.responses = {}; self.settlements = []

    def reserve(self, p, key, *args):
        identifier = str(uuid.uuid4()); self.states[identifier] = 'reserved'
        return identifier

    def settle(self, p, identifier, usage, cost, metadata=None, receipt=None):
        if self.states[identifier] != 'reserved':
            raise DeskError('Duplicate settlement.')
        self.states[identifier] = 'settled'
        self.settlements.append((dict(usage), cost))
        if receipt:
            key, fingerprint, response = receipt
            self.cache(p, key, fingerprint, response)

    def uncertain(self, p, identifier, *args, **kwargs):
        if self.states[identifier] == 'reserved':
            self.states[identifier] = 'unknown'

    def cache(self, p, key, fingerprint, response=None):
        scoped = (p.tenant, p.user, key, fingerprint)
        if response is not None:
            self.responses[scoped] = deepcopy(response)
        return deepcopy(self.responses.get(scoped))


class Stream:
    def __init__(self, rows, *, fail=False, close_failure=False):
        self.rows = rows; self.fail = fail; self.close_failure = close_failure; self.closed = 0

    def __iter__(self):
        yield from self.rows
        if self.fail:
            raise RuntimeError('Synthetic interrupted transport.')

    def close(self):
        self.closed += 1
        if self.close_failure:
            raise OSError('Synthetic cleanup error.')


class Backend:
    def __init__(self, source):
        self.source = source; self.calls = 0
        self.route = Route('local-protocol-fixture', 'bedrock', STRONG)

    def stream(self, payload):
        self.calls += 1
        return self.source

    def converse(self, payload):
        self.calls += 1
        return {'output': {'message': {'role': 'assistant', 'content': [{'text': 'Incomplete draft'}]}},
                'stopReason': 'max_tokens', 'usage': dict(USAGE)}


class GatewayProtocol(unittest.TestCase):
    def setUp(self):
        self.p = Principal(user='protocol-fixture', tenant=str(uuid.uuid4()), scopes=frozenset({'chat'}))
        self.request = GatewayRequest(request_id='request-one', payload={
            'messages': [{'role': 'user', 'content': [{'text': 'Synthetic question.'}]}],
            'inferenceConfig': {'maxTokens': 128}})

    def gateway(self, source):
        store = LocalLedger(); backend = Backend(source)
        return Gateway(store, {'strong': backend}), store, backend

    def test_incomplete_streams_are_charged_but_never_cached(self):
        for rows in [[events()[-1]], [e for e in events() if 'contentBlockStop' not in e]]:
            with self.subTest(rows=rows):
                source = Stream(rows); gateway, ledger, _ = self.gateway(source)
                with self.assertRaises(DeskError): list(gateway.stream(self.p, self.request))
                self.assertFalse(ledger.responses)
                self.assertEqual(len(ledger.settlements), 1)
                self.assertEqual(ledger.settlements[0][1], Decimal('0.000088'))
                self.assertEqual(source.closed, 1)

    def test_duplicate_metadata_never_publishes_a_validated_cache_entry(self):
        gateway, ledger, _ = self.gateway(Stream(events() + [events()[-1]]))
        with self.assertRaises(DeskError): list(gateway.stream(self.p, self.request))
        self.assertFalse(ledger.responses)
        self.assertEqual(len(ledger.settlements), 1)

    def test_valid_stream_cache_replays_zero_new_usage_without_dispatch(self):
        source = Stream(events()); gateway, ledger, backend = self.gateway(source)
        first = list(gateway.stream(self.p, self.request))
        second = list(gateway.stream(self.p, self.request))
        self.assertEqual(first[1]['contentBlockDelta'], second[1]['contentBlockDelta'])
        self.assertEqual(second[-1]['metadata']['usage']['inputTokens'], 0)
        self.assertTrue(second[-1]['metadata']['desk']['cache_hit'])
        self.assertEqual(backend.calls, 1)
        self.assertEqual(len(ledger.settlements), 1)
        self.assertEqual(source.closed, 1)

    def test_cancelled_partial_stream_keeps_unknown_hold_and_no_cache(self):
        source = Stream(events()); gateway, ledger, backend = self.gateway(source)
        stream = gateway.stream(self.p, self.request)
        next(stream); next(stream); stream.close()
        self.assertFalse(ledger.responses)
        self.assertEqual(list(ledger.states.values()), ['unknown'])
        self.assertEqual(source.closed, 1)
        self.assertEqual(backend.calls, 1)

    def test_incomplete_converse_is_charged_without_caching_draft(self):
        gateway, ledger, backend = self.gateway(Stream(events()))
        with self.assertRaises(DeskError): gateway.converse(self.p, self.request)
        self.assertEqual(backend.calls, 1)
        self.assertEqual(len(ledger.settlements), 1)
        self.assertFalse(ledger.responses)

    def test_cleanup_error_cannot_erase_complete_response_or_cause_retry(self):
        gateway, ledger, backend = self.gateway(Stream(events(), close_failure=True))
        list(gateway.stream(self.p, self.request))
        list(gateway.stream(self.p, self.request))
        self.assertEqual(backend.calls, 1)
        self.assertEqual(len(ledger.settlements), 1)


if __name__ == '__main__': unittest.main()
