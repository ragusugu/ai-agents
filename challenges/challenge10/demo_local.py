"""Actual durable approval/owned-process kill/resume; scripted model, no inference."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from support import ROOT,Fixture,call,response,transport,policy
from agent_loop.engine import run
from agent_loop.limits import Limits
from context_engineering.artifacts import atomic_write,encode
from harness.journal import Journal
from harness.policy import Policy
from harness.runtime import HarnessRegistry,Verifier
from harness.sandbox import Sandbox
from harness.skills import Skills
from unittest.mock import patch


def trial(folder,*,resume=False,crash=False,amount='6000',early_notice=False):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    identity=folder/'session.json'
    identifier=json.loads(identity.read_text())['id'] if resume else None
    journal=Journal(folder/'sessions',identifier)
    atomic_write(identity,encode({'id':journal.id}))
    fixture=Fixture(folder/'fixture')
    refs=ROOT/'challenges/challenge10/fixtures/orders.json'
    limits=Limits(8,60,10000)
    def halt(call,result):
        if crash and call['name']=='fixture__refund':
            atomic_write(folder/'kill-ready.json',encode({'pid':os.getpid(),'committed_call':call['toolUseId']}))
            while True:time.sleep(0.05)
        return result
    with journal.exclusive(),patch('boto3.client',side_effect=AssertionError('NO PROVIDER')), \
            patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')):
        journal.bind({'question':'C10 synthetic refund/local notice','limits':asdict(limits),'amount':amount})
        registry=HarnessRegistry(fixture,journal,Policy(policy()),Skills(ROOT/'skills'),
            Sandbox(folder/'work',None,event=journal.append),'No email sending. Verify before done.',
            Verifier(refs,fixture.folder,False),post_hooks=[halt])
        if resume:
            state=journal.checkpoint()
            items=[response(call('fixture__draft_notice',identifier='notice_after')),
                   response(call('harness_verify',identifier='verify')),response()]
        else:
            state=None
            items=([response(call('fixture__draft_notice',identifier='notice_before'))] if early_notice else [])
            items += [response(call('fixture__refund',{'order_id':'MS-91001','amount':amount},'refund')),
                      response(call('harness_verify',identifier='verify')),response()]
        result=run('C10 synthetic refund/local notice',client=None,model='us.moonshotai.kimi-k3.1',
            limits=limits,registry=registry,transport=transport(*items),resume_state=state)
        result['session_id']=journal.id
        atomic_write(folder/('resumed.json' if resume else 'initial.json'),encode(result))
        return result,journal


def approve(journal,request):
    with journal.exclusive():journal.decide(request,'approve','manager_simulated_later')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child');parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.child:
        result,_=trial(Path(args.child),resume=args.resume,crash=not args.resume,amount='100')
        print(json.dumps({'accepted':result['accepted'],'steps':result['model_attempts_reserved']}),flush=True)
        return 0 if result['accepted'] else 1
    folder=Path(__file__).parent/'evidence'/('local-'+uuid.uuid4().hex[:12]);folder.mkdir(parents=True)
    delayed=folder/'delayed'
    started=time.monotonic();first,journal=trial(delayed)
    suspended_s=time.monotonic()-started
    assert first['status']=='waiting_approval' and not first['accepted']
    assert json.loads((delayed/'fixture/effects.json').read_text())==[]
    approve(journal,first['approval_request'])
    later,_=trial(delayed,resume=True)
    assert later['accepted'] and later['model_attempts_reserved']==4
    trials=[]
    for index in range(10):
        case=folder/('order-'+str(index+1));before,j=trial(case,early_notice=index%2==0)
        assert before['status']=='waiting_approval'
        approve(j,before['approval_request']);after,_=trial(case,resume=True)
        assert after['accepted']
        rows=j.read();effects=[r for r in rows if r['event']=='tool_committed' and r['effect']=='write']
        approval=next(r['sequence'] for r in rows if r['event']=='approval_decision')
        assert [r['tool'] for r in effects]==['fixture__refund','fixture__draft_notice']
        assert approval<effects[0]['sequence']<effects[1]['sequence']
        trials.append({'trial':index+1,'early_notice_requested':index%2==0,
            'order':[r['tool'] for r in effects],'approval_sequence':approval,
            'effect_sequences':[r['sequence'] for r in effects],
            'dependency_blocks':sum(r['event']=='dependency_blocked' for r in rows),
            'steps':after['model_attempts_reserved'],'event_log':str(j.path)})
    crash=folder/'kill';crash.mkdir()
    with (crash/'child.txt').open('w',encoding='utf-8') as output:
        child=subprocess.Popen([sys.executable,'-X','utf8',__file__,'--child',str(crash)],stdout=output,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+15
            while not (crash/'kill-ready.json').exists() and child.poll() is None and time.monotonic()<deadline:time.sleep(0.05)
            assert (crash/'kill-ready.json').exists(),'child never reached committed receipt boundary'
            if os.name=='nt':
                termination=subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,text=True,timeout=10)
                tool_exit=termination.returncode
            else:child.kill();tool_exit=0
            killed_exit=child.wait(timeout=10)
            assert killed_exit!=0,'not a forced termination'
        finally:
            if child.poll() is None:child.kill();child.wait(timeout=5)
    restored=subprocess.run([sys.executable,'-X','utf8',__file__,'--child',str(crash),'--resume'],
        capture_output=True,text=True,timeout=30)
    (crash/'resume.txt').write_text(restored.stdout+restored.stderr,encoding='utf-8')
    assert restored.returncode==0,restored.stderr
    effects=json.loads((crash/'fixture/effects.json').read_text())
    result=json.loads((crash/'resumed.json').read_text())
    assert result['accepted'] and len([r for r in effects if r['tool']=='fixture__refund'])==1
    report={'attribution':'actual filesystem/process termination/OS locks/durable approval; scripted model choices; zero inference',
        'actual_provider_requests':0,'delayed':{'first_status':first['status'],'first_invocation_seconds':suspended_s,
            'later_accepted':later['accepted'],'later_steps':later['model_attempts_reserved'],
            'elapsed_day_simulated':True,'manager_identity':'local label only'},
        'ten_trials':trials,'kill':{'termination_tool_exit':tool_exit,'child_exit':killed_exit,
            'resume_exit':restored.returncode,'accepted':result['accepted'],'model_steps':result['model_attempts_reserved'],
            'refund_effect_count':1,'all_effects':effects,'boundary':'after durable receipt before post-tool return'},
        'sandbox_isolation':'blocked: no installed container runtime; not replaced by host code execution'}
    atomic_write(folder/'report.json',encode(report));print(json.dumps(report,indent=2),flush=True)
    print('Evidence: '+str(folder.resolve()),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
