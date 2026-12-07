"""Owned local scripted Desk stack: python -m production.local start|status|stop.

Does not install software, provision cloud resources, invoke a model, replace
credentials, or stop foreign processes. Existing local database bootstrap is a
separate explicit operation. This launcher is never production authentication.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

import httpx
import psycopg
import redis
from context_engineering.artifacts import atomic_write
from guardrails.mcp import create_review
from identity import Principal
from mcp_client.config import MCPConfig,ServerConfig
from mcp_client.connections import Connections
from model import DeskError
from production.bootstrap import read_env
from production.mcp_auth import DelegatedMCPAuth
from production.store import j
from service_configuration import Settings

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'.desk/c15';STATE=BASE/'local-services.json'
ROLES=(('mcp1','mcp',8872),('mcp2','mcp',8873),('balancer','balancer',8874),('gateway','gateway',8871),('api1','api',8870),('api2','api',8876),('worker1','worker',None),('worker2','worker',None))


def safe(path):
    if path.is_symlink() or path.is_junction():raise DeskError('Local lifecycle files cannot be links.')
    return path


def read_state():
    if not safe(STATE).exists():return None
    value=json.loads(STATE.read_text(encoding='utf-8'))
    if value.get('workspace')!=str(ROOT) or value.get('mode')!='scripted':raise DeskError('Lifecycle manifest belongs to a different workspace/mode.')
    return value


def owned(row):
    pid=row.get('pid');nonce=row.get('instance')
    if type(pid)is not int or not isinstance(nonce,str) or len(nonce)!=32:return False
    if os.name=='nt':
        command='Get-CimInstance Win32_Process -Filter "ProcessId='+str(pid)+'" | Select-Object -ExpandProperty CommandLine'
        result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],capture_output=True,text=True,timeout=10,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        text=result.stdout if result.returncode==0 else ''
    else:
        try:text=Path('/proc')/str(pid)/'cmdline';text=text.read_bytes().decode().replace('\0',' ')
        except (OSError,UnicodeError):return False
    return nonce in text and 'production' in text and '--instance' in text


def publish(value):atomic_write(safe(STATE),json.dumps(value,indent=2).encode('utf-8'))


def seed():
    # Operator-only local fixtures. No endpoint can create these memberships,
    # and production JWT verification never accepts this development signer.
    settings=Settings.load(BASE/'api.env');subject='sugan-local-desk-review'
    p=Principal(user=hashlib.sha256((settings.issuer+'|'+subject).encode()).hexdigest(),
        tenant=str(uuid.uuid5(uuid.NAMESPACE_URL,str(ROOT)+'#sugan-local-review')),
        customer='Synthetic review customer',refund_account='LOCAL-MOCK-ACCOUNT',recipients=('customer@example.test',),domains=('example.test',),
        scopes=frozenset({'chat','jobs:create','orders:read','catalog:read','documents:read','documents:write','memory:read','memory:write',
            'extraction:run','refunds:request','approvals:write','metrics:read','costs:read','eval:read'}))
    admin=read_env(BASE/'admin.env')['DESK_DATABASE_URL']
    with psycopg.connect(admin,autocommit=True) as c:
        old=c.execute('SELECT user_id FROM sugan_memberships WHERE tenant_id=%s AND user_id=%s',(p.tenant,p.user)).fetchone()
        if not old:
            c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,tenant_name,scopes,customer,refund_account,recipients,domains) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',
                (p.tenant,p.user,'Synthetic local review',list(p.scopes),p.customer,p.refund_account,list(p.recipients),list(p.domains)))
        c.execute('INSERT INTO sugan_orders(tenant_id,id,data) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',
            (p.tenant,'MS-10422',j({'order_id':'MS-10422','customer':p.customer,'status':'Delayed','total':'900.25','currency':'INR',
                'delivery_date':None,'refund_account':p.refund_account,'items':[]})))
        from advanced_rag.catalog import load_catalog
        _,rows=load_catalog(ROOT/'data/catalog.csv')
        for row in rows:c.execute('INSERT INTO sugan_catalog(tenant_id,sku,data) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',(p.tenant,row['sku'],j(row)))
    profiles={'endpoint':'http://127.0.0.1:8870','profiles':{'review':subject}}
    file=safe(BASE/'local-identities.json')
    if file.exists() and json.loads(file.read_text())!=profiles:raise DeskError('Different local identity profiles exist; preserved without replacement.')
    if not file.exists():atomic_write(file,json.dumps(profiles).encode('utf-8'))
    return p


def check_prerequisites():
    for role in ('api','worker','gateway','mcp'):
        cfg=Settings.load(safe(BASE/(role+'.env')),component=role)
        if cfg.environment!='local' or cfg.provider_mode!='scripted':raise DeskError('This launcher only starts explicit local scripted settings, never a paid provider.')
    cfg=Settings.load(BASE/'api.env')
    with psycopg.connect(cfg.database_url,connect_timeout=3) as c:c.execute('SELECT 1')
    cache=redis.Redis.from_url(cfg.redis_url,socket_timeout=2,socket_connect_timeout=2)
    try:cache.ping()
    finally:cache.close()
    for _,_,port in ROLES:
        if port:
            with socket.socket() as listener:
                try:listener.bind(('127.0.0.1',port))
                except OSError:raise DeskError('Local port '+str(port)+' is occupied; no existing listener was stopped.') from None


def wait_health(port,component,process):
    deadline=time.monotonic()+25
    with httpx.Client(timeout=2,trust_env=False) as client:
        while time.monotonic()<deadline and process.poll() is None:
            try:
                r=client.get('http://127.0.0.1:'+str(port)+('/mcp' if component=='mcp' else '/health'))
                if (component=='mcp' and r.status_code in {401,405,406}) or (component!='mcp' and r.status_code==200):return
            except httpx.HTTPError:pass
            time.sleep(.15)
    raise DeskError('Owned '+component+' did not become ready; inspect its ignored local log.')


def start():
    current=read_state()
    if current and any(owned(row) for row in current['processes']):
        status();return
    check_prerequisites();p=seed();log=safe(BASE/'services');log.mkdir(exist_ok=True)
    value={'workspace':str(ROOT),'mode':'scripted','started_at':time.time(),'tenant':p.tenant,'processes':[]}
    publish(value)
    # No AWS credentials, proxy routes or ambient DESK overrides are inherited.
    environment={k:v for k,v in os.environ.items() if not k.startswith(('AWS_','DESK_'))}
    environment.update(PYTHONPATH=str(ROOT/'src'),PYTHONDONTWRITEBYTECODE='1',AWS_EC2_METADATA_DISABLED='true')
    review=BASE/'local-mcp-review.json'
    try:
        for name,component,port in ROLES:
            nonce=uuid.uuid4().hex;stop_file=log/(nonce+'.stop')
            args=[sys.executable,'-B','-X','utf8','-m','production','--component',component,'--env',str(BASE/((component if component!='balancer' else 'mcp')+'.env')),
                '--instance',nonce,'--stop-file',str(stop_file)]
            if port:args+=['--port',str(port)]
            if component=='balancer':args+=['--targets','http://127.0.0.1:8872/mcp','http://127.0.0.1:8873/mcp']
            if component=='worker':args+=['--mcp-review',str(review),'--tenant',p.tenant]
            file=log/(name+'-'+nonce+'.log')
            with file.open('xb') as stream:
                process=subprocess.Popen(args,cwd=ROOT,env=environment,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            value['processes'].append({'name':name,'component':component,'port':port,'pid':process.pid,'instance':nonce,'log':str(file)})
            publish(value)
            if port:wait_health(port,component,process)
            else:
                time.sleep(.3)
                if process.poll() is not None:raise DeskError('Owned worker exited during startup.')
            if component=='balancer':
                # Operator source review of the exact server/closed read schemas,
                # separate from runtime agent discovery or model permissions.
                from production.mcp_service import DEFINITIONS
                cfg=MCPConfig(version=1,servers={'tenant':ServerConfig(transport='streamable-http',url='http://127.0.0.1:8874/mcp',trusted=True)})
                signer=Settings.load(BASE/'worker.env',component='worker').internal_key
                with Connections(cfg,http_auth={'tenant':DelegatedMCPAuth(p,signer,'http://127.0.0.1:8874/mcp')}) as conn:
                    create_review(cfg,conn.discovery,{'tenant':list(DEFINITIONS)},review)
        status()
    except BaseException:
        stop();raise


def stop():
    value=read_state()
    if not value:print('No owned local service manifest.');return
    rows=[r for r in value['processes'] if owned(r)]
    for row in rows:atomic_write(safe(BASE/'services'/(row['instance']+'.stop')),b'stop\n')
    deadline=time.monotonic()+20
    while time.monotonic()<deadline and any(owned(r) for r in rows):time.sleep(.3)
    remaining=[r['name'] for r in rows if owned(r)]
    if remaining:raise DeskError('Stop requested; still active: '+','.join(remaining)+'. No unrelated process was stopped.')
    print('Owned application processes stopped; databases, data, credentials and logs preserved.')


def status():
    value=read_state()
    if not value:print('Local stack has not been started.');return
    for row in value['processes']:print(row['name']+' · '+('running' if owned(row) else 'stopped')+(' · 127.0.0.1:'+str(row['port']) if row['port'] else ''))
    print('Local synthetic/scripted review only; no live model quality or Azure deployment claim.')
    print('API · http://127.0.0.1:8870')
    print('Sign in: .\\desk.cmd service login --endpoint http://127.0.0.1:8870 --local-profile review')
    print('Conversation: .\\desk.cmd chat')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('start','status','stop'))
    args=parser.parse_args(argv);{'start':start,'status':status,'stop':stop}[args.action]()
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except DeskError as exc:print(str(exc));raise SystemExit(1)
    except Exception as exc:print('Local lifecycle check failed: '+type(exc).__name__+'. Preserved data/logs; no automatic model fallback.');raise SystemExit(1)
