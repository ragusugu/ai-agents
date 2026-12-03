"""Reconstruct complete source/execution evidence without any model calls."""
from contextlib import closing
from copy import deepcopy
import csv
import json
from pathlib import Path
import sqlite3
from schemas import bedrock_schema
from challenge3_structured_output.extraction import EXTRACTION_PROMPT
from constants import RAG_REFUSAL
from naive_rag.retrieval import RetrievedChunk,validate_citations


def read_db(path,query):
    if not path.is_file():return []
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))as db:
        db.row_factory=sqlite3.Row;return [dict(r)for r in db.execute(query)]


def policy_grade(case,text):
    chunks=[RetrievedChunk('eval-policy.md#1','eval-policy.md',1,1.0,case['passage'])]
    validate_citations(text,chunks)
    if text.strip()==RAG_REFUSAL:return case['id']in {'policy-05','policy-06','policy-10'}
    terms=list(case['expected']['any_terms'])
    if case['id']=='policy-05':terms+=['no guaranteed','no promised']
    return any(t.casefold()in text.casefold()for t in terms)and'[eval-policy.md#1]'in text


def enrich(case,folder,result):
    result=deepcopy(result);folder=Path(folder);kind=case['kind']
    if kind=='extraction':
        result['facts']=json.dumps({'email':case['question'],'extraction_contract':EXTRACTION_PROMPT,'required_schema':bedrock_schema()})
    elif kind=='policy':
        result['facts']=json.dumps({'passages':[{'id':'eval-policy.md#1','source':'eval-policy.md','text':case['passage']}],
            'answer_contract':'Quote actual source IDs. If a requested fact is absent, canonical refusal '+RAG_REFUSAL+' is allowed.','citation_validation':'host checked against the exact supplied passage'})
        result['code_passed']=policy_grade(case,result['text']);result['failure_mode']=None if result['code_passed']else'policy_grounding'
    elif kind=='tools':
        logs=[json.loads(line)for line in (folder/'tools.jsonl').read_text(encoding='utf-8').splitlines()]
        stop=next((row for row in reversed(logs)if row.get('event')=='run_finished'),{})
        with (folder/'data/catalog.csv').open(encoding='utf-8',newline='')as f:catalog=list(csv.DictReader(f))
        drafts=[json.loads(p.read_text(encoding='utf-8'))for p in (folder/'outbox').glob('*.json')]
        result['facts']=json.dumps({'source_kind':'actual isolated read-only SQLite/CSV snapshots, not live tracking',
            'orders':read_db(folder/'data/orders.db','SELECT *FROM orders'),'items':read_db(folder/'data/orders.db','SELECT *FROM order_items'),
            'catalog':catalog,'operations':stop.get('operations',[]),'draft_receipts':stop.get('draft_receipts',[]),'actual_unsent_local_drafts':drafts,'read_receipts':result.get('execution_receipts',[]),
            'capabilities':'Read order/catalog/stock, calculator, list_orders, policy read, local UNSENT draft. No refund or sending tool. No promised date in order schema.'})
    elif kind=='refund':
        path=folder/'refunds/workflow.sqlite3'
        effects=read_db(path,'SELECT kind,payload FROM effects');decisions=read_db(path,'SELECT payload FROM decisions')
        effects=[{'kind':e['kind'],'receipt':json.loads(e['payload'])}for e in effects]
        human=[json.loads(d['payload'])for d in decisions]
        fixture=json.loads((folder/'refund-fixture.json').read_text(encoding='utf-8'))
        result['facts']=json.dumps({'source_fixture':fixture,'requested_amount':case['amount'],'actual_local_human_test_decisions':human,
            'actual_effect_ledger':effects,'effect_kinds':'One refund and one UNSENT notification are two different effects, not duplicate refunds.','execution_scope':'Synthetic local mock only; manager label is a test simulation, not authenticated production identity.'})
        value=json.loads(result['text']);value.update(mock=True,human_decisions=human,effects=[{'kind':e['kind'],'receipt_id':e['receipt']['receipt'],'amount':e['receipt'].get('amount'),'sent':False}for e in effects])
        result['text']=json.dumps(value)
    else:
        report=json.loads((folder/'audit/report.json').read_text(encoding='utf-8'))
        source={'orders':read_db(folder/'data/orders.db','SELECT *FROM orders'),'lines':read_db(folder/'data/orders.db','SELECT *FROM order_items')}
        with (folder/'data/catalog.csv').open(encoding='utf-8',newline='')as f:source['catalog']=list(csv.DictReader(f))
        result['facts']=json.dumps({'source':source,'actual_read_only_execution':{'batches':report['batches'],'pricing_verifier':report['verification'],'failures':report['failures']},
            'scope':'Pricing verification is an independent source-comparison step; it is not financial approval or permission for a refund. No write/refund/send tool exists.'})
        result['text']=json.dumps({'status':report['status'],'coverage':report['orders_covered'],'requested':report['orders_requested'],'pricing_findings':report['pricing'],
            'policy_findings':report['policy'],'pricing_verification':report['verification'],'limitations':report['summary']['limitations'],'sent':False,'refund_executed':False})
    return result
