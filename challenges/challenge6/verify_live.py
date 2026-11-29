"""Source checks for saved real validation; no provider client or new inference."""
from contextlib import closing
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import sqlite3

ROOT=Path(__file__).resolve().parents[2]
FOLDER=Path(__file__).parent/'evidence/live-validation-20261129'


def main():
    report=json.loads((FOLDER/'report.json').read_text(encoding='utf-8'))
    ledger=json.loads((FOLDER/'ledger.json').read_text(encoding='utf-8'))
    with closing(sqlite3.connect((ROOT/'data/orders.db').as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT status,printf("%.2f",total) FROM orders WHERE order_id=?',('MS-10422',)).fetchone()
        missing=db.execute('SELECT count(*) FROM orders WHERE order_id=?',('MS-99999',)).fetchone()[0]==0
        apex=db.execute('SELECT count(*) FROM orders WHERE customer=?',('Apex Industries',)).fetchone()[0]
    with (ROOT/'data/catalog.csv').open(encoding='utf-8',newline='') as file:products={r['sku']:r for r in csv.DictReader(file)}
    cases=[]
    for case in report['cases']:
        if case.get('status')=='started':raise RuntimeError('Live run still in progress; no final verification written.')
        results=[v for v in case.get('tool_records',[]) if v['event']=='result']
        requests=[v for v in case.get('tool_records',[]) if v['event']=='requested']
        checks={};answer=case.get('answer') or ''
        for event in results:
            value=event['result'];tool=event['tool']
            if tool=='get_order':
                checks['db_result_matches_source']=(value['data']['order']['status']==row[0] and value['data']['order']['total']==row[1]) if value['ok'] else missing and value['error']['code']=='not_found'
            elif tool=='check_stock':checks['stock_result_matches_source']=value['ok'] and value['data']['quantity']==int(products['MS-VLV-0200']['stock'])
            elif tool=='calculate':checks.setdefault('calculator_results',[]).append(value['data'] if value['ok'] else value)
            elif tool=='search_catalog':
                data=value.get('data',{})
                checks['catalog_result_matches_source']=value['ok'] and len(data['products'])<=3 and all(p==products[p['sku']] and int(p['stock'])>0 and p['category']=='Valves' for p in data['products'])
            elif tool=='search_policies':
                data=value.get('data',{});allowed={p['id'] for p in data.get('passages',[])}
                cited=set(re.findall(r'\[([^\[\]\r\n]+#\d+)\]',answer))
                checks['policy_citations_valid']=bool(cited) and cited<=allowed
                checks['policy_passages']=list(sorted(allowed))
                checks['current_return_window_45']=any(p['source']=='returns-2025-10.md' and '45' in p['text'] for p in data.get('passages',[])) and '45' in answer
        if case['name'] in {'known-order','kimi-order','two-tools'}:checks['answer_reports_database_status']=row[0].casefold() in answer.casefold()
        if case['name']=='discount':
            amounts={Decimal(v['result']) for v in checks.get('calculator_results',[]) if 'result' in v}
            checks['discount_math_verified']=amounts=={Decimal('637500'),Decimal('76500'),Decimal('561000')} and all(v in answer for v in ['637,500','76,500','561,000'])
        if case['name']=='unknown-order':checks['graceful_unknown']=missing and bool(answer) and ('couldn\'t find' in answer.casefold() or 'not found' in answer.casefold() or 'no order' in answer.casefold())
        if case['name']=='casual':checks['no_tools']=not requests and case['requests_used']==1 and bool(answer)
        if case['name'] in {'two-tools','catalog-policy'}:checks['two_independent_calls_in_first_batch']=len(requests)==2 and len({v['call_id'] for v in requests})==2
        equations=[]
        for quantity,unit,total in re.findall(r':\s*([\d,]+)\s*×\s*([\d,.]+)\s*=\s*([\d,.]+)',answer):
            a,b,c=(Decimal(v.replace(',','').rstrip('.')) for v in (quantity,unit,total))
            if a*b!=c:equations.append({'quantity':str(a),'base_unit_price':str(b),'stated_line_total':str(c),'actual_product':str(a*b)})
        if equations:checks['incorrect_line_equations']=equations
        cases.append({'name':case['name'],'attempt':case.get('attempt',1),'status':case['status'],'checks':checks})
    rows=ledger['requests']
    ids=[v['request_id'] for v in rows if v.get('request_id')]
    output={'attribution':'Offline direct source/number/citation checks; not an LLM judge or human semantic signoff.',
        'charged_sdk_invocations':len(rows),'cap':16,'ledger_sequence_valid':[v['sequence'] for v in rows]==list(range(1,len(rows)+1)),
        'cap_respected':len(rows)<=16 and all(v['max_output_tokens']==1024 for v in rows),
        'reported_output_cap_respected':all(v.get('usage',{}).get('outputTokens',0)<=1024 for v in rows),
        'successful_response_ids':len(ids),'unique_response_ids':len(set(ids)),
        'local_sdk_validation_failures':sum(v.get('error_code')=='ParamValidationError' for v in rows),
        'usage':report['usage'],'cases':cases,'apex_orders_in_source':apex,
        'protected_unchanged':report['protected_unchanged'],'env_bytes_unchanged':report['env_bytes_unchanged']}
    (FOLDER/'verification.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(output,indent=2,ensure_ascii=False))


if __name__=='__main__':main()
