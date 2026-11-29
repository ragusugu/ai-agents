"""Single newly requested real mixed chat turn. Two calls maximum, no retries."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).parent))
import desk
import presentation as ui
from configuration import selected_account
from model import DeskError,make_client
from tool_calling.backends import Backends,ToolError
from tool_calling.registry import Registry
from live_validation import Budget,CountedClient,ROUTES,ENDPOINT,save
from demo_local import fingerprints

FOLDER=Path(__file__).parent/'evidence/supplemental-mixed-retest-20261129'
ORIGINAL=Path(__file__).parent/'evidence/live-validation-20261129/ledger.json'
QUESTION='Check the current recorded status of order MS-10422 and the stock quantity for SKU MS-VLV-0200. These are independent checks.'


class Scope(Backends):
    def get_order(self,order_id):
        if order_id!='MS-10422':raise ToolError('validation_scope','Only synthetic order MS-10422 is approved for this retest.')
        return super().get_order(order_id)
    def check_stock(self,sku):
        if sku!='MS-VLV-0200':raise ToolError('validation_scope','Only synthetic SKU MS-VLV-0200 is approved for this retest.')
        return super().check_stock(sku)
    def search_catalog(self,*args,**kwargs):raise ToolError('validation_scope','This single retest permits only get_order and check_stock.')
    search_policies=search_catalog
    calculate=search_catalog


def main():
    original_bytes=ORIGINAL.read_bytes()
    assert len(json.loads(original_bytes)['requests'])==16
    selected=selected_account(purpose='chat')
    route={'account':selected.name,'profile':selected.profile,'region':selected.region,'model':selected.model}
    if route!=ROUTES['chat']:raise DeskError('Conversation route differs from the approved original/Sonnet binding.')
    binding={'authorization':'Human requested this one remaining mixed conversation retest on 2026-11-29.',
             'operational_bound_note':'Two SDK invocations is the conservative selection+synthesis ceiling for the requested single turn; the human did not explicitly specify the number two.',
             'cap':2,'max_output_tokens':1024,'endpoint':ENDPOINT,'route':route,
             'cases':{'mixed-retest':{'purpose':'chat','question':QUESTION}},'automatic_retries':0,
             'scope':'Only fresh synthetic MS-10422 order and MS-VLV-0200 stock results; no old history, probes, other tools or model changes.',
             'original_16_ledger_sha256':hashlib.sha256(original_bytes).hexdigest(),
             'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['data/orders.db','data/catalog.csv']}}
    budget=Budget(FOLDER,binding)
    path=FOLDER/'report.json'
    if path.exists():
        print('Single supplemental turn already has a checkpoint; no rerun or extra requests sent.')
        return 0
    report={'binding':binding,'status':'started','protected_before':fingerprints()}
    save(path,report)
    registry=Registry(backends=Scope(),log_path=FOLDER/'tools.jsonl')
    output,errors=io.StringIO(),io.StringIO()
    before_env=(ROOT/'.env').read_bytes()
    real=None
    try:
        real=make_client(single_attempt=True,purpose='chat')
        client=CountedClient(real,budget,'mixed-retest','chat')
        inputs=iter([QUESTION,'/save mixed-retest','/exit'])
        def reader(_):
            value=next(inputs);print('> '+value);return value
        with patch.dict(os.environ,{'DESK_MAX_TOKENS':'1024'}),patch.object(ui,'enabled',return_value=False),patch('chat_commands.chat_reader',return_value=reader),patch.object(desk,'make_client',return_value=client),patch('tool_calling.registry.Registry',return_value=registry),patch('session.SAVE_DIR',str(FOLDER/'sessions')),patch.object(desk,'_run_chat_skill',side_effect=DeskError('Only approved read-only mixed tools may execute in this retest.')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
            code,_=desk._dispatch_cli(['chat'])
        session=FOLDER/'sessions/mixed-retest.json'
        saved=json.loads(session.read_text(encoding='utf-8')) if session.exists() else {'messages':[]}
        report.update(exit_code=code,saved_messages=saved['messages'],answer=saved['messages'][-1]['content'][0]['text'] if saved['messages'] else None)
        report['status']='accepted' if report['answer'] else 'rejected_or_failed'
    except Exception as exc:
        report.update(status='runner_failed',error_type=type(exc).__name__)
    finally:
        report.update(tool_records=registry.records,errors=errors.getvalue(),requests_used=len(budget.read()['requests']))
        report['usage']={key:sum(r.get('usage',{}).get(key,0) for r in budget.read()['requests']) for key in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens']}
        report['protected_after']=fingerprints()
        report['protected_unchanged']=report['protected_before']==report['protected_after']
        report['env_bytes_unchanged']=(ROOT/'.env').read_bytes()==before_env
        report['original_ledger_bytes_unchanged']=ORIGINAL.read_bytes()==original_bytes
        save(path,report)
        (FOLDER/'conversation.txt').write_text('REAL SINGLE NATURAL CONVERSATION RETEST\n'+output.getvalue()+errors.getvalue(),encoding='utf-8')
        if real is not None:real.close()
    print(report['status']+'; '+str(report['requests_used'])+'/2 supplemental requests; original ledger unchanged='+str(report['original_ledger_bytes_unchanged']),flush=True)
    print('Evidence: '+str(FOLDER.resolve()),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
