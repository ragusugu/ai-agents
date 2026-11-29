"""Real local tools + explicitly mocked SDK CLI/chat demos; refuses all network clients."""

import contextlib
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).parent))
import desk
import presentation as ui
from configuration import selected_account
from tool_calling.backends import Backends
from tool_calling.contracts import Filters
from tool_calling.registry import Registry
from test_tool_calling import events,call


class ModelFixture:
    """Tests native message flow. This cannot measure actual model selection/quality."""
    def __init__(self,calls,tool_count=5):self.calls=calls;self.requests=[];self.tool_count=tool_count
    def converse_stream(self,**request):
        self.requests.append(request)
        assert len(request['toolConfig']['tools'])==self.tool_count
        blocks=request['messages'][-1]['content']
        if 'toolResult' not in blocks[0]:
            response=events(*self.calls) if self.calls else events(text='Hello! How can I help?')
        else:
            replies=[]
            for block in blocks:
                result=block['toolResult']; data=result['content'][0]['json']
                if not data['ok']:replies.append('Tool error '+data['error']['code']+': '+data['error']['message']);continue
                value=data['data']
                if 'order' in value:replies.append('Database order '+value['order']['order_id']+': '+value['order']['status']+'; total '+value['order']['total']+'.')
                elif 'expression' in value:replies.append('Calculator result: '+value['amount_2dp_half_up']+'.')
                elif 'quantity' in value:replies.append('CSV stock snapshot '+value['sku']+': '+str(value['quantity'])+'.')
                elif 'products' in value:replies.append('Catalog matches: '+str(value['total_matches'])+'; returned '+str(value['returned'])+'.')
                elif 'passages' in value:replies.append('Retrieved policy passages: '+' '.join('['+p['id']+']' for p in value['passages'])+'.')
            response=events(text=' '.join(replies))
        response[-1]['metadata']['usage']={'inputTokens':0,'outputTokens':0}
        return {'stream':response}


def fingerprints():
    names=['data/orders.db','data/catalog.csv','src/advanced_rag/rag_db/desk-policies.json',
           'src/naive_rag/rag_db/desk-policies.json','challenges/challenge5/evidence/kimi-validation/ledger.json',
           'challenges/challenge5/evidence/kimi-validation/report.json',
           'challenges/challenge5/NOTES.md','challenges/challenge5/challenge5.md','challenges/challenge5/IMPLEMENTATION_PLAN.md']
    names += [str(p.relative_to(ROOT)) for p in (ROOT/'data/policies').glob('*.md')]
    return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in names if (ROOT/name).exists()}


