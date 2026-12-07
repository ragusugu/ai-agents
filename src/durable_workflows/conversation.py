"""Normal Desk conversation tool for the canonical durable refund workflow."""
import json
from pathlib import Path
import re
import uuid
from typing import Literal
from pydantic import Field
from model import DeskError
from .contracts import Contract, money

ROOT=Path(__file__).resolve().parents[2]


class RefundInput(Contract):
    operation: Literal['start','status','resume','timeline','decide']
    run: str | None = Field(default=None, description='Existing exact workflow ID from an actual receipt; omit for start.')
    order_id: str | None = None
    customer: str | None = None
    amount: str | None = Field(default=None, description='Exact decimal amount explicitly requested by the human.')
    currency: str | None = None
    recipient: str | None = Field(default=None, description='Explicit customer local-notification recipient; never guess.')
    payout_account: str | None = Field(default=None, description='Optional external payout account: requires independent verified owner/account evidence; otherwise fails closed. Canonical mocks credit the order, never an arbitrary account.')
    decision: Literal['approve','reject','edit'] | None = None


def tool_spec():
    return {'toolSpec':{'name':'refund_workflow','description':
        'Run the fixed durable MOCK refund workflow, or show its status/timeline/resume. '
        'Start only for a current refund request with exact order/customer/decimal amount/currency/recipient from the human or verified history; ask when missing. '
        'Code fetches order, checks policy/fraud, computes/routes, pauses durably for approval, then records a mock refund and an UNSENT local notification. '
        'For a pending request, select decide only when the CURRENT HUMAN explicitly approves, rejects, or edits the amount; never grant permission yourself. '
        'The host validates the original human message. All canonical refunds need approval. No payment or email is sent. '
        'No source ingestion/extraction capability is added.','inputSchema':{'json':RefundInput.model_json_schema()}}}


def dispatch(tool,user_input,state,*,root=None,business=None,judge=None):
    # Tool discovery and ordinary chat do not execute the workflow graph.
    from .adapters import Business, BedrockJudge
    from .store import Store
    from .engine import Workflow
    args=RefundInput.model_validate(tool['input'])
    root=Path(root or ROOT/'.desk/refunds')
    workflow_state=state.setdefault('workflow_state',{})
    pending=workflow_state.get('refund_pending')
    run=args.run or (uuid.uuid4().hex if args.operation=='start' else pending['run'] if pending else None)
    if not run:raise DeskError('Specify the existing refund run ID or start a new refund.')
    business=business or Business()
    store=Store(root)
    judge=judge or BedrockJudge(store,run)
    workflow=Workflow(root,business,judge)
    if args.operation=='start':
        if not all((args.order_id,args.customer,args.amount,args.currency,args.recipient)):
            raise DeskError('A refund needs exact order, customer, amount, currency and local recipient; please supply the missing facts.')
        result=workflow.invoke(run,request=user_input,order_id=args.order_id,customer=args.customer,
                               amount=args.amount,currency=args.currency,recipient=args.recipient,payout_account=args.payout_account)
    elif args.operation=='decide':
        if not pending or pending['run']!=run:
            raise DeskError('Show this refund status first so the current pending request is bound to this conversation.')
        message=user_input.strip()
        simple=re.fullmatch(r'(?:please\s+)?(approve|reject)(?:\s+(?:it|this refund|the refund))?[.!]?',message,re.I)
        edited=re.fullmatch(r'(?:please\s+)?edit\s+(?:the\s+)?refund\s+amount\s+to\s+(\d{1,12}(?:\.\d{1,2})?)[.!]?',message,re.I)
        action=simple[1].lower() if simple else 'edit' if edited else None
        amount=money(edited[1]) if edited else None
        if action is None or action!=args.decision or (action=='edit' and money(args.amount)!=amount) or (action!='edit' and args.amount is not None):
            raise DeskError('Approval must be an explicit current human decision: approve this refund, reject this refund, or edit refund amount to 450.25.')
        d=workflow.decide(run,pending['request_id'],action,'local-desk-chat-human',amount)
        result=workflow.invoke(run,decision=d)
    elif args.operation=='timeline':
        workflow.peek(run)  # Verify source/version/run binding before returning records.
        rows=store.timeline(run)
        result={'run':run,'status':'timeline','events':rows}
    else:
        result=workflow.peek(run) if args.operation=='status' else workflow.invoke(run)
        if args.operation=='resume' and result['status']=='waiting_approval':
            d=store.decision(run,result['pending']['request_id'])
            if d:result=workflow.invoke(run,decision=d)
    status=result['status']
    text=f'Refund workflow run: {run}\nStatus: {status}. '
    if status=='waiting_approval':
        p=result['pending'];workflow_state['refund_pending']={'run':run,'request_id':p['request_id']}
        text+=f"Pending human approval for {p['order_id']}: {p['currency']} {p['amount']}. No refund or notification executed.\nReply: approve this refund; reject this refund; or edit refund amount to 450.25."
    elif status=='complete':
        if pending and pending['run']==run:workflow_state.pop('refund_pending',None)
        text+=f"Mock refund {result['currency']} {result['amount']} recorded for {result['order_id']}; receipt {result['refund']['receipt']}. Local notification saved, sent=false. No real payment or email sent."
    elif status=='timeline':
        text+='\n'+'\n'.join(f"{r['seq']} {r['at']} {r['node']} {r['event']}" for r in result['events'])
    elif status=='rejected':
        if pending and pending['run']==run:workflow_state.pop('refund_pending',None)
        text+='Request rejected; no refund or notification executed.'
    return {'text':text,'refund':result,'usage':{},'provider_requests':0}
