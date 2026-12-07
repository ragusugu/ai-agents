"""Actual PostgreSQL shared context integrity, paging and owner isolation."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest
import uuid
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal,AccessError
from model import DeskError
from production.bootstrap import read_env
from production.context import PostgresArtifacts
from production.store import Store


class SharedContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit PostgreSQL context integration gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        self.dsn=read_env(ROOT/'.desk/c15/worker.env')['DESK_WORKER_DATABASE_URL']
        self.store=Store(self.dsn);self.addCleanup(self.store.close)
        self.p=Principal(user='context-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()))
        self.session=str(self.store.session(self.p)['id'])
        self.context=PostgresArtifacts(self.store,self.p,self.session)

    def test_exact_unicode_pages_and_notes_survive_fresh_worker(self):
        value={'amount':'450.25','unit':'kg','date':None,'text':'தமிழ்'*800}
        receipt=self.context.put(value)
        notes={'decisions':['Read exact amount450.25'],'open_items':[],'ids':['source-001']}
        self.context.write_notes(notes)
        other=Store(self.dsn)
        try:
            restored=PostgresArtifacts(other,self.p,self.session)
            offset=0;pages=[]
            while offset is not None:
                page=restored.read(receipt['handle'],offset,1000);pages.append(page['text']);offset=page['next_offset']
            import json
            self.assertEqual(json.loads(''.join(pages)),value)
            self.assertEqual(restored.read_notes(),notes)
        finally:other.close()

    def test_concurrent_dedup_and_failed_budget_preserve_prior_payload(self):
        with ThreadPoolExecutor(max_workers=8) as pool:receipts=list(pool.map(lambda _:self.context.put({'same':'exact'}),range(8)))
        self.assertEqual(len({r['handle'] for r in receipts}),1)
        with self.store.tx(self.p) as c:
            row=c.execute('SELECT written FROM sugan_contexts WHERE session_id=%s',(self.session,)).fetchone()
            self.assertEqual(row['written'],receipts[0]['bytes'])
        self.context.MAX_BYTES=receipts[0]['bytes']
        with self.assertRaises(DeskError):self.context.put({'new':'cannot fit'})
        self.assertIn('exact',self.context.read(receipts[0]['handle'])['text'])

    def test_other_owner_or_tenant_cannot_restore_or_read_handle(self):
        receipt=self.context.put({'private':'tenant A context'})
        for p in [replace(self.p,user='other'),replace(self.p,tenant=str(uuid.uuid4()))]:
            with self.assertRaises(AccessError):PostgresArtifacts(self.store,p,self.session)
            own_session=str(self.store.session(p)['id']);other=PostgresArtifacts(self.store,p,own_session)
            with self.assertRaises(ValueError):other.read(receipt['handle'])

    def test_corrupt_payload_and_invalid_notes_fail_without_overwrite(self):
        receipt=self.context.put({'amount':'18000.00'})
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('UPDATE sugan_context_payloads SET raw=%s WHERE tenant_id=%s AND session_id=%s',(b'{}',self.p.tenant,self.session))
        with self.assertRaises(DeskError):self.context.read(receipt['handle'])
        with self.assertRaises(ValueError):self.context.write_notes({'decisions':['x'*161],'open_items':[],'ids':[]})
        self.assertEqual(self.context.read_notes(),{'decisions':[],'open_items':[],'ids':[]})


if __name__=='__main__':unittest.main()
