"""Predeclared50-session acceptance with real HTTP/PG and two worker processes.

Scripted native responses only: this measures local service control/throughput,
not Kimi latency or multi-host availability. Enable DESK_C15_LOAD=1 explicitly.
"""
import asyncio
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid

import httpx
import jwt
import psycopg
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import test_agent_service as support
from production.api import create_app
from production.bootstrap import read_env,write_env
from production.store import Store
from service_configuration import Settings
from service_support import HTTPServer


def percentile(values,fraction):return sorted(values)[max(0,__import__('math').ceil(len(values)*fraction)-1)]


class LoadProcess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_LOAD')!='1':raise unittest.SkipTest('Explicit50-session/process load gate; no inference.')
    def test_fifty_authenticated_sessions_two_api_and_worker_replicas(self):
        stack=support.AgentService();stack.setUp();self.addCleanup(stack.doCleanups)
        api=Settings.load(ROOT/'.desk/c15/api.env')
        second=HTTPServer(create_app(replace(api,root=stack.root/'api2')));self.addCleanup(second.close)
        endpoints=[str(stack.client.base_url).rstrip('/'),second.url]
        children=[]
        def stop():
            for process,marker,stream in children:marker.write_text('stop')
            for process,marker,stream in children:
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                stream.close()
        self.addCleanup(stop)
        for i in range(2):
            cfg=read_env(ROOT/'.desk/c15/worker.env')
            cfg.update(DESK_MCP_URL=stack.balancer.url+'/mcp',DESK_MCP_REVIEW=str(stack.review),
                DESK_GATEWAY_URL=stack.worker.settings.gateway_url,DESK_RUNTIME_ROOT=str(stack.root/('worker'+str(i))),
                DESK_WORKER_CONCURRENCY='2',DESK_LEASE_SECONDS='5')
            file=stack.root/('worker'+str(i)+'.env');write_env(file,cfg)
            nonce=uuid.uuid4().hex;marker=stack.root/(nonce+'.stop');stream=(stack.root/('worker'+str(i)+'.log')).open('wb')
            env={k:v for k,v in os.environ.items() if not k.startswith(('DESK_','AWS_'))}
            env.update(PYTHONPATH=str(ROOT/'src'),DESK_REQUIRE_GATEWAY='1',AWS_EC2_METADATA_DISABLED='true')
            process=subprocess.Popen([sys.executable,'-B','-X','utf8','-m','production','--component','worker','--env',str(file),
                '--instance',nonce,'--stop-file',str(marker),'--tenant',stack.p.tenant],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            children.append((process,marker,stream))
        users=[];now=int(time.time())
        with psycopg.connect(read_env(ROOT/'.desk/c15/admin.env')['DESK_DATABASE_URL'],autocommit=True) as c:
            for i in range(50):
                subject='load-'+uuid.uuid4().hex;user=hashlib.sha256((api.issuer+'|'+subject).encode()).hexdigest()
                c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,scopes) VALUES(%s,%s,%s)',(stack.p.tenant,user,['chat','jobs:create','orders:read']))
                token=jwt.encode({'iss':api.issuer,'aud':api.audience,'sub':subject,'iat':now,'exp':now+900},api.local_auth_key,algorithm='HS256')
                users.append({'index':i,'user':user,'token':token})
        # Targets are fixed before dispatch; never reinterpret a failed first
        # token target as an admission target after observing the measurements.
        targets={'sessions':50,'admission_p95_seconds':2.0,'first_event_p95_seconds':2.0,'completion_minimum':.99,'wall_seconds':600}
        async def workload():
            async with httpx.AsyncClient(timeout=30,trust_env=False,limits=httpx.Limits(max_connections=100,max_keepalive_connections=100)) as client:
                barrier=asyncio.Event()
                async def session(item):
                    await barrier.wait();started=time.perf_counter();base=endpoints[item['index']%2]
                    headers={'Authorization':'Bearer '+item['token'],'Idempotency-Key':uuid.uuid4().hex}
                    response=await client.post(base+'/v1/jobs',headers=headers,json={'kind':'chat','payload':{'message':'Check order MS-10422.'}})
                    response.raise_for_status();job=response.json()['job_id'];admitted=time.perf_counter()-started
                    event_started=time.perf_counter()
                    async with client.stream('GET',base+'/v1/jobs/'+job+'/events',headers=headers) as events:
                        events.raise_for_status()
                        async for line in events.aiter_lines():
                            if line.startswith('data:'):break
                    event_latency=time.perf_counter()-event_started
                    deadline=started+targets['wall_seconds'];row=None
                    while time.perf_counter()<deadline:
                        # Read from the other API replica to demonstrate that no
                        # accepted job/session state lives in an API process.
                        status=await client.get(endpoints[1-item['index']%2]+'/v1/jobs/'+job,headers=headers)
                        status.raise_for_status();row=status.json()
                        if row['status'] in {'complete','failed','cancelled','waiting_approval'}:break
                        await asyncio.sleep(.25)
                    return {'job':job,'user':item['user'],'admission_s':admitted,'first_event_s':event_latency,
                        'elapsed_s':time.perf_counter()-started,'status':row['status'] if row else 'timeout',
                        'answer_checked':bool(row and row['status']=='complete' and 'MS-10422' in row['result'].get('text','') and 'delayed' in row['result'].get('text','').lower())}
                pending=[asyncio.create_task(session(item)) for item in users];barrier.set()
                return await asyncio.gather(*pending,return_exceptions=True)
        started=time.time();results=asyncio.run(workload())
        valid=[r for r in results if isinstance(r,dict)];errors=[type(r).__name__ for r in results if isinstance(r,BaseException)]
        complete=sum(r['status']=='complete' and r['answer_checked'] for r in valid)
        report={'captured_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
            'kind':'actual local HTTP/PG/two-worker-process load with scripted native model; not provider latency or multi-host HA',
            'targets':targets,'complete':complete,'errors':errors,'elapsed_s':time.time()-started,
            'admission_p95_s':percentile([r['admission_s'] for r in valid],.95) if valid else None,
            'first_event_p95_s':percentile([r['first_event_s'] for r in valid],.95) if valid else None,'results':valid,'provider_requests':0}
        import observability
        observability._provider.force_flush()
        spans=observability._backend.rows()
        timings={}
        for r in spans:timings.setdefault(r['name'],[]).append((r['end']-r['start'])/1e9)
        report['span_timing']={k:{'count':len(v),'p95_s':percentile(v,.95),'max_s':max(v)} for k,v in timings.items()}
        report['failed_jobs']=[stack.api_store.job(__import__('identity').Principal(user=r['user'],tenant=stack.p.tenant,
            scopes=frozenset({'chat','jobs:create','orders:read'})),r['job'])['result'] for r in valid if r['status']!='complete']
        path=ROOT/'.local-review/c15-original'/('load50-'+str(int(started))+'.json');path.write_text(json.dumps(report,indent=2),encoding='utf-8')
        self.assertFalse(errors,report);self.assertGreaterEqual(complete/50,targets['completion_minimum'],report)
        self.assertLessEqual(report['admission_p95_s'],targets['admission_p95_seconds'],report)
        self.assertLessEqual(report['first_event_p95_s'],targets['first_event_p95_seconds'],report)
        self.assertTrue(all(p.poll() is None for p,_,_ in children),'An owned worker unexpectedly exited.')
        print('Predeclared local50-session report: '+str(path))


if __name__=='__main__':unittest.main()
