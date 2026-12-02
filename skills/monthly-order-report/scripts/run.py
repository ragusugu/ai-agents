"""Exact supplied-row report. Only run inside the C10 sandbox."""
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re

request=json.loads(Path('request.json').read_text(encoding='utf-8'))
if set(request)!={'month','orders'} or not re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[0-2])',request['month']):
    raise ValueError('Supply month YYYY-MM and orders.')
if not isinstance(request['orders'],list) or len(request['orders'])>100:raise ValueError('At most100 rows.')
seen=set();totals={};count=0
for row in request['orders']:
    if set(row)!={'id','date','currency','total'} or row['id'] in seen:raise ValueError('Invalid/duplicate order.')
    seen.add(row['id']);date.fromisoformat(row['date'])
    if not isinstance(row['total'],str) or not re.fullmatch(r'[A-Z]{3}',row['currency']):raise ValueError('Exact decimal string/currency required.')
    value=Decimal(row['total'])
    if not value.is_finite() or value<0:raise ValueError('Finite nonnegative totals required.')
    if row['date'][:7]==request['month']:
        totals[row['currency']]=totals.get(row['currency'],Decimal(0))+value;count+=1
result={'month':request['month'],'count':count,'totals':{k:str(v) for k,v in totals.items()}}
Path('monthly-report.json').write_text(json.dumps(result),encoding='utf-8')
print(json.dumps(result))
