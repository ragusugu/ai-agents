"""Canonical evaluation workflow for ordinary conversation and CLI."""
from pathlib import Path
from typing import Literal
import json
import re
import uuid
from pydantic import BaseModel,ConfigDict,Field
from model import DeskError
from telemetry import note_response

ROOT=Path(__file__).resolve().parents[2]


class EvalInput(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    operation:Literal['run','status']='run'
    run:str|None=None
    offline:bool=False
    suite:Literal['benign','security']='benign'
    secure:bool=True
    trials:int=Field(default=3,ge=3,le=5)


def tool_spec():
    return {'toolSpec':{'name':'evaluate_desk','description':
        'Run the canonical50-task benign regression or35-case security attack evaluation with3..5isolated trials, actual OTel traces, code/rubric graders and scorecard. '
        'Select only when the CURRENT human asks to run tests/evaluation, not a usage question. Default uses bounded Kimi; offline=true is explicitly scripted CI, never live model-quality evidence. '
        'Use status with an actual run ID to read an existing scorecard without repeating inference. No email or real payments.','inputSchema':{'json':EvalInput.model_json_schema()}}}


def dispatch(tool,question,state,*,root=None,progress=None):
    from .runner import run,format_card,run_security,format_security
    args=EvalInput.model_validate(tool['input']);root=Path(root or ROOT/'.desk/evals')
    identifier=args.run or uuid.uuid4().hex
    if not re.fullmatch('[0-9a-f]{32}',identifier):raise DeskError('Evaluation run ID must be32hex characters.')
    folder=root/identifier
    if args.operation=='status':
        if not(folder/'scorecard.json').is_file():raise DeskError('No scorecard for this evaluation run.')
        card=json.loads((folder/'scorecard.json').read_text(encoding='utf-8'))
    else:
        card=run_security(folder,offline=args.offline,progress=progress) if args.suite=='security' else run(folder,offline=args.offline,trials=args.trials,progress=progress,secure=args.secure)
        if card['provider_requests']:note_response(card['usage'],attempts=card['provider_requests'])
    rendered=format_security(card) if card.get('suite')=='security' else format_card(card)
    return {'text':'Evaluation run: '+identifier+'\n'+rendered,'evaluation':card,
            'usage':card['usage']if args.operation=='run'else{},'provider_requests':card['provider_requests']if args.operation=='run'else 0,
            'model':card.get('model'),'usage_incomplete':card['usage_incomplete']}


def add_parser(sub):
    p=sub.add_parser('eval',help='isolated regression scorecard and CI gate')
    p.add_argument('--suite',choices=['benign','security'],default='benign')
    p.add_argument('--legacy-profile',action='store_true',help='explicit C13 control profile, without C14 guards')
    p.add_argument('--offline',action='store_true');p.add_argument('--trials',type=int,default=3,choices=[1,3,4,5]);p.add_argument('--output-dir')
    p.add_argument('--prompt-version',choices=['v1','broken'],default='v1');p.add_argument('--limit',type=int)
    p.add_argument('--no-judge',action='store_true',help='explicit diagnostic only; full acceptance requires rubric grader')
    p.add_argument('--baseline',help='explicit scorecard for allowed regression comparison')
    p.set_defaults(func=command)


def command(args):
    from .runner import run,format_card,gate,run_security,format_security
    folder=Path(args.output_dir or ROOT/'.desk/evals'/uuid.uuid4().hex)
    if args.suite=='security':
        card=run_security(folder,offline=args.offline)
        print(format_security(card))
        return {'text':format_security(card),'evaluation':card,'usage':card['usage'],'exit_code':0 if card['passed'] else 1}
    card=run(folder,offline=args.offline,trials=args.trials,broken=args.prompt_version=='broken',limit=args.limit,with_judge=not args.no_judge,secure=not args.legacy_profile)
    if args.baseline:
        baseline=json.loads(Path(args.baseline).read_text(encoding='utf-8'));card['gate_passed']=gate(card,baseline=baseline)
        from context_engineering.artifacts import atomic_write,encode
        atomic_write(folder/'scorecard.json',encode(card))
    print(format_card(card))
    return {'text':format_card(card),'evaluation':card,'usage':card['usage'],'exit_code':0 if card['gate_passed']else 1}
