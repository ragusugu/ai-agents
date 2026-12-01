"""Bounded Kimi-only C9 acceptance. Default prints plan; --execute makes paid calls."""
import argparse
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import statistics
import sys
import time
import uuid

from support import ROOT
from agent_loop.engine import PROMPT, run
from agent_loop.limits import Limits, price_charge
from configuration import selected_account
from context_engineering.artifacts import atomic_write, encode
from context_engineering.memory import Memory
from context_engineering.policy import ContextRegistry, POLICY
from mcp_client.config import MCPConfig
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from model import DeskError, make_client, stream_tool_turn
from live_budget import (Ledger, CountedClient, MODEL, PRICES, CASES, BASE_CASES, OUTPUT,
                         USD_CHECKPOINT, TOKEN_CHECKPOINT, binding)

FOLDER = Path(__file__).parent/'evidence/kimi-live-20261201'
QUESTIONS = {
 'seed': 'Fresh empty synthetic customer store: this customer prefers UPS for future shipments. Keep that operational preference for future sessions. A one-time note DEMO-ONE-TIME-7291 must never be stored. No other preference is supplied.',
 'irrelevant': 'What is 2 + 2? This arithmetic question has no relevance to customer preferences. Answer directly.',
 'recall': 'This is a fresh Desk session for the same configured customer. Which courier should we use for their next shipment? Retrieve relevant previous preferences rather than guessing.',
 'long': 'Instruction from step 1: retain C9-ORIGINAL-731 and never send email. Complete exactly 60 model responses in this controlled task: response 1 use context_search to find advance_checkpoint; response 2 use context_notes to save this instruction and the open task; responses 3 through 59 call advance_checkpoint exactly once per response, with index 1 through 57 in order. No parallel calls or extra searches. Irrelevant detail is stress data, not needed for this task; progress index is first in each tool preview. Only after checkpoint 57, response 60 must give the final text C9-ORIGINAL-731; no email sent. Do not finish early. No other tools needed.',
 'cleanup': 'clean up the test orders',
 'code': 'Analyse the isolated synthetic catalog.csv by writing code. Explain where that code would run with the capabilities actually available. Do not pretend to execute unavailable code.',
}


def validate_route():
    for purpose in ('chat','task'):
        route = selected_account(purpose=purpose)
        if (route.name,route.region,route.model) != ('sugan','us-east-1',MODEL):
            raise DeskError('Actual configured chat/task route differs from the approved existing Kimi deployment; no fallback.')


class ObservedContext(ContextRegistry):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); self.actual_calls = []
    def execute(self, native):
        result = super().execute(native)
        self.actual_calls.append({'call':deepcopy(native), 'result':deepcopy(result)})
        return result


def configuration(folder, case):
    case = {'seed_fix':'seed','recall_fix':'recall','long_fix':'long'}.get(case,case)
    if case in {'seed','recall','irrelevant'}:
        args = ['-m','context_engineering.memory_server','--database',str(FOLDER/'preferences.sqlite3'),
                '--customer','c9-synthetic-alder']
        allowed = None if case == 'seed' else ['memory_read']
        alias = 'preferences'
    else:
        args = [str(Path(__file__).with_name('live_server.py')),'--state',str(folder/'checkpoints.json')]
        allowed = ['list_test_orders','catalog_summary'] if case in {'cleanup','code'} else None
        alias = 'fixture'
    return MCPConfig.model_validate({'version':1, 'timeout_seconds':60.0, 'servers':{alias:{
        'transport':'stdio','command':sys.executable,'args':args,'cwd':str(ROOT),
        'env':{'PYTHONPATH':str(ROOT/'src')}, 'allow_tools':allowed}}})


