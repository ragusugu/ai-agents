"""Shared ingest algorithm, real pgvector publication and scoped pruning."""
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
import psycopg

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal
from production.bootstrap import read_env
from production.store import Store
from production.worker import Worker
from service_configuration import Settings


class IngestService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit actual pgvector ingest integration gate.')
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT/'.local-review/c15-original');self.addCleanup(temp.cleanup)
        settings=replace(Settings.load(ROOT/'.desk/c15/worker.env',component='worker'),root=Path(temp.name),provider_mode='scripted')
        self.worker=Worker(settings,tenant=str(uuid.uuid4()));self.addCleanup(self.worker.close)
        self.api=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']);self.addCleanup(self.api.close)
        self.p=Principal(user='ingest-'+uuid.uuid4().hex,tenant=self.worker.tenant,
            scopes=frozenset({'jobs:create','documents:read','documents:write'}))
        self.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(self.p.tenant,self.p.user,list(self.p.scopes)))
    def payload(self,files,*,kind='folder',group='selected-folder'):
        return {'source_group':hashlib.sha256(group.encode()).hexdigest(),'source_kind':kind,
            'files':[{'name':name,'content':text,'sha256':hashlib.sha256(text.encode('utf-8')).hexdigest()} for name,text in files.items()]}
    def run_ingest(self,payload):
        job=self.api.submit(self.p,'ingest',payload,uuid.uuid4().hex)
        self.worker.run_once();return self.api.job(self.p,str(job['id']))
    def chunks(self):
        with self.api.tx(self.p) as c:return c.execute('SELECT citation_id,source_name,body FROM sugan_documents ORDER BY citation_id').fetchall()
    def test_real_shared_chunking_repeat_has_zero_embeddings_and_preserves_exact_ids(self):
        files={'shipping.md':'# Shipping\n\nShip weight is1.25kg; unknown dates remain unknown. '*90,'returns.md':'Returns need approval within30days.'}
        first=self.run_ingest(self.payload(files));self.assertEqual(first['status'],'complete',first)
        result=first['result'];self.assertEqual(result['files_updated'],2);self.assertGreater(result['embedded_chunks'],2)
        self.assertTrue(all(r['citation_id'].startswith(r['source_name']+'#') for r in self.chunks()))
        second=self.run_ingest(self.payload(files));self.assertEqual(second['status'],'complete',second)
        self.assertEqual(second['result']['files_unchanged'],2);self.assertEqual(second['result']['embedded_chunks'],0)
        self.assertEqual(first['result']['chunks_total'],len(self.chunks()))
    def test_single_file_and_folder_pruning_preserve_unrelated_scope(self):
        self.assertEqual(self.run_ingest(self.payload({'a.md':'Alpha policy.','b.md':'Beta policy.'}))['status'],'complete')
        self.assertEqual(self.run_ingest(self.payload({'c.md':'Unrelated other-folder policy.'},kind='file',group='other-folder'))['status'],'complete')
        updated=self.run_ingest(self.payload({'a.md':'Changed Alpha policy.'},kind='file'))
        self.assertEqual(updated['status'],'complete',updated)
        self.assertEqual({r['source_name'] for r in self.chunks()},{'a.md','b.md','c.md'})
        removed=self.run_ingest(self.payload({'a.md':'Changed Alpha policy.'}))
        self.assertEqual(removed['result']['files_removed'],1)
        self.assertEqual({r['source_name'] for r in self.chunks()},{'a.md','c.md'})
        empty=self.run_ingest(self.payload({}));self.assertEqual(empty['status'],'complete',empty)
        self.assertEqual({r['source_name'] for r in self.chunks()},{'c.md'})
    def test_other_source_filename_collision_and_other_tenant_do_not_overwrite(self):
        first=self.run_ingest(self.payload({'same.md':'Original authorized policy.'}));self.assertEqual(first['status'],'complete',first)
        before=self.chunks()
        collision=self.run_ingest(self.payload({'same.md':'Must not replace from other root.'},group='different-root'))
        self.assertEqual(collision['status'],'failed');self.assertEqual(self.chunks(),before)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with self.api.tx(self.p) as c:c.execute('SELECT count(*) FROM sugan_policy_indexes')
        with self.worker.store.tx(replace(self.p,tenant=str(uuid.uuid4()))) as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_policy_indexes').fetchone()['n'],0)
            self.assertEqual(c.execute('SELECT count(*) AS n FROM sugan_documents').fetchone()['n'],0)

    def test_advanced_index_preserves_naive_and_real_table_date_retrieval(self):
        from identity import bind
        from production.mcp_service import ReadService
        mcp=Store(read_env(ROOT/'.desk/c15/mcp.env')['DESK_DATABASE_URL']);self.addCleanup(mcp.close)
        old='# Returns\nEffective date: 2025-01-01\nVersion: 1\n\n## Window\nReturns have a30day window.\n\n| Product | Window |\n| --- | --- |\n| Unopened |30days |'
        new='# Returns\nEffective date: 2025-10-01\nVersion: 2\n\n## Window\nReturns have a14day window.\n\n| Product | Window |\n| --- | --- |\n| Unopened |14days |'
        files={'returns-2025-01.md':old,'returns-2025-10.md':new}
        naive=self.run_ingest(self.payload(files));self.assertEqual(naive['status'],'complete',naive)
        before=self.chunks()
        advanced=self.run_ingest({**self.payload(files),'mode':'advanced'})
        self.assertEqual(advanced['status'],'complete',advanced)
        again=self.run_ingest({**self.payload(files),'mode':'advanced'})
        self.assertEqual(again['result']['embedded_chunks'],0)
        with self.api.tx(self.p) as c:
            unchanged=c.execute("SELECT citation_id,source_name,body FROM sugan_documents WHERE COALESCE(ingest_metadata->>'index_kind','naive')='naive' ORDER BY citation_id").fetchall()
        self.assertEqual(unchanged,before)
        service=ReadService(mcp)
        with bind(self.p):
            current,_=service.call('search_policies',{'query':'What is the current returns window?','mode':'advanced'})
            historical,_=service.call('search_policies',{'query':'What applied to an order placed on 2025-03-01?','mode':'advanced'})
            both,_=service.call('search_policies',{'query':'Compare both returns policy versions.','mode':'advanced'})
        self.assertTrue(current['data']['passages']);self.assertTrue(historical['data']['passages'])
        self.assertEqual({r['source'] for r in current['data']['passages']},{'returns-2025-10.md'})
        self.assertEqual({r['source'] for r in historical['data']['passages']},{'returns-2025-01.md'})
        self.assertEqual({r['source'] for r in both['data']['passages']},set(files))
        self.assertTrue(any('| Unopened |14days |' in r['text'] for r in current['data']['passages']))
        self.assertEqual(current['data']['retrieval']['mode'],'advanced')
        self.assertEqual(current['data']['retrieval']['provider_requests'],0)

    def test_upload_names_cannot_address_drive_relative_paths_or_alternate_streams(self):
        from production.contracts import UploadedSource
        from pydantic import ValidationError
        for name in ('C:escape.md','safe.md:stream','../escape.md','folder\\escape.md','CON.md'):
            with self.subTest(name=name),self.assertRaises(ValidationError):
                UploadedSource(name=name,content='x',sha256=hashlib.sha256(b'x').hexdigest())


if __name__=='__main__':unittest.main()