def main():
    folder=Path(__file__).parent/'evidence'/('local-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    before=fingerprints(); env_before=(ROOT/'.env').read_bytes()
    report={'attribution':'Real local backends; native SDK selection and final text explicitly mocked. Zero provider calls.',
            'provider_calls':0,'protected_before':before,'cli':[]}
    with patch('boto3.client',side_effect=AssertionError('NO NETWORK')),patch('boto3.session.Session.client',side_effect=AssertionError('NO NETWORK')),patch.object(ui,'enabled',return_value=False):
        backend=Backends()
        local={}
        for name,operation in [('get_order',lambda:backend.get_order('MS-10422')),
                ('search_catalog',lambda:backend.search_catalog('valve',Filters(in_stock=True,limit=3))),
                ('check_stock',lambda:backend.check_stock('MS-VLV-0200')),
                ('calculate',lambda:backend.calculate('340 * 1875 * (1 - 12 / 100)')),
                ('search_policies',lambda:backend.search_policies('What is the current return window?'))]:
            try: local[name]={'ok':True,'data':operation()}
            except Exception as exc:local[name]={'ok':False,'error':type(exc).__name__+': '+str(exc)}
            (folder/'report.json').write_text(json.dumps({**report,'local_tools':local},indent=2,ensure_ascii=False),encoding='utf-8')
            print('Local '+name+': '+('PASS' if local[name]['ok'] else 'FAIL'),flush=True)
        report['local_tools']=local
        cases=[('known-order','Where is order MS-10422 right now?',[call()]),
               ('discount','What is a 12% bulk discount on 340 units at 1875 each?',[call('calculate',{'expression':'340*1875*(1-12/100)'})]),
               ('unknown-order','Where is order MS-99999?',[call(value={'order_id':'MS-99999'})]),
               ('two-tools','Check MS-10422 and stock for MS-VLV-0200.',[call(),call('check_stock',{'sku':'MS-VLV-0200'},'call-2')]),
               ('catalog','Find in-stock valves.',[call('search_catalog',{'query':'valve','filters':{'in_stock':True,'limit':3}})]),
               ('policy','What is the current return window?',[call('search_policies',{'query':'What is the current return window?'})])]
        for name,question,calls in cases:
            fixture=ModelFixture(calls); registry=Registry(log_path=folder/(name+'-calls.jsonl'))
            output=io.StringIO()
            with patch.object(desk,'make_client',return_value=fixture) as factory,patch('tool_calling.registry.Registry',return_value=registry),contextlib.redirect_stdout(output):
                argv=['ask',question,'--tools','--debug']
                code,result=desk._dispatch_cli(argv)
            factory.assert_called_once_with(single_attempt=True,purpose='task')
            (folder/(name+'.txt')).write_text('MOCKED MODEL; REAL LOCAL TOOLS\nTyped: desk '+repr(argv)+'\n'+output.getvalue(),encoding='utf-8')
            report['cli'].append({'name':name,'exit_code':code,'result':result,'mock_sdk_requests':len(fixture.requests),'capture':name+'.txt'})
        # Exercise real interactive loop, slash workflow, session save/reset/load and exit.
        fixture=ModelFixture([call('calculate',{'expression':'2+2'})])
        commands=iter(['/ask --tools What is 2+2?','/save tool_demo','/reset','/load tool_demo','/exit'])
        def reader(_):
            value=next(commands); print('> '+value); return value
        output=io.StringIO()
        registry=Registry(log_path=folder/'chat-calls.jsonl')
        with patch('chat_commands.chat_reader',return_value=reader),patch.object(desk,'make_client',return_value=fixture),patch('tool_calling.registry.Registry',return_value=registry),patch('session.SAVE_DIR',str(folder/'saved-session')),contextlib.redirect_stdout(output):
            code,_=desk._dispatch_cli(['chat'])
        (folder/'chat.txt').write_text('MOCKED MODEL; REAL LOCAL CALCULATOR/SESSION\n'+output.getvalue(),encoding='utf-8')
        saved=json.loads((folder/'saved-session/tool_demo.json').read_text(encoding='utf-8'))
        report['chat']={'exit_code':code,'saved_messages':len(saved['messages']),'mock_sdk_requests':len(fixture.requests),'capture':'chat.txt'}
        with closing(sqlite3.connect((ROOT/'data/orders.db').as_uri()+'?mode=ro',uri=True)) as db:
            report['source_checks']={'orders':db.execute('select count(*) from orders').fetchone()[0],
                'order_items':db.execute('select count(*) from order_items').fetchone()[0],
                'apex_orders':db.execute('select count(*) from orders where customer=?',('Apex Industries',)).fetchone()[0],
                'order_columns':[r[1] for r in db.execute('pragma table_info(orders)')]}
        selection=selected_account(purpose='task')
        report['routing']={'account_alias':selection.name,'profile':selection.profile,'model':selection.model,'region':selection.region,'live_identity_not_rechecked':True}
    report['protected_after']=fingerprints()
    report['protected_unchanged']=report['protected_before']==report['protected_after']
    report['env_bytes_unchanged']=(ROOT/'.env').read_bytes()==env_before
    report['passed']=all(v['ok'] for v in report['local_tools'].values()) and all(v['exit_code']==0 for v in report['cli']) and report['chat']['saved_messages']==2 and report['protected_unchanged'] and report['env_bytes_unchanged']
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Local/mock evidence: '+str(folder.resolve()),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