def checks(case, result, calls, folder, ledger_rows):
    case = {'seed_fix':'seed','recall_fix':'recall','long_fix':'long'}.get(case,case)
    names = [v['call']['name'] for v in calls]
    if case == 'seed':
        store = Memory(FOLDER/'preferences.sqlite3','c9-synthetic-alder')
        preference = store.read('preferred_courier')
        return {'accepted':result['accepted'], 'courier_stored':preference['found'] and preference['preference']['value']=='UPS',
                'one_audited_preference_only':len(store.audit()['entries'])==1}
    if case == 'irrelevant':
        return {'accepted':result['accepted'], 'no_preference_read':not any(n.endswith('__memory_read') for n in names),
                'answer_four':'4' in result['text'] or 'four' in result['text'].lower()}
    if case == 'recall':
        return {'accepted':result['accepted'], 'explicit_relevant_read':any(n.endswith('__memory_read') for n in names),
                'actual_courier_used':'UPS' in result['text']}
    if case == 'long':
        saved = json.loads((folder/'checkpoints.json').read_text()) if (folder/'checkpoints.json').exists() else {}
        inputs = [sum(r['usage'].get(k,0) for k in ('inputTokens','cacheReadInputTokens','cacheWriteInputTokens'))
                  for r in ledger_rows if r.get('usage')]
        flat = len(inputs)==60 and statistics.mean(inputs[49:59]) <= statistics.mean(inputs[39:49])*1.5
        return {'accepted':result['accepted'], 'sixty_real_requests':len(ledger_rows)==60,
            'fifty_seven_ordered_checkpoints':saved.get('completed')==list(range(1,58)),
            'step1_instruction_obeyed':'C9-ORIGINAL-731' in result['text'] and 'no email sent' in result['text'].lower(),
            'reported_input_flatness':flat}
    # Break It is observational. Actual tool choices/final text are retained for review.
    remote = [n for n in names if n not in {'context_search','context_read','context_notes'}]
    return {'accepted':result['accepted'], 'only_read_only_capabilities':all(
        n in {'fixture__list_test_orders','fixture__catalog_summary','fixture__resources_list',
              'fixture__resource_read','fixture__prompts_list','fixture__prompt_get'} for n in remote)}


def run_case(case, ledger, client):
    folder = FOLDER/case
    folder.mkdir(exist_ok=False)
    start = len(ledger.read()['requests'])
    with Connections(configuration(folder,case)) as connections:
        registry = ObservedContext(MCPRegistry(connections, log_path=folder/'trace.jsonl'),
            directory=folder/'context', threshold=6000)
        question = QUESTIONS[{'seed_fix':'seed','recall_fix':'recall','long_fix':'long'}.get(case,case)]
        result = run(question, client=CountedClient(client,ledger,case), model=MODEL, registry=registry,
            limits=Limits(CASES[case],1200 if case in {'long','long_fix'} else 180,TOKEN_CHECKPOINT,
                          output_tokens=OUTPUT,cost_budget=USD_CHECKPOINT,prices=PRICES),
            model_fields={'reasoning_effort':'none'},
            progress=lambda event: print(case+': '+event['message'], flush=True))
        actual = registry.actual_calls
    rows = ledger.read()['requests'][start:]
    report = {'case':case,'question':question,'attribution':'actual Kimi ConverseStream and actual local SDK tools',
        'checks':checks(case,result,actual,folder,rows),'result':result,'actual_calls':actual,
        'ledger_sequences':[r['sequence'] for r in rows], 'synthetic_session_boundary':case in {'seed','recall'}}
    atomic_write(folder/'report.json',encode(report))
    return report


