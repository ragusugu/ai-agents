"""Actual SDK/HTTP/PostgreSQL delegated read boundaries. No paid inference."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest
import uuid
from unittest.mock import patch
import psycopg
import httpx2

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from service_support import HTTPServer
from identity import Principal,AccessError
from mcp_client.config import MCPConfig,ServerConfig
from mcp_client.connections import Connections
from production.bootstrap import read_env
from production.mcp_auth import DelegatedMCPAuth
from production.mcp_service import create_server
from production.store import Store,j
from service_configuration import Settings
from model import DeskError


class TenantMCP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit tenant MCP SDK/HTTP integration gate.')
        cls.admin=read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL']

    def setUp(self):
        self.settings=Settings.load(ROOT/'.desk/c15/mcp.env',component='mcp')
        self.signer=Settings.load(ROOT/'.desk/c15/worker.env',component='worker').internal_key
        self.store=Store(self.settings.database_url);self.addCleanup(self.store.close)
        self.api=Store(read_env(ROOT/'.desk/c15/api.env')['DESK_DATABASE_URL']);self.addCleanup(self.api.close)
        scopes=frozenset({'orders:read','catalog:read','documents:read','documents:write','memory:read','memory:write','chat'})
        self.p=Principal(user='mcp-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()),scopes=scopes)
        self.other=replace(self.p,user='mcp-other-'+uuid.uuid4().hex,tenant=str(uuid.uuid4()))
        with psycopg.connect(self.admin,autocommit=True) as c:
            for p in [self.p,self.other]:
                c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(p.tenant,p.user,list(p.scopes)))
                for n in range(3):
                    c.execute('INSERT INTO sugan_orders(tenant_id,id,data) VALUES(%s,%s,%s)',
                        (p.tenant,'ORDER-'+str(n),j({'order_id':'ORDER-'+str(n),'customer':p.user,'total':'450.25','currency':'INR','delivery_date':None,'private_notes':'DO NOT REVEAL'})))
        self.guard=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));self.guard.start();self.addCleanup(self.guard.stop)
        self.server=HTTPServer(create_server(self.settings,store=self.store).streamable_http_app(stateless_http=True,json_response=True))
        self.addCleanup(self.server.close);self.url=self.server.url+'/mcp'

    def connect(self,p=None,url=None):
        url=url or self.url
        config=MCPConfig(version=1,timeout_seconds=20.0,servers={'tenant':ServerConfig(transport='streamable-http',url=url)})
        conn=Connections(config,http_auth={'tenant':DelegatedMCPAuth(p or self.p,self.signer,url)})
        self.addCleanup(conn.close);return conn

    def call(self,conn,name,args):return conn.call('tenant','call_tool',name,arguments=args)

    def test_actual_discovery_paging_exact_values_and_two_user_isolation(self):
        a=self.connect();b=self.connect(self.other)
        self.assertEqual({v['name'] for v in a.discovery['tenant']['tools']},
                         {'get_order','list_orders','list_catalog','search_catalog','check_stock','search_policies','memory_read','calculate'})
        def read(conn):return self.call(conn,'get_order',{'order_id':'ORDER-0'})
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(read,[a,b]))
        for result,p in zip(results,[self.p,self.other]):
            order=result['structuredContent']['data']['order']
            self.assertEqual(order['customer'],p.user);self.assertEqual(order['total'],'450.25');self.assertIsNone(order['delivery_date'])
            self.assertNotIn('private_notes',order)
        first=self.call(a,'list_orders',{'limit':2})['structuredContent']['data']
        second=self.call(a,'list_orders',{'after':first['next_after'],'limit':2})['structuredContent']['data']
        self.assertEqual(len(first['orders'])+len(second['orders']),3);self.assertIsNone(second['next_after'])
        calc=self.call(a,'calculate',{'expression':'0.1+0.2'})
        self.assertEqual(calc['structuredContent']['data']['result'],'0.3')

    def test_catalog_search_pages_every_match_with_exact_prices_and_unknown_stock_error(self):
        with psycopg.connect(self.admin,autocommit=True) as c:
            for i in range(5):
                c.execute('INSERT INTO sugan_catalog(tenant_id,sku,data) VALUES(%s,%s,%s)',(self.p.tenant,'MS-VAL-'+str(i),j({
                    'sku':'MS-VAL-'+str(i),'name':'Steel Valve','category':'Valve','unit_price':'9007199254740993.25','stock':str(i),'specs':'Fixture snapshot','private_notes':'must not appear'})))
        conn=self.connect();seen=[];after=''
        while True:
            data=self.call(conn,'search_catalog',{'query':'steel','after':after,'filters':{'in_stock':True,'limit':2}})['structuredContent']['data']
            self.assertEqual(data['total_matches'],4);seen+=data['products'];after=data['next_after']
            if after is None:break
        self.assertEqual(len(seen),4);self.assertEqual(len({r['sku'] for r in seen}),4)
        self.assertTrue(all(r['unit_price']=='9007199254740993.25' and 'private_notes' not in r for r in seen))
        stock=self.call(conn,'check_stock',{'sku':'MS-VAL-0'})['structuredContent']['data']
        self.assertEqual(stock['quantity'],0)
        unknown=self.call(conn,'check_stock',{'sku':'MS-VAL-999'})
        self.assertTrue(unknown['isError']);self.assertNotIn('quantity',unknown['structuredContent'])

    def test_actual_local_vector_and_memory_do_not_cross_tenant_or_user(self):
        from naive_rag.local_embeddings import configured_embeddings
        embed=configured_embeddings(offline=True)
        texts=['Alpha tenant returns allow30days.','Beta tenant secret returns allow7days.']
        vectors=embed.embed_documents(texts)
        for p,text,vector in zip([self.p,self.other],texts,vectors):
            self.api.put_document(p,'returns.md',text,vector)
            self.api.memory(p,'preferred_courier',{'value':p.user})
        a=self.connect();b=self.connect(self.other)
        for conn,p,text in zip([a,b],[self.p,self.other],texts):
            result=self.call(conn,'search_policies',{'query':'returns'})
            self.assertFalse(result.get('isError',False),str(result))
            passages=result['structuredContent']['data']['passages']
            self.assertEqual([r['text'] for r in passages],[text])
            self.assertEqual(len(result['_meta']['desk/evidence-v1']['evidence']),1)
            # Real published evidence IDs must fit the existing final-citation
            # contract, rather than making every grounded answer impossible.
            from mcp_client.registry import MCPRegistry
            conn.config.servers['tenant'].trusted=True
            registry=MCPRegistry(conn,event_sink=lambda _:None)
            registry.execute({'toolUseId':'citation-'+p.user,'name':'tenant__search_policies','input':{'query':'returns'}})
            identifier=passages[0]['id']
            registry.validate_final('The returned policy says: '+text+' ['+identifier+']')
            with self.assertRaises(DeskError):registry.validate_final('Unsupported [other-source#1]')
            memory=self.call(conn,'memory_read',{})['structuredContent']['data']['preferences']
            self.assertEqual(memory['preferred_courier']['value'],p.user)
        # Same tenant, a different user, is a distinct memory owner.
        peer=replace(self.p,user='peer-'+uuid.uuid4().hex)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(peer.tenant,peer.user,list(peer.scopes)))
        self.assertEqual(self.call(self.connect(peer),'memory_read',{})['structuredContent']['data']['preferences'],{})

    def test_revocation_scope_and_wrong_tenant_fail_at_server(self):
        conn=self.connect()
        with psycopg.connect(self.admin,autocommit=True) as c:
            c.execute('UPDATE sugan_memberships SET scopes=%s WHERE tenant_id=%s AND user_id=%s',(['chat'],self.p.tenant,self.p.user))
        denied=self.call(conn,'get_order',{'order_id':'ORDER-0'})
        self.assertTrue(denied['isError']);self.assertFalse(denied['structuredContent']['ok'])
        with self.assertRaises(DeskError):self.connect(replace(self.p,tenant=self.other.tenant))
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute('UPDATE sugan_memberships SET active=false WHERE tenant_id=%s AND user_id=%s',(self.p.tenant,self.p.user))
        with self.assertRaises(DeskError):self.call(conn,'memory_read',{})

    def test_delegation_does_not_change_environment_or_allow_other_destination(self):
        before=dict(os.environ)
        auth=DelegatedMCPAuth(self.p,self.signer,self.url)
        flow=auth.auth_flow(httpx2.Request('POST','http://127.0.0.1:1/mcp'))
        with self.assertRaises(DeskError):next(flow)
        self.call(self.connect(),'memory_read',{})
        self.assertEqual(dict(os.environ),before)
        with psycopg.connect(self.admin,autocommit=True) as c:
            row=c.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname='sugan_mcp'").fetchone()
            self.assertEqual(row,(False,False))
            self.assertFalse(c.execute("SELECT has_table_privilege('sugan_mcp','sugan_orders','UPDATE')").fetchone()[0])

    def test_two_actual_stateless_replicas_behind_owned_balancer(self):
        from production.mcp_balancer import create_app
        second=HTTPServer(create_server(self.settings,store=self.store).streamable_http_app(stateless_http=True,json_response=True))
        self.addCleanup(second.close)
        app=create_app([self.url,second.url+'/mcp']);balancer=HTTPServer(app);self.addCleanup(balancer.close)
        conn=self.connect(url=balancer.url+'/mcp')
        before=sum(app.state.counts)
        for _ in range(4):
            result=self.call(conn,'get_order',{'order_id':'ORDER-1'})
            self.assertEqual(result['structuredContent']['data']['order']['total'],'450.25')
        self.assertTrue(all(n>0 for n in app.state.counts))
        self.assertEqual(sum(app.state.counts)-before,4)


if __name__=='__main__':unittest.main()
