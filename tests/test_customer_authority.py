"""Customer switches never reuse another customer's memory or conversation."""
from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from identity import Principal,AccessError
from production.bootstrap import read_env
from production.store import Store,j


class CustomerAuthority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit customer authority database gate.')
    def setUp(self):
        self.store=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']);self.addCleanup(self.store.close)
        self.p=Principal(user='customer-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()),customer='CUSTOMER-A',
            scopes=frozenset({'chat','jobs:create','memory:read','memory:write'}))
        self.other=replace(self.p,customer='CUSTOMER-B')
    def test_same_user_customer_preferences_survive_restart_without_cross_recall(self):
        self.store.memory(self.p,'preferred_courier',{'value':'UPS'})
        self.assertIsNone(self.store.memory(self.other,'preferred_courier'))
        self.store.memory(self.other,'preferred_courier',{'value':'DHL'})
        fresh=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL'])
        try:
            self.assertEqual(fresh.memory(self.p,'preferred_courier'),{'value':'UPS'})
            self.assertEqual(fresh.memory(self.other,'preferred_courier'),{'value':'DHL'})
        finally:fresh.close()
    def test_session_and_chat_admission_reject_changed_customer_or_permissions(self):
        session=str(self.store.session(self.p)['id'])
        for actor in (self.other,replace(self.p,scopes=self.p.scopes|{'orders:read'})):
            with self.assertRaises(AccessError):self.store.session(actor,session)
            with self.assertRaises(AccessError):self.store.submit_chat(actor,'Follow-up',session,uuid.uuid4().hex)
            with self.assertRaises(AccessError):self.store.save_turn(actor,session,'Foreign question','Must not be saved')
        self.assertEqual(str(self.store.session(self.p,session)['id']),session)
    def test_unbound_legacy_session_is_preserved_but_never_guessed_into_current_scope(self):
        identifier=str(uuid.uuid4());history=[{'role':'user','content':[{'text':'Prior customer private question'}]},
            {'role':'assistant','content':[{'text':'Prior accepted customer answer'}]}]
        with self.store.tx(self.p) as c:c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id,messages) VALUES(%s,%s,%s,%s)',
            (self.p.tenant,identifier,self.p.user,j(history)))
        with self.assertRaises(AccessError):self.store.session(self.p,identifier)
        with self.store.tx(self.p) as c:row=c.execute('SELECT messages,authority_scope FROM sugan_sessions WHERE id=%s',(identifier,)).fetchone()
        self.assertEqual(row['messages'],history);self.assertEqual(row['authority_scope'],'')
        self.assertNotEqual(str(self.store.session(self.p)['id']),identifier)

    def test_idempotent_admission_never_discloses_jobs_after_customer_change(self):
        key=uuid.uuid4().hex;payload={'period':'seed'}
        original=self.store.submit(self.p,'audit',payload,key)
        self.assertEqual(self.store.submit(self.p,'audit',payload,key)['id'],original['id'])
        with self.assertRaises(AccessError):self.store.submit(self.other,'audit',payload,key)
        with self.assertRaises(AccessError):self.store.job(self.other,str(original['id']))
        chatkey=uuid.uuid4().hex
        chat=self.store.submit_chat(self.p,'Private customer question',None,chatkey)
        self.assertEqual(self.store.submit_chat(self.p,'Private customer question',None,chatkey)['id'],chat['id'])
        with self.assertRaises(AccessError):self.store.submit_chat(self.other,'Private customer question',None,chatkey)


if __name__=='__main__':unittest.main()