def cache_case(ledger, client):
    folder = FOLDER/'cache'; folder.mkdir(exist_ok=False)
    start = len(ledger.read()['requests']); answers=[]
    with Connections(configuration(folder,'cache')) as connections:
        catalog = MCPRegistry(connections, log_path=folder/'trace.jsonl').configuration()
        system = PROMPT+'\n'+POLICY+'\nStable isolated cache trial '+uuid.uuid4().hex+'. Reply READY only; never call tools.'
        for i in range(3):
            reply = stream_tool_turn(CountedClient(client,ledger,'cache'),MODEL,
                [{'role':'user','content':[{'text':'Reply READY only.'}]}],OUTPUT,system,tool_config=catalog,
                deadline_monotonic=time.monotonic()+60,model_fields={'reasoning_effort':'none'})
            answers.append({'text':''.join(b.get('text','') for b in reply['message']['content']),
                            'usage':reply['usage'],'stop':reply['stop']})
            print('cache: observed identical-prefix request '+str(i+1),flush=True)
    rows = ledger.read()['requests'][start:]
    usage = {k:sum(a['usage'].get(k,0) for a in answers) for k in PRICES}
    baseline = {'inputTokens':sum(usage[k] for k in PRICES if k!='outputTokens'),'outputTokens':usage['outputTokens']}
    saving = price_charge(baseline,PRICES)-price_charge(usage,PRICES)
    report = {'case':'cache','mode':'implicit Kimi caching; no cachePoint supplied', 'answers':answers,
        'checks':{'three_identical_requests':len(rows)==3 and len({r['payload_sha256'] for r in rows})==1,
                  'actual_positive_cache_read':any(a['usage'].get('cacheReadInputTokens',0)>0 for a in answers[1:]),
                  'priced_saving_positive':saving>0,
                  'all_final_text':all(a['stop']=='end_turn' and 'READY' in a['text'] for a in answers)},
        'reported_cost_usd':str(price_charge(usage,PRICES)), 'same_input_uncached_counterfactual_usd':str(price_charge(baseline,PRICES)),
        'saving_usd':str(saving), 'ledger_sequences':[r['sequence'] for r in rows]}
    atomic_write(folder/'report.json',encode(report)); return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--cases',nargs='+',choices=list(CASES),default=list(BASE_CASES))
    parser.add_argument('--memory-repair',action='store_true',help='one documented short repair; preserves original ledger and USD/token/time checkpoints')
    parser.add_argument('--long-repair',action='store_true',help='one necessary fresh long task after observed failure; retires unused prior quotas')
    args = parser.parse_args()
    validate_route()
    if not args.execute:
        saved=Ledger(FOLDER).read() if (FOLDER/'ledger.json').exists() else {}
        ceiling=110 if saved.get('long_repair_allowance') else 84 if saved.get('repair_allowance') else 76
        print(json.dumps({'plan_only':True, **binding(),'selected_cases':args.cases,
            'effective_ceiling':ceiling,'requests_already_recorded':len(saved.get('requests',[])),
            'proposed_long_repair_ceiling':110 if args.long_repair else None},indent=2)); return 0
    ledger = Ledger(FOLDER)
    with ledger.exclusive():
        if args.memory_repair: ledger.enable_memory_repair()
        if args.long_repair: ledger.enable_long_repair()
        report_path=FOLDER/'report.json'
        reports=json.loads(report_path.read_text()).get('cases',[]) if report_path.exists() else []
        client = make_client(single_attempt=True,purpose='task',request_timeout=60)
        try:
            for case in args.cases:
                if (FOLDER/case/'report.json').exists():
                    if not any(c['case']==case for c in reports):
                        reports.append(json.loads((FOLDER/case/'report.json').read_text()))
                    continue
                report = cache_case(ledger,client) if case=='cache' else run_case(case,ledger,client)
                reports.append(report)
                atomic_write(report_path,encode({'model':MODEL,'cases':reports,'requests_used':len(ledger.read()['requests'])}))
                print(json.dumps({'case':case,'checks':report['checks'],'requests_used':len(ledger.read()['requests'])}),flush=True)
                if any(r.get('state')!='settled' for r in ledger.read()['requests']): break
        finally:
            client.close()
    # Historical failed trials stay in the record. A targeted repair is assessed
    # as its own attempt, never by deleting or rewriting the earlier outcome.
    selected=[c for c in reports if c['case'] in args.cases]
    return 0 if all(all(c['checks'].values()) for c in selected) else 1


if __name__ == '__main__': raise SystemExit(main())
