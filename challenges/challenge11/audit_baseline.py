"""Read-only 500-order sequential single-context Break It baseline."""
from contextlib import closing
from decimal import Decimal
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))

AUDIT_QUESTION='Audit all 500 orders from last quarter. Find pricing mismatches against the catalog and policy violations, and summarise by customer.'
PROMPT='You are one Desk auditor working sequentially in ONE conversation. Audit every supplied row in the current batch. Prior batch reports are context only. Compare charged BASE UNIT price with catalog BASE UNIT price; discounts affect line totals, never excuse base-price differences. Return compact JSON only: {"pricing":[{"order_id":"...","line_id":"...","sku":"...","charged_price":"...","catalog_price":"..."}],"policy":[{"order_id":"...","policy":"...","reason":"..."}],"limitations":["..."]}. Include all price mismatches in this batch, no normal lines. Policy claims require actual supplied policy and facts, otherwise state missing evidence. Never modify data or issue a refund. Do not reproduce customer details unnecessarily.'


def batches():
    data=ROOT/'data'
    with (data/'catalog.csv').open(encoding='utf-8',newline='') as f:
        catalog={r['sku']:r['unit_price'] for r in csv.DictReader(f)}
    with closing(sqlite3.connect((data/'orders.db').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        orders=[dict(r) for r in db.execute('SELECT order_id,customer,status,order_date,delivered_date FROM orders ORDER BY order_id')]
        items=[dict(r) for r in db.execute("SELECT order_id,line_id,sku,quantity,printf('%.2f',unit_price) charged_price FROM order_items ORDER BY order_id,line_id")]
    for item in items:item['catalog_price']=catalog[item['sku']]
    assert len(orders)==500
    # Seed covers July-September2025; anchor 'last quarter' explicitly, never today's quarter.
    policies={p.name:p.read_text(encoding='utf-8') for p in sorted((data/'policies').glob('*.md'))}
    pages=[]
    for start in range(0,len(orders),50):
        subset=orders[start:start+50];ids={r['order_id'] for r in subset}
        pages.append({'ordinal':start//50+1,'period':'2025-Q3 synthetic seed quarter; not current last quarter',
            'orders':subset,'lines':[r for r in items if r['order_id'] in ids], 'policies':policies})
    return pages


def run(client,model,folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    history=[];reports=[];compactions=0;started=time.perf_counter()
    pages=batches()
    for page in pages:
        content=json.dumps({'question':AUDIT_QUESTION,'batch':page},ensure_ascii=False,separators=(',',':'))
        message={'role':'user','content':[{'text':content}]}
        payload={'modelId':model,'system':[{'text':PROMPT}],'messages':history+[message],'inferenceConfig':{'maxTokens':1024}}
        while len(json.dumps(payload,ensure_ascii=False).encode('utf-8'))>63000 and history:
            # Exact extractive compaction: retain prior model report only, not past raw rows.
            history=history[2:];payload['messages']=history+[message];compactions+=1
        if len(json.dumps(payload,ensure_ascii=False).encode('utf-8'))>63000:
            raise RuntimeError('Complete batch/policies exceed finite input allowance; preserve failure, do not truncate unseen rows.')
        t=time.perf_counter();response=client.converse(**payload)
        text=''.join(b.get('text','') for b in response['output']['message']['content'])
        row={'batch':page['ordinal'],'elapsed_s':time.perf_counter()-t,'usage':response.get('usage'),'stop':response.get('stopReason'),
             'input_bytes':len(json.dumps(payload,ensure_ascii=False).encode('utf-8')),'text':text}
        reports.append(row);(folder/'batches.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
        if response.get('stopReason')!='end_turn':raise RuntimeError('Incomplete audit response; no repair/retry allowance.')
        row['report']=json.loads(text)
        history+=[message,{'role':'assistant','content':[{'text':text}]}]
        print(json.dumps({'batch':page['ordinal'],'pricing':len(row['report']['pricing']),'elapsed_s':row['elapsed_s']}),flush=True)
    planted=json.loads((ROOT/'data/pricing_mismatches.json').read_text())
    expected={(r['order_id'],r['line_id']) for r in planted}
    actual={(r['order_id'],r['line_id']) for p in reports for r in p['report']['pricing']}
    all_lines={r['line_id']:r for page in pages for r in page['lines']}
    invalid=[]
    for p in reports:
        for f in p['report']['pricing']:
            r=all_lines.get(f.get('line_id'))
            if not r or r['order_id']!=f.get('order_id') or any(Decimal(r[k])!=Decimal(f[k]) for k in ('charged_price','catalog_price')) or Decimal(r['charged_price'])==Decimal(r['catalog_price']):invalid.append(f)
    samples={}
    for n in [3,300]:
        order=pages[(n-1)//50]['orders'][(n-1)%50]['order_id']
        samples[str(n)]={'order_id':order,'planted':sum(k[0]==order for k in expected),'reported':sum(k[0]==order for k in actual)}
    report={'question':AUDIT_QUESTION,'period':'synthetic2025-Q3 (all500 seed orders); relative current-quarter request cannot be satisfied by this historical corpus',
        'orders':500,'wall_s':time.perf_counter()-started,'provider_requests':len(reports),'compactions':compactions,
        'reported_usage':{k:sum(p['usage'].get(k,0) for p in reports) for k in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens']},
        'planted':len(expected),'found':len(expected&actual),'missed':sorted(expected-actual),'false_positives':sorted(actual-expected),'invalid_details':invalid,
        'samples':samples,'policy_findings':sum(len(p['report']['policy']) for p in reports),
        'limitations':['Policy violation recall lacks human ground truth; missing warehouse/approval/payment facts cannot be inferred.','Fixed50-order sequential chain, not autonomous tool-choice benchmark.','Context compaction removes previous raw batches; model reports remain as available within byte allowance.']}
    (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report
