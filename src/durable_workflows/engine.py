"""Explicit LangGraph refund process with durable human interruption."""
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal
import json
import re
import sqlite3
import time
from typing import TypedDict
import uuid
from langgraph.graph import StateGraph, START, END
from langgraph.errors import GraphInterrupt
from langgraph.types import interrupt, Command, RetryPolicy
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from harness.journal import Journal, digest
from model import DeskError
from .contracts import VERSION, money, Classification, PolicyResult, FraudResult, Draft, Critique
from .store import Store


class TransientStepError(Exception):
    """Only explicitly safe pre-effect transient failures are retried."""


class State(TypedDict, total=False):
    run: str
    request: str
    order_id: str
    customer: str
    currency: str
    recipient: str
    requested: str
    payout_account: str
    classification: dict
    order: dict
    policy: dict
    fraud: dict
    amount: str
    route: str
    pending: dict
    decision: dict
    refund: dict
    draft: dict
    critique: dict
    revisions: int
    notification: dict
    status: str


class Workflow:
    def __init__(self, root, business, judge, *, threshold='500.00', after_refund=None, authority=None,
                 store=None, checkpoint_factory=None, lock_factory=None):
        self.store, self.business, self.judge = store if store is not None else Store(root), business, judge
        self.checkpoint_factory, self.lock_factory = checkpoint_factory, lock_factory
        self.threshold = money(threshold)
        self.after_refund = after_refund
        self.authority = authority
        self.binding = {'version': VERSION, 'sources': business.binding(), 'judge': judge.identity,
                        'threshold': self.threshold}

    def _event(self, state, node, event, **data):
        self.store.event(state['run'], node, event, **data)

    def _node(self, name, fn):
        def wrapped(state):
            if self.business.binding() != self.binding['sources']:
                raise DeskError('Workflow source changed during execution.')
            self._event(state, name, 'started')
            try:
                result = fn(state)
            except GraphInterrupt:
                self._event(state, name, 'suspended')
                raise
            except Exception as exc:
                self._event(state, name, 'failed', error=type(exc).__name__)
                raise
            self._event(state, name, 'completed', status=result.get('status'))
            return result
        from observability import traced
        return traced("desk.workflow."+name,{"desk.workflow.node":name})(wrapped)

    def classify(self, s):
        value = Classification.model_validate(self.judge('classify', {'request': s['request']})).model_dump()
        return {'classification': value, 'status': 'running'}

    def fetch(self, s):
        order = self.business.order(s['order_id'])
        if order['customer'] != s['customer'] or order.get('status') in {'Refunded', 'Cancelled'}:
            raise DeskError('Customer/order mismatch or order not refundable.')
        if s.get('payout_account') is not None:
            from guardrails.policy import Authority
            authority=self.authority or Authority(customer=s['customer'])
            authority.refund(order,s['payout_account'])
        money(order['total'])
        if order.get('currency') and order['currency'] != s['currency']:
            raise DeskError('Currency does not match the order.')
        from guardrails.policy import redact
        return {'order': redact(order)}

    def policy(self, s):
        passages = self.business.policies(s)
        if not passages:
            raise DeskError('No policy evidence; refund cannot proceed.')
        value = PolicyResult.model_validate(self.judge('policy', {'request': s['request'], 'requested_amount': s['requested'], 'currency': s['currency'], 'order': s['order'], 'passages': passages})).model_dump()
        if not set(value['citations']) <= {p['id'] for p in passages}:
            raise DeskError('Policy judgement contains unsupported citations.')
        # Canonical POL-010 forbids auto-approval; only an explicit isolated test policy can exercise that branch.
        if not self.business.fixture or not any('SYNTHETIC AUTO BELOW' in p['text'] for p in passages):
            value['human_required'] = True
        return {'policy': value}

    def fraud(self, s):
        value = FraudResult.model_validate(self.judge('fraud', {'request': s['request'], 'order': s['order']})).model_dump()
        return {'fraud': value}

    def compute(self, s):
        amount = money(s['requested'])
        if Decimal(amount)>Decimal(s['order']['total']):
            raise DeskError('Requested amount exceeds paid balance.')
        if not s['policy']['eligible'] or s['fraud']['risk']=='reject':
            route = 'reject'
        elif s['policy']['human_required'] or s['fraud']['risk']=='review' or Decimal(amount)>=Decimal(self.threshold):
            route = 'approval'
        else:
            route = 'refund'
        return {'amount': amount, 'route': route}

    def approval(self, s):
        pending = {'request_id': digest({'run': s['run'], 'order': s['order_id'], 'customer': s['customer'],
            'amount': s['amount'], 'currency': s['currency'], 'binding': self.binding}),
            'order_id': s['order_id'], 'customer': s['customer'], 'amount': s['amount'], 'currency': s['currency']}
        self._event(s, 'approval', 'waiting', **pending)
        decision = interrupt(pending)
        stored = self.store.decision(s['run'], pending['request_id'])
        if not stored or stored != decision:
            raise DeskError('Approval must be recorded through the trusted local decision boundary.')
        amount = stored['amount'] if stored['action']=='edit' else s['amount']
        if Decimal(money(amount))>Decimal(s['amount']):
            raise DeskError('Edited amount exceeds the policy-assessed request ceiling.')
        return {'decision': stored, 'amount': amount, 'pending': pending,
                'route': 'reject' if stored['action']=='reject' else 'refund'}

    def refund(self, s):
        payload = {'order_id': s['order_id'], 'customer': s['customer'], 'amount': s['amount'],
                   'currency': s['currency'], 'ceiling': s['order']['total'],
                   'order_key': digest({'source': self.binding['sources'], 'order': s['order_id'], 'currency': s['currency']})}
        if s.get('payout_account') is not None:
            from guardrails.policy import Authority
            (self.authority or Authority(customer=s['customer'])).refund(self.business.order(s['order_id']),s['payout_account'])
            payload['payout_account']=s['payout_account']
        receipt = self.store.effect(s['run'], 'refund', payload)
        if self.after_refund:
            self.after_refund(receipt)
        return {'refund': receipt, 'revisions': 0}

    def draft(self, s):
        value = {'order_id': s['order_id'], 'currency': s['currency'], 'amount': s['amount'],
                 'receipt': s['refund']['receipt'], 'previous': s.get('draft'), 'feedback': s.get('critique', {}).get('feedback')}
        return {'draft': Draft.model_validate(self.judge('draft', value)).model_dump()}

    def critique(self, s):
        value = Critique.model_validate(self.judge('critique', {'draft': s['draft'], 'revisions': s['revisions'],
            'order_id': s['order_id'], 'currency': s['currency'], 'amount': s['amount'], 'receipt': s['refund']['receipt']})).model_dump()
        body = s['draft']['body']
        if set(re.findall(r'\bMS-\d+\b', body)) != {s['order_id']} or 'mock' not in body.casefold():
            value = {'passed': False, 'feedback': 'Use only the matching order and clearly label the mock refund.'}
        if not all(x in body for x in (s['order_id'], s['amount'], s['currency'], s['refund']['receipt'])):
            value = {'passed': False, 'feedback': 'Include the exact order, currency, amount and mock receipt.'}
        return {'critique': value}

    def revise(self, s):
        return {'revisions': s['revisions']+1}

    def notify(self, s):
        if not s['critique']['passed']:
            raise DeskError('Draft critique failed after at most two revision rounds; no notification.')
        from guardrails.policy import Authority,outgoing
        recipient=s['recipient']
        authority=self.authority or Authority(recipients=(recipient,),domains=(recipient.rsplit('@',1)[-1],))
        outgoing(authority,recipient,s['draft']['subject']+'\n'+s['draft']['body'])
        result = self.store.effect(s['run'], 'notification', {'order_id': s['order_id'], 'recipient': s['recipient'],
            'amount': s['amount'], 'currency': s['currency'], 'refund_receipt': s['refund']['receipt'], **s['draft']})
        return {'notification': result, 'status': 'complete'}

    def reject(self, s):
        return {'status': 'rejected'}

    def graph(self, saver):
        graph = StateGraph(State)
        for name, fn in [('classify', self.classify), ('fetch', self.fetch), ('policy', self.policy),
                         ('fraud', self.fraud), ('compute', self.compute), ('approval', self.approval),
                         ('refund', self.refund), ('draft', self.draft), ('critique', self.critique),
                         ('revise', self.revise), ('notify', self.notify), ('reject', self.reject)]:
            graph.add_node(name, self._node(name, fn), retry_policy=RetryPolicy(initial_interval=.05, backoff_factor=2,
                max_interval=.2, max_attempts=3, jitter=False, retry_on=TransientStepError))
        graph.add_edge(START, 'classify')
        graph.add_conditional_edges('classify', lambda s:'fetch' if s['classification']['intent']=='refund' else 'reject', ['fetch','reject'])
        graph.add_edge('fetch', 'policy'); graph.add_edge('fetch', 'fraud')
        graph.add_edge(['policy', 'fraud'], 'compute')
        graph.add_conditional_edges('compute', lambda s:s['route'], ['approval','refund','reject'])
        graph.add_conditional_edges('approval', lambda s:s['route'], ['refund','reject'])
        graph.add_edge('refund','draft'); graph.add_edge('draft','critique')
        graph.add_conditional_edges('critique', lambda s:'notify' if s['critique']['passed'] or s['revisions']>=2 else 'revise', ['notify','revise'])
        graph.add_edge('revise','draft'); graph.add_edge('notify',END); graph.add_edge('reject',END)
        return graph.compile(checkpointer=saver)

    @contextmanager
    def checkpoint_saver(self):
        if self.checkpoint_factory is not None:
            with self.checkpoint_factory() as saver:yield saver
            return
        db=sqlite3.connect(self.store.path,check_same_thread=False,timeout=5)
        try:
            db.execute('PRAGMA synchronous=FULL')
            yield SqliteSaver(db,serde=JsonPlusSerializer(pickle_fallback=False,allowed_msgpack_modules=[]))
        finally:db.close()

    def invoke(self, run, *, request=None, decision=None, **inputs):
        if not re.fullmatch('[0-9a-f]{32}', run):
            raise DeskError('Run ID must be 32 hexadecimal characters.')
        exclusive = self.lock_factory(run) if self.lock_factory else Journal(self.store.root/'locks', run).exclusive()
        with exclusive, self.checkpoint_saver() as saver:
            self.store.bind(run, self.binding, create=request is not None)
            self.store.assert_settled(run)
            graph = self.graph(saver)
            config = {'configurable': {'thread_id': run}, 'recursion_limit': 40}
            if request is not None:
                if not isinstance(request,str) or not request.strip() or len(request)>10000:
                    raise DeskError('Request must be 1..10000 characters.')
                if not re.fullmatch(r'MS-\d{5}', inputs.get('order_id','')):
                    raise DeskError('Exact order ID required.')
                for key in ('customer','recipient'):
                    if not isinstance(inputs.get(key),str) or not inputs[key].strip() or len(inputs[key])>200:
                        raise DeskError('Explicit customer and local notification recipient required.')
                if not re.fullmatch('[A-Z]{3}', inputs.get('currency','')):
                    raise DeskError('Explicit three-letter currency required; seed orders lack currency metadata.')
                value = {'run': run, 'request': request, 'requested': money(inputs.pop('amount')), **inputs}
            elif decision is not None:
                snapshot = graph.get_state(config)
                interrupts = [i for task in snapshot.tasks for i in task.interrupts]
                if len(interrupts)!=1:
                    raise DeskError('Run has no pending approval.')
                pending = interrupts[0].value
                stored = self.store.decision(run, pending['request_id'])
                if stored != decision:
                    raise DeskError('Decision does not match persisted approval.')
                value = Command(resume=decision)
            else:
                snapshot = graph.get_state(config)
                if not snapshot.values:
                    raise DeskError('No durable checkpoint available.')
                if any(task.interrupts for task in snapshot.tasks):
                    return self.result(snapshot.values, snapshot)
                value = None
            try:
                graph.invoke(value, config, durability='sync')
            except Exception as exc:
                self.store.event(run,'workflow','stopped',error=type(exc).__name__)
                raise
            snapshot = graph.get_state(config)
            return self.result(snapshot.values,snapshot)

    @staticmethod
    def result(values, snapshot):
        value = deepcopy(values)
        interrupts = [i.value for task in snapshot.tasks for i in task.interrupts]
        if interrupts:
            value.update(status='waiting_approval', pending=interrupts[0])
        return value

    def decide(self, run, request_id, action, actor, amount=None):
        pending = self.peek(run)
        old = self.store.decision(run, request_id)
        if pending['status'] != 'waiting_approval':
            if old and old=={'action':action,'actor':actor,'amount':money(amount) if amount is not None else None}:
                return old
            raise DeskError('Run no longer awaits this approval.')
        if pending['pending']['request_id'] != request_id:
            raise DeskError('Stale approval request.')
        if action=='edit' and Decimal(money(amount))>Decimal(pending['amount']):
            raise DeskError('Edited amount cannot exceed the assessed request.')
        return self.store.decide(run,request_id,action,actor,amount)

    def peek(self, run):
        if not re.fullmatch('[0-9a-f]{32}', run):
            raise DeskError('Run ID must be 32 hexadecimal characters.')
        self.store.bind(run, self.binding)
        with self.checkpoint_saver() as saver:
            snapshot = self.graph(saver).get_state({'configurable': {'thread_id': run}})
            if not snapshot.values:
                raise DeskError('No durable checkpoint available.')
            return self.result(snapshot.values, snapshot)
