"""Managed sample enforces TLS destinations, role isolation and bounded pools."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch,MagicMock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT/'ops'))
import managed_prepare as managed
import preflight
from service_configuration import Settings
from production.store import Store
from model import DeskError

class ManagedDeployment(unittest.TestCase):
    def test_passwords_are_url_encoded_and_tls_destinations_pinned(self):
        from urllib.parse import urlsplit,parse_qs,unquote
        secret='synthetic/:?@%#=password-with-enough-length'
        dsn=urlsplit(managed.database_url('api',secret))
        self.assertEqual(unquote(dsn.password),secret);self.assertEqual(dsn.hostname,managed.PG_HOST)
        self.assertEqual(parse_qs(dsn.query)['sslmode'],['verify-full'])
        cache=urlsplit(managed.cache_url(secret));self.assertEqual(unquote(cache.password),secret)
        self.assertEqual(cache.scheme,'rediss');self.assertEqual(cache.port,10000)
        self.assertEqual(parse_qs(cache.query)['ssl_check_hostname'],['true'])
        for role in ('postgres','other','api@evil'):
            with self.assertRaises(ValueError):managed.database_url(role,secret)

    def test_secret_cannot_redirect_to_an_unreviewed_database(self):
        with patch.object(managed.PRIVATE.__class__,'mkdir') as mkdir:
            with self.assertRaises(ValueError):managed.prepare({'data_profile':'managed-sample','postgres_host':'attacker.example','redis_host':managed.REDIS_HOST},None)
            mkdir.assert_not_called()

    def test_pool_bounds_are_enforced_before_connection_and_worker_cap_is_used(self):
        for size in (0,-1,21,True):
            with patch('production.store.ConnectionPool') as pool:
                with self.assertRaises(ValueError):Store('synthetic',max_size=size)
                pool.assert_not_called()
        with patch('production.store.ConnectionPool',side_effect=[MagicMock(),MagicMock()]) as pool:
            store=Store('main',worker_dsn='worker',max_size=2,worker_max_size=1)
            self.assertEqual([call.kwargs['max_size'] for call in pool.call_args_list],[2,1]);store.close()

    def fixture(self,directory,*,dsn_change=None,cache_change=None,pool='2'):
        public={'subscription':preflight.SUBSCRIPTION,'resource_group':preflight.GROUP,'location':'eastus',
            'public_host':managed.HOST,'image':'sha256:'+'a'*64,'postgres_image':'sha256:'+'b'*64,
            'redis_image':'sha256:'+'c'*64,'caddy_image':'sha256:'+'d'*64,'state_root':'/srv/sugan-desk/state',
            'secrets_root':'/srv/sugan-desk/state/secrets-managed','foundry_endpoint':'https://sugan-desk-ai.services.ai.azure.com/openai/v1',
            'foundry_deployment':'sugan-kimi-k31','data_profile':'managed-sample'}
        root=Path(directory);secret='synthetic-secret-value-for-local-tests'
        for name in ('internal-signing.pem','internal-public.pem','mcp-review.json','admin.env','database-roles.json'):(root/name).write_text('synthetic')
        for role in ('api','worker1','worker2','gateway','mcp'):
            kind='worker' if role.startswith('worker') else role
            dsn=managed.database_url(kind,secret)
            if dsn_change:dsn=dsn_change(dsn)
            cache=managed.cache_url(secret)
            if cache_change:cache=cache_change(cache)
            data={'DESK_ENV':'production','DESK_PROVIDER_MODE':'foundry','DESK_DATABASE_URL':dsn,'DESK_REDIS_URL':cache,
                'DESK_INTERNAL_KEY':'/run/secrets/internal-signing.pem','DESK_INTERNAL_PUBLIC_KEY':'/run/secrets/internal-public.pem',
                'DESK_ISSUER':'https://login.microsoftonline.com/'+managed.TENANT+'/v2.0','DESK_AUDIENCE':managed.API,
                'DESK_JWKS_URL':'https://login.microsoftonline.com/'+managed.TENANT+'/discovery/v2.0/keys',
                'DESK_GATEWAY_URL':'https://'+managed.HOST+'/internal/gateway','DESK_MCP_URL':'https://'+managed.HOST+'/mcp',
                'DESK_FOUNDRY_ENDPOINT':public['foundry_endpoint'],'DESK_FOUNDRY_DEPLOYMENT':public['foundry_deployment'],
                'DESK_DATABASE_POOL_SIZE':pool,'DESK_WORKER_DATABASE_POOL_SIZE':'1','DESK_WORKER_CONCURRENCY':'1',
                'DESK_PUBLIC_CLIENT_ID':managed.CLI,'DESK_API_SCOPE':'api://'+managed.API+'/Desk.Access',
                'DESK_SANDBOX_IMAGE':'sha256:'+'e'*64,'DESK_RUNTIME_ROOT':'/srv/sugan-desk/state/'+role,
                'DESK_MCP_REVIEW':'/run/secrets/mcp-review.json'}
            (root/(role+'.env')).write_text(managed.env(data))
        return public

    def test_managed_profile_accepts_scoped_verified_connections_without_local_db_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            value=self.fixture(directory);report=preflight.inspect(value,secret_root=directory)
            self.assertTrue(report['configuration_valid'],report)
            with self.assertRaises(ValueError):preflight.public_config({**value,'data_profile':'other'})

    def test_managed_profile_rejects_tls_downgrade_wrong_destination_or_excess_connections(self):
        cases=[{'dsn_change':lambda x:x.replace('verify-full','require')},
            {'dsn_change':lambda x:x.replace(managed.PG_HOST,'attacker.example')},
            {'cache_change':lambda x:x.replace('rediss:','redis:')},
            {'cache_change':lambda x:x.replace('ssl_check_hostname=true','ssl_check_hostname=false')},{'pool':'3'}]
        for case in cases:
            with self.subTest(case=list(case)),tempfile.TemporaryDirectory() as directory:
                value=self.fixture(directory,**case);report=preflight.inspect(value,secret_root=directory)
                self.assertFalse(report['configuration_valid']);self.assertNotIn('synthetic-secret-value',json.dumps(report))

if __name__=='__main__':unittest.main()
