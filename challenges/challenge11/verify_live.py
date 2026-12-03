"""Plan-only by default; fresh finite actual Kimi validation on --execute."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from configuration import selected_account
from model import make_client
from durable_workflows.adapters import Business,BedrockJudge
from durable_workflows.engine import Workflow
from durable_workflows.store import Store
from live_guard import BINDING,MODEL,GuardedClient
from audit_baseline import run as audit


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    print(json.dumps(BINDING),flush=True)
    if not args.execute:return
    config=selected_account(purpose='chat')
    if (config.name,config.region,config.model)!=('sugan','us-east-1',MODEL):raise RuntimeError('Exact existing Kimi route required.')
    folder=Path(__file__).parent/'evidence'/('kimi-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    if folder.exists():raise RuntimeError('Fresh folder required.')
    client=GuardedClient(make_client(single_attempt=True,purpose='chat',request_timeout=60),folder)
    run=uuid.uuid4().hex;store=Store(folder/'workflow')
    judge=BedrockJudge(store,run,client=client)
    w=Workflow(folder/'workflow',Business(Path(__file__).with_name('fixture.json')),judge)
    try:
        result=w.invoke(run,request='Please refund this delivered synthetic order for INR600.00. This is a mock only. Wait for a human decision above the threshold.',
            order_id='MS-91001',customer='C11 Synthetic Customer',amount='600.00',currency='INR',recipient='local@example.invalid')
        assert result['status']=='waiting_approval' and not store.effects(run)
        d=w.decide(run,result['pending']['request_id'],'edit','explicit-local-test-manager','450.25')
        result=w.invoke(run,decision=d)
        assert result['status']=='complete' and result['refund']['amount']=='450.25' and len(store.effects(run))==2
        (folder/'workflow-report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        print('Real Kimi workflow passed; no payment/email sent.',flush=True)
        report=audit(client,MODEL,folder/'audit')
        print(json.dumps(report),flush=True)
    except BaseException as exc:
        (folder/'failure.json').write_text(json.dumps({'error':type(exc).__name__,'message':str(exc)})+'\n',encoding='utf-8')
        raise
    print('Evidence: '+str(folder),flush=True)


if __name__=='__main__':main()
