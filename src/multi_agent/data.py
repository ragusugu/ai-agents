"""Read-only exact source joins and immutable opaque artefacts."""
from contextlib import closing
from decimal import Decimal
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid
from context_engineering.artifacts import atomic_write,encode
from model import DeskError

ROOT=Path(__file__).resolve().parents[2]


class Corpus:
    def __init__(self,data_dir=None,period='seed'):
        self.root=Path(data_dir or ROOT/'data').resolve()
        match=re.fullmatch(r'(\d{4})-Q([1-4])',period)
        if period=='seed':
            start,end='0000-01-01','9999-12-31'
        elif match:
            year,quarter=map(int,match.groups());start=f'{year}-{(quarter-1)*3+1:02d}-01'
            end=f'{year+1}-01-01' if quarter==4 else f'{year}-{quarter*3+1:02d}-01'
        else:raise DeskError('Select seed explicitly for the complete historical corpus, or YYYY-Q1..Q4.')
        self.period=period
        files=[self.root/'orders.db',self.root/'catalog.csv',*sorted((self.root/'policies').glob('*.md'))]
        self.fingerprints={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        with (self.root/'catalog.csv').open(encoding='utf-8',newline='') as f:
            catalog={r['sku']:r['unit_price'] for r in csv.DictReader(f)}
        with closing(sqlite3.connect((self.root/'orders.db').as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            self.orders=[dict(r) for r in db.execute('SELECT order_id,customer,status,order_date,ship_date,delivered_date FROM orders WHERE order_date>=? AND order_date<? ORDER BY order_id',(start,end))]
            items=[dict(r) for r in db.execute("SELECT order_id,line_id,sku,quantity,printf('%.2f',unit_price) charged_price,printf('%.2f',line_total) line_total FROM order_items ORDER BY order_id,line_id")]
        ids={r['order_id'] for r in self.orders}
        self.lines=[r|{'catalog_price':catalog[r['sku']]} for r in items if r['order_id'] in ids]
        self.policies={p.name:p.read_text(encoding='utf-8') for p in sorted((self.root/'policies').glob('*.md'))}
        if not self.orders:raise DeskError('No orders in the selected quarter; historical seed is not current last quarter.')

    def batch(self,start,count):
        orders=self.orders[start:start+count];ids={r['order_id'] for r in orders}
        return {'period':self.period,'orders':orders,'lines':[r for r in self.lines if r['order_id'] in ids],'policies':self.policies}

    def unchanged(self):
        if any(hashlib.sha256(Path(p).read_bytes()).hexdigest()!=v for p,v in self.fingerprints.items()):
            raise DeskError('Audit sources changed during execution.')


class Artifacts:
    def __init__(self,root):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True);self.allowed={}

    def put(self,value,prefix='batch'):
        raw=encode(value);handle=prefix+'-'+uuid.uuid4().hex
        path=self.root/(handle+'.json');atomic_write(path,raw)
        ref={'handle':handle,'sha256':hashlib.sha256(raw).hexdigest()}
        self.allowed[handle]=ref['sha256'];return ref

    def get(self,ref):
        if set(ref)!={'handle','sha256'} or ref['handle'] not in self.allowed or self.allowed[ref['handle']]!=ref['sha256']:
            raise DeskError('Unknown or changed audit artefact handle.')
        path=self.root/(ref['handle']+'.json')
        if path.is_symlink() or not path.is_file() or path.stat().st_size>200000:
            raise DeskError('Linked/missing/oversized audit artefact.')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise DeskError('Audit artefact hash mismatch.')
        return json.loads(raw)


def pricing_payload(batch):
    return {'period':batch['period'],'lines':[{k:r[k] for k in ('order_id','line_id','sku','charged_price','catalog_price')} for r in batch['lines']]}


def policy_payload(batch):
    return {'period':batch['period'],'orders':batch['orders'],'policies':batch['policies'],
            'limitations':'No return-request/condition, payment approval, shipping charges/weight or negotiated contract records exist. Missing facts are unknown, not violations.'}


def check_pricing(report,batch):
    source={r['line_id']:r for r in batch['lines']};seen=set()
    for f in report['pricing']:
        row=source.get(f['line_id'])
        if not row or f['line_id'] in seen or any(f[k]!=row[k] for k in ['order_id','sku']) or any(Decimal(f[k])!=Decimal(row[k]) for k in ['charged_price','catalog_price']) or Decimal(row['charged_price'])==Decimal(row['catalog_price']):
            raise DeskError('Specialist reported an unsupported/duplicate pricing finding.')
        seen.add(f['line_id'])
    return report


def check_policy(report,batch):
    ids={r['order_id'] for r in batch['orders']}
    if any(f['order_id'] not in ids or f['policy_source'] not in batch['policies'] for f in report['policy']):
        raise DeskError('Policy finding references an unseen order or policy.')
    return report
