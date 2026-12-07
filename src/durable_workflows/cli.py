"""Local CLI for durable mock workflows; no additional slash command."""
import json
from pathlib import Path
import uuid
from model import DeskError
from observability import sessioned

ROOT = Path(__file__).resolve().parents[2]


def add_parser(sub):
    parser = sub.add_parser('refund', help='durable mock refund workflow')
    parser.add_argument('operation', choices=['start','resume','decide','timeline','status'])
    parser.add_argument('--root', default=str(ROOT/'.desk/refunds'))
    parser.add_argument('--run')
    parser.add_argument('--request')
    parser.add_argument('--order-id')
    parser.add_argument('--customer')
    parser.add_argument('--amount')
    parser.add_argument('--currency')
    parser.add_argument('--recipient')
    parser.add_argument('--request-id')
    parser.add_argument('--decision', choices=['approve','reject','edit'])
    parser.add_argument('--actor', help='trusted local operator label; not authenticated production identity')
    parser.add_argument('--fixture', help='explicit isolated C11 synthetic fixture')
    parser.add_argument('--scripted', action='store_true', help='offline synthetic judgement; requires --fixture')
    parser.set_defaults(func=command)


@sessioned('refund')
def command(args):
    from .store import Store
    run = args.run or (uuid.uuid4().hex if args.operation=='start' else None)
    if not run:
        raise DeskError('--run is required.')
    store = Store(args.root)
    if args.operation=='timeline':
        result = {'run':run,'timeline':store.timeline(run)}
    else:
        from .adapters import Business, ScriptedJudge, BedrockJudge
        from .engine import Workflow
        business = Business(args.fixture)
        if args.scripted and not args.fixture:
            raise DeskError('--scripted requires an explicit isolated fixture.')
        judge = ScriptedJudge() if args.scripted else BedrockJudge(store,run)
        workflow = Workflow(args.root,business,judge)
        if args.operation=='start':
            if not args.request or not args.amount:
                raise DeskError('--request and --amount are required.')
            result = workflow.invoke(run,request=args.request,order_id=args.order_id,customer=args.customer,
                                     amount=args.amount,currency=args.currency,recipient=args.recipient)
        elif args.operation=='decide':
            if not args.request_id:
                raise DeskError('--request-id is required.')
            decision = workflow.decide(run,args.request_id,args.decision,args.actor,args.amount)
            result = {'run':run,'decision':decision,'status':'decision_recorded','resumed':False}
        else:
            result = workflow.peek(run) if args.operation=='status' else workflow.invoke(run)
            if args.operation=='resume' and result['status']=='waiting_approval':
                decision = store.decision(run,result['pending']['request_id'])
                if decision:
                    result = workflow.invoke(run,decision=decision)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result
