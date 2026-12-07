"""Private terminal state never exposes bearer/refresh material on Windows."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from production.client_store import PrivateState,endpoint
from model import DeskError


class ClientState(unittest.TestCase):
    def test_transient_windows_replacement_lock_retries_only_local_publication(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original') as folder:
            store=PrivateState('http://127.0.0.1:8870',folder);store.save({'access_token':'old-fixture'})
            replace=os.replace;calls=[]
            def once(source,target):
                calls.append(1)
                if len(calls)==1:
                    error=PermissionError('Controlled Windows scanner lock');error.winerror=32;raise error
                return replace(source,target)
            with patch('production.client_store.os.replace',side_effect=once):store.save({'access_token':'new-fixture'})
            self.assertEqual(len(calls),2);self.assertEqual(store.load()['access_token'],'new-fixture')
    def test_private_roundtrip_endpoint_binding_and_logout(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original') as folder:
            store=PrivateState('http://127.0.0.1:8870',folder)
            value={'access_token':'synthetic-bearer-not-a-real-token','msal_cache':'synthetic-refresh-cache'}
            store.save(value)
            self.assertEqual(store.load()['access_token'],value['access_token'])
            if os.name=='nt':
                self.assertNotIn(value['access_token'].encode(),store.path.read_bytes())
                self.assertNotIn(value['msal_cache'].encode(),store.path.read_bytes())
            else:self.assertEqual(store.path.stat().st_mode&0o077,0)
            other=PrivateState('http://127.0.0.1:8871',folder)
            self.assertNotIn('access_token',other.load())
            store.logout();self.assertFalse(store.path.exists())
    def test_corrupt_state_is_rejected_without_silent_reset(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original') as folder:
            store=PrivateState('https://desk.example.test',folder);store.save({'access_token':'fixture'})
            original=store.path.read_bytes();store.path.write_bytes(b'not-valid-state')
            with self.assertRaises(DeskError):store.load()
            self.assertEqual(store.path.read_bytes(),b'not-valid-state')
    def test_tokens_are_never_permitted_in_service_urls_or_redirects(self):
        for url in ['http://remote.example','https://user:password@desk.example','https://desk.example?token=fixture',
                    'https://desk.example#fixture','file:///tmp/fake']:
            with self.subTest(url=url),self.assertRaises(DeskError):endpoint(url)


if __name__=='__main__':unittest.main()
