"""Opt-in real PostgreSQL/HTTP/signature gateway integration; zero inference."""
from contextlib import closing
from decimal import Decimal
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch
import psycopg
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from identity import Principal, AccessError
from model import DeskError
from production.bootstrap import read_env
from production.gateway_client import GatewayClient
from production.gateway_service import create_app
from production.store import Store
from service_configuration import Settings


class GatewayHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION') != '1':
            raise unittest.SkipTest('Explicit real C15 PostgreSQL/HTTP integration gate.')
        cls.admin = read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        from dataclasses import replace
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original')
        self.addCleanup(self.temp.cleanup)
        settings = Settings.load(ROOT/'.desk/c15/gateway.env', component='gateway')
        self.store = Store(settings.database_url)
        self.addCleanup(self.store.close)
        self.p = Principal(user='gateway-user-'+uuid.uuid4().hex, tenant=str(uuid.uuid4()),
                           scopes=frozenset({'chat', 'jobs:create'}))
        self.other = Principal(user='gateway-other-'+uuid.uuid4().hex, tenant=str(uuid.uuid4()),
                               scopes=frozenset({'chat'}))
        with psycopg.connect(self.admin, autocommit=True) as c:
            for p in [self.p, self.other]:
                c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',
                          (p.tenant, p.user, list(p.scopes)))
        self.guard = patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE'))
        self.guard.start(); self.addCleanup(self.guard.stop)
        app = create_app(replace(settings, root=Path(self.temp.name)), store=self.store)
        self.app = app
        self.socket = socket.socket(); self.socket.bind(('127.0.0.1', 0))
        port = self.socket.getsockname()[1]
        self.server = uvicorn.Server(uvicorn.Config(app, log_level='error', access_log=False))
        self.thread = threading.Thread(target=lambda: self.server.run(sockets=[self.socket]), daemon=True)
        self.thread.start(); self.addCleanup(self.stop)
        deadline = time.monotonic()+10
        while not self.server.started and self.thread.is_alive() and time.monotonic() < deadline: time.sleep(.01)
        self.assertTrue(self.server.started)
        self.client_settings = replace(Settings.load(ROOT/'.desk/c15/worker.env', component='worker'),
                                       gateway_url='http://127.0.0.1:'+str(port))

    def stop(self):
        self.server.should_exit = True; self.thread.join(timeout=10); self.socket.close()
        self.assertFalse(self.thread.is_alive(), 'Owned gateway did not stop.')

    def client(self, p=None, prefix=None):
        client = GatewayClient(self.client_settings, p or self.p, prefix or 'test-'+uuid.uuid4().hex)
        self.addCleanup(client.close)
        return client

    def payload(self):
        return {'messages': [{'role': 'user', 'content': [{'text': 'Synthetic isolated greeting.'}]}],
                'inferenceConfig': {'maxTokens': 128}}

    def test_actual_native_http_signed_identity_and_scoped_cache(self):
        prefix = 'cache-'+uuid.uuid4().hex
        first = self.client(prefix=prefix).converse(**self.payload())
        second = self.client(prefix=prefix).converse(**self.payload())
        third = self.client(self.other, prefix).converse(**self.payload())
        self.assertEqual(first['desk']['mode'], 'scripted')
        self.assertFalse(first['desk']['cache_hit']); self.assertTrue(second['desk']['cache_hit'])
        self.assertFalse(third['desk']['cache_hit'])
        self.assertEqual(first['desk']['provider_requests'], 0)
        with self.store.tx(self.p) as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_usage WHERE user_id=%s', (self.p.user,)).fetchone()['n'], 1)

    def test_actual_stream_sse_returns_native_events_not_animated_text(self):
        client = self.client()
        events = list(client.converse_stream(**self.payload())['stream'])
        self.assertEqual(events[0]['messageStart']['role'], 'assistant')
        self.assertTrue(any('contentBlockDelta' in event for event in events))
        self.assertEqual(events[-1]['metadata']['desk']['provider_requests'], 0)
        self.assertEqual(events[-1]['metadata']['desk']['mode'], 'scripted')

    def test_forged_tenant_and_revoked_membership_fail_before_route(self):
        forged = Principal(user=self.p.user, tenant=self.other.tenant, scopes=self.p.scopes)
        before = self.app.state.gateway.backends['primary'].calls
        with self.assertRaises(AccessError): self.client(forged).converse(**self.payload())
        with psycopg.connect(self.admin, autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET active=false WHERE tenant_id=%s AND user_id=%s', (self.p.tenant, self.p.user))
        with self.assertRaises(AccessError): self.client().converse(**self.payload())
        self.assertEqual(self.app.state.gateway.backends['primary'].calls, before)

    def test_safe_scripted_predispatch_fallback_has_no_visible_error(self):
        self.app.state.gateway.backends['primary'].available = False
        result = self.client().converse(**self.payload())
        self.assertEqual(result['desk']['provider'], 'sugan-scripted-fallback')
        self.assertEqual(result['desk']['safe_predispatch_fallbacks'], ['sugan-scripted-primary'])
        self.assertEqual(result['desk']['provider_requests'], 0)
        self.assertEqual(self.app.state.gateway.backends['primary'].calls, 0)


if __name__ == '__main__': unittest.main()
