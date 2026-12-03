"""Actual owned-process termination and later durable resume; zero inference."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from durable_workflows.adapters import Business,ScriptedJudge
from durable_workflows.engine import Workflow
from durable_workflows.store import Store

FIXTURE=Path(__file__).with_name('fixture.json')
INPUTS=dict(request='Please refund this synthetic order.',order_id='MS-91001',customer='C11 Synthetic Customer',amount='600.00',currency='INR',recipient='local@example.invalid')


def worker(args):
    def crash(receipt):
        print(json.dumps({'committed':receipt['receipt']}),flush=True)
        os._exit(73)
    w=Workflow(args.root,Business(FIXTURE),ScriptedJudge(),after_refund=crash if args.child=='effect' else None)
    if args.child=='approval':
        result=w.invoke(args.run,**INPUTS)
        print(json.dumps(result),flush=True)
        # Represents the worker service remaining alive after its task suspended;
        # approval CLI itself already returned, and no decision is polled here.
        time.sleep(120)
    elif args.child=='effect':
        state=w.peek(args.run)
        d=w.decide(args.run,state['pending']['request_id'],'approve','synthetic-later-manager')
        w.invoke(args.run,decision=d)
    else:
        print(json.dumps(w.invoke(args.run)),flush=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--child',choices=['approval','effect','resume']);parser.add_argument('--root');parser.add_argument('--run')
    args=parser.parse_args()
    if args.child:return worker(args)
    folder=Path(__file__).parent/'evidence'/('process-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    rows=[]
    for stage in ['approval','effect']:
        root=folder/stage;run=uuid.uuid4().hex
        if stage=='effect':Workflow(root,Business(FIXTURE),ScriptedJudge()).invoke(run,**INPUTS)
        argv=[sys.executable,'-X','utf8',__file__,'--child',stage,'--root',str(root),'--run',run]
        with (folder/(stage+'-child.txt')).open('w',encoding='utf-8') as log:
            child=subprocess.Popen(argv,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    store=Store(root)
                    ready=any(e['event']=='waiting' for e in store.timeline(run)) if stage=='approval' else bool(store.effects(run))
                    if ready:break
                    if child.poll() is not None:raise RuntimeError('Child exited before durable boundary.')
                    time.sleep(.05)
                else:raise RuntimeError('Child checkpoint deadline exceeded.')
                if stage=='approval':
                    # Wait for sync checkpoint before termination (a waiting event alone precedes it).
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        try:
                            value=Workflow(root,Business(FIXTURE),ScriptedJudge()).peek(run)
                            if value['status']=='waiting_approval':break
                        except Exception:pass
                        time.sleep(.05)
                    else:raise RuntimeError('Durable interrupt checkpoint missing.')
                    child.kill();child.wait(timeout=10)
                else:
                    child.wait(timeout=10)
                    assert child.returncode==73
            finally:
                if child.poll() is None:child.kill();child.wait(timeout=10)
        w=Workflow(root,Business(FIXTURE),ScriptedJudge())
        state=w.peek(run)
        if stage=='approval':
            d=w.decide(run,state['pending']['request_id'],'edit','synthetic-manager-after-restart','450.25')
        else:d=None
        result=w.invoke(run,decision=d) if d else w.invoke(run)
        again=w.invoke(run)
        effects=w.store.effects(run)
        row={'boundary':stage,'child_exit':child.returncode,'status':result['status'],'effects':[r['kind'] for r in effects],
             'amount':result['refund']['amount'],'same_receipt_after_repeat':result['refund']['receipt']==again['refund']['receipt'],
             'events':len(w.store.timeline(run)),'mock':True,'sent':False}
        assert row['status']=='complete' and sorted(row['effects'])==['notification','refund'] and row['same_receipt_after_repeat']
        rows.append(row);print(json.dumps(row),flush=True)
    (folder/'report.json').write_text(json.dumps({'actual_provider_requests':0,'model_decisions':'scripted','observations':rows},indent=2)+'\n',encoding='utf-8')
    print('Evidence: '+str(folder),flush=True)


if __name__=='__main__':main()
