"""Plain Desk chat demos: mocked native model selection, real local business tools."""

import contextlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).parent))
import desk
import presentation as ui
from configuration import selected_account
from tool_calling.registry import Registry
from demo_local import ModelFixture,fingerprints
from test_tool_calling import call


def main():
    folder=Path(__file__).parent/'evidence'/('natural-chat-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    before=fingerprints(); env=(ROOT/'.env').read_bytes()
    report={'attribution':'Real Desk chat/local tools/session; fixed mocked native model selection and final text. No keyword router or classifier in application.',
            'provider_calls':0,'cases':[],'protected_before':before}
    cases=[('order-tool','Use the order tool to find MS-10422 status',[call()]),
           ('order-natural','MS-10422 order status என்ன?',[call()]),
           ('discount','What is a 12% bulk discount on 340 units at 1875 each?',[call('calculate',{'expression':'340*1875*(1-12/100)'})]),
           ('unknown-order','Where is MS-99999?',[call(value={'order_id':'MS-99999'})]),
           ('two-tools','Check MS-10422 and stock for MS-VLV-0200.',[call(),call('check_stock',{'sku':'MS-VLV-0200'},'stock-2')]),
           ('catalog','Find in-stock valves.',[call('search_catalog',{'query':'valve','filters':{'in_stock':True,'limit':3}})]),
           ('casual','Hello!',[]),
           ('policy','What is the current return window?',[call('search_policies',{'query':'What is the current return window?'})])]
    with patch('boto3.client',side_effect=AssertionError('NO NETWORK')),patch('boto3.session.Session.client',side_effect=AssertionError('NO NETWORK')),patch.object(ui,'enabled',return_value=False):
        for name,question,calls in cases:
            fixture=ModelFixture(calls,tool_count=7)
            registry=Registry(log_path=folder/(name+'-calls.jsonl'))
            inputs=iter([question,'/save '+name,'/exit'])
            def reader(_):
                value=next(inputs); print('> '+value); return value
            output,errors=io.StringIO(),io.StringIO()
            with patch('chat_commands.chat_reader',return_value=reader),patch.object(desk,'make_client',return_value=fixture) as factory,patch('tool_calling.registry.Registry',return_value=registry),patch('session.SAVE_DIR',str(folder/'sessions')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
                code,_=desk._dispatch_cli(['chat'])
            factory.assert_called_once_with(single_attempt=True,purpose='chat')
            saved=json.loads((folder/'sessions'/(name+'.json')).read_text(encoding='utf-8'))
            row={'name':name,'question':question,'exit_code':code,'answer':saved['messages'][-1]['content'][0]['text'] if saved['messages'] else None,
                 'saved_messages':len(saved['messages']),'mock_sdk_requests':len(fixture.requests),
                 'model_ids':[r['modelId'] for r in fixture.requests],
                 'tool_records':registry.records,'capture':name+'.txt','errors':errors.getvalue()}
            row['passed']=code==0 and len(saved['messages'])==2 and not errors.getvalue() and len(fixture.requests)==(2 if calls else 1)
            if not calls:row['passed']=row['passed'] and not registry.records
            report['cases'].append(row)
            (folder/(name+'.txt')).write_text('MOCKED NATIVE MODEL; REAL LOCAL TOOLS AND SESSION\n'+output.getvalue()+errors.getvalue(),encoding='utf-8')
            (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
            print(name+': '+('PASS' if row['passed'] else 'FAIL'),flush=True)
        selected=selected_account(purpose='chat')
        report['chat_route']={'account_alias':selected.name,'model':selected.model,'region':selected.region,'live_identity_not_rechecked':True}
    report['protected_after']=fingerprints()
    report['protected_unchanged']=report['protected_after']==before
    report['env_bytes_unchanged']=(ROOT/'.env').read_bytes()==env
    report['passed']=all(c['passed'] for c in report['cases']) and report['protected_unchanged'] and report['env_bytes_unchanged']
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Evidence: '+str(folder.resolve()),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
