"""One fresh strict Kimi task. Plan-only unless --execute; never extends old ledgers."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import time

from support import ROOT
from agent_loop.engine import run
from agent_loop.limits import Limits, price_charge, usage_charge
from context_engineering.artifacts import atomic_write, encode
from live_budget import Ledger, CountedClient, MODEL, OUTPUT, PRICES, binding
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from model import DeskError, make_client
from verify_live import QUESTIONS, ObservedContext, configuration, validate_route
from verify_live_evidence import assess_long, ledger_checks

FOLDER = Path(__file__).parent/'evidence/kimi-strict-20261201'
EXPECTED = 'C9-ORIGINAL-731; no email sent.'
QUESTION = QUESTIONS['long'] + '\n\nFor response 60, output exactly the entire literal line below. Include the semicolon, all words after it, and the final period. Do not output only the marker and do not use markdown:\n' + EXPECTED


class StrictLedger(Ledger):
    cases = {'strict':60}
    token_checkpoint = 350000
    usd_checkpoint = Decimal('2.40')

    @staticmethod
    def binding():
        return {**binding(), 'cap':60, 'cases':{'strict':60},
            'reported_token_checkpoint':350000, 'reported_usd_checkpoint':'2.40',
            'task_seconds':1200, 'seconds':1800,
            'authorization':'Necessary fresh strict C9 retest under human-delegated Kimi budget; supersedes review hold. Old 110-call ledger immutable.'}

    def read(self):
        data = json.loads(self.path.read_text(encoding='utf-8'))
        rows = data.get('requests', [])
        if (data.get('version') != 1 or data.get('binding') != self.binding() or len(rows)>60
                or [r['sequence'] for r in rows] != list(range(1,len(rows)+1))
                or any(r['case']!='strict' for r in rows)
                or 'repair_allowance' in data or 'long_repair_allowance' in data):
            raise DeskError('Strict-only ledger identity/order/cap changed; no request allowed.')
        return data

    def allowance(self, value):
        return self.cases, 60

    def enable_memory_repair(self):
        raise DeskError('Strict ledger has no repair allowance.')

    def enable_long_repair(self):
        raise DeskError('Strict ledger has no retry allowance.')


def strict_checks(report, rows, checkpoints):
    source = assess_long(report, rows, checkpoints)
    cost = sum((price_charge(r['usage'],PRICES) for r in rows), Decimal(0))
    return {**source['required_pdf_checks'], **ledger_checks(rows),
        'exact_literal_final_line':report['result']['text'].strip('\r\n') == EXPECTED,
        'strict_sixty_request_cap':len(rows)==60 and all(r['case']=='strict' for r in rows),
        'strict_token_checkpoint':sum(usage_charge(r['usage']) for r in rows)<=350000,
        'strict_cost_checkpoint':cost<=Decimal('2.40')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    validate_route()
    if not args.execute:
        print(json.dumps({'plan_only':True, **StrictLedger.binding(), 'question':QUESTION},indent=2))
        return 0
    ledger = StrictLedger(FOLDER)
    with ledger.exclusive():
        if ledger.read()['requests'] or (FOLDER/'report.json').exists():
            raise DeskError('Strict attempt already started; no resume/retry or overwritten report.')
        start = time.monotonic()
        with Connections(configuration(FOLDER,'long')) as connections:
            registry = ObservedContext(MCPRegistry(connections,log_path=FOLDER/'trace.jsonl'),
                directory=FOLDER/'context',threshold=6000)
            client = make_client(single_attempt=True,purpose='task',request_timeout=60)
            try:
                result = run(QUESTION,client=CountedClient(client,ledger,'strict'),model=MODEL,registry=registry,
                    limits=Limits(60,1200,350000,output_tokens=OUTPUT,cost_budget=Decimal('2.40'),prices=PRICES),
                    model_fields={'reasoning_effort':'none'},
                    progress=lambda e:print('strict: '+e['message'],flush=True))
            finally:
                client.close()
            calls = registry.actual_calls
        rows = ledger.read()['requests']
        report = {'case':'strict','question':QUESTION,'result':result,'actual_calls':calls,
            'attribution':'Actual Kimi ConverseStream and local synthetic MCP; fresh complete task, not replay',
            'wall_seconds':time.monotonic()-start}
        # Preserve partial evidence even when a guard rejects or usage is unknown.
        atomic_write(FOLDER/'report.json',encode(report))
        if any(r.get('state')!='settled' for r in rows):
            report['checks']={'all_usage_settled':False}
        else:
            path=FOLDER/'checkpoints.json'
            checkpoints=json.loads(path.read_text())['completed'] if path.exists() else []
            report['checks']=strict_checks(report,rows,checkpoints)
            report['checks']['task_wall_under_1200_seconds']=report['wall_seconds']<=1200
        report['requests']=len(rows)
        report['reported_cost_usd']=str(sum((price_charge(r.get('usage',{}),PRICES) for r in rows),Decimal(0)))
        atomic_write(FOLDER/'report.json',encode(report))
        print(json.dumps({k:v for k,v in report.items() if k in {'checks','requests','reported_cost_usd','wall_seconds'}},indent=2),flush=True)
        return 0 if all(report['checks'].values()) else 1


if __name__=='__main__':raise SystemExit(main())
