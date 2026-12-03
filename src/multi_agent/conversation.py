"""Ordinary Desk conversation and native CLI share the same audit pipeline."""
import json
from pathlib import Path
from typing import Literal
import uuid
from pydantic import Field
from model import DeskError
from observability import sessioned
from telemetry import note_response
from .contracts import Closed
from .data import Corpus
from .budget import Budget
from .models import Kimi

ROOT=Path(__file__).resolve().parents[2]


class AuditInput(Closed):
    operation:Literal['run','status']='run'
    period:str=Field(default='seed',description='Explicit seed for all500historical synthetic orders (July2025-June2026), or an exact quarter YYYY-Qn. Never treat seed as current last quarter.')
    mode:Literal['multi','single']='multi'
    concurrency:int=Field(default=3,ge=1,le=8)
    run:str|None=None


def tool_spec():
    return {'toolSpec':{'name':'audit_orders','description':
        'Run the read-only Desk order audit using a lead, isolated pricing/policy specialists, independent verifier and customer summariser. '
        'Pricing workers communicate over actual local A2A. Use only an explicitly selected available quarter; complete synthetic seed spansJuly2025-June2026 and is historical, never silently current last quarter. '
        'Returns actual coverage, findings, partial failures, wall time and Kimi usage/cost. No write/payment/refund/email tools. '
        'Use status with an actual run ID to retrieve an existing report without repeating inference.','inputSchema':{'json':AuditInput.model_json_schema()}}}


def dispatch(tool,question,state,*,corpus=None,model=None,root=None,budget_path=None,progress=None):
    args=AuditInput.model_validate(tool['input']);root=Path(root or ROOT/'.desk/audits')
    import re
    if args.operation=='run' and re.search(r'\blast\s+quarter\b',question,re.I):
        from datetime import datetime,timezone,timedelta
        today=datetime.now(timezone(timedelta(hours=5,minutes=30))).date()
        q=(today.month-1)//3+1;expected=f'{today.year-1}-Q4' if q==1 else f'{today.year}-Q{q-1}'
        if args.period!=expected:
            raise DeskError('Last quarter must use '+expected+'; historical seed cannot be silently substituted.')
    run=args.run or uuid.uuid4().hex
    import re
    if not re.fullmatch('[0-9a-f]{32}',run):raise DeskError('Audit run ID must be32hex characters.')
    folder=root/run
    if args.operation=='status':
        if not (folder/'report.json').is_file():raise DeskError('No completed/partial report for this audit run.')
        result=json.loads((folder/'report.json').read_text(encoding='utf-8'))
    else:
        if folder.exists():raise DeskError('Audit run already exists; use status instead of repeating it.')
        corpus=corpus or Corpus(period=args.period)
        if args.period!=corpus.period:raise DeskError('Audit period does not match selected corpus.')
        if model is None:
            budget=Budget(budget_path or ROOT/'.desk/provider-spend.sqlite3',run,baseline_usd='0.29169316')
            model=Kimi(budget)
        from .engine import Audit
        result=Audit(corpus,model,folder,concurrency=args.concurrency,progress=progress).run(mode=args.mode)
        if result['provider_requests']:note_response(result['usage'],attempts=result['provider_requests'])
    text=(f"Audit run: {run}\nStatus: {result['status']}; quarter {result['period']}; coverage {result['orders_covered']}/{result['orders_requested']} orders.\n"
          f"Pricing findings: {len(result['pricing'])}; policy findings: {len(result['policy'])}; independent sample {result['verification']['sampled']}, passed={result['verification']['passed']}.\n"
          f"Wall time {result['wall_s']:.3f}s; provider requests {result['provider_requests']}; reported cost USD{result['reported_cost_usd']}.\n"
          +result['summary']['summary'])
    if result['failures']:text+='\nFailures: '+json.dumps(result['failures'])
    text+='\nRead-only audit; no orders changed, refunds executed or email sent. Policy completeness depends on available facts.'
    return {'text':text,'audit':result,'usage':result['usage'] if args.operation=='run' else {},
            'provider_requests':result['provider_requests'] if args.operation=='run' else 0,'usage_incomplete':result['usage_incomplete'],'model':result['model']}


def add_parser(sub):
    p=sub.add_parser('audit',help='read-only specialist order audit')
    p.add_argument('--period',required=True);p.add_argument('--mode',choices=['single','multi'],default='multi');p.add_argument('--concurrency',type=int,default=3)
    p.set_defaults(func=command)


@sessioned('audit')
def command(args):
    value=dispatch({'input':{'period':args.period,'mode':args.mode,'concurrency':args.concurrency}},'',{},progress=None)
    print(value['text']);return value
