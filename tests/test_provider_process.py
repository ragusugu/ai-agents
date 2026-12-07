"""Kill an owned HTTP provider fixture and observe genuine pre-dispatch failover.

The upstreams return scripted native envelopes. This is process/transport chaos
evidence, not evidence of a second paid provider or live Kimi quality.
"""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid

import httpx
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from gateway import Route,STRONG,NotDispatched
from production.gateway_client import GatewayClient
from production.gateway_service import create_app
from service_support import HTTPServer
import test_gateway_http as support

# Use the native interpreter directly: Windows venv redirectors can otherwise
# make Popen.pid refer to a launcher rather than the listener we intend to kill.
# This child imports only the standard library; it cannot construct an SDK.
FIXTURE=r'''
import json,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=128000:self.send_error(413);return
        json.loads(self.rfile.read(length))
        value={'output':{'message':{'role':'assistant','content':[{'text':'Fixture upstream completed a synthetic greeting.'}]}},'stopReason':'end_turn','usage':{'inputTokens':0,'outputTokens':0}}
        raw=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
Path(sys.argv[1]).write_text(json.dumps({'pid':os.getpid(),'nonce':sys.argv[2],'url':'http://127.0.0.1:'+str(server.server_address[1])}))
server.serve_forever()
'''


class RemoteFixture:
    def __init__(self,name,url):self.route=Route(name,'scripted',STRONG,scripted=True);self.url=url
    def converse(self,payload):
        try:
            with httpx.Client(timeout=httpx.Timeout(3,connect=1),trust_env=False) as client:
                response=client.post(self.url,json=payload)
                response.raise_for_status();return response.json()
        except (httpx.ConnectError,httpx.ConnectTimeout):
            # Both are establishment failures, before sending an HTTP body.
            # Read/write/response timeouts remain uncertain and never fall back.
            raise NotDispatched('Fixture listener unavailable before connection/dispatch.') from None
    def stream(self,payload):
        from evaluation.offline import native_events
        response=self.converse(payload)
        return iter(native_events(response['output']['message']['content'][0]['text']))


class ProviderProcess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('DESK_C15_INTEGRATION')!='1':raise unittest.SkipTest('Explicit real local provider-process chaos gate.')
        support.GatewayHTTP.setUpClass()  # Independent of unittest discovery order.
    def test_killed_fixture_listener_falls_back_before_dispatch_without_visible_error(self):
        stack=support.GatewayHTTP();stack.setUp();self.addCleanup(stack.doCleanups)
        children=[];urls=[]
        def cleanup():
            for process,stream in children:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                stream.close()
        self.addCleanup(cleanup)
        root=Path(stack.temp.name)
        for i in range(2):
            ready=root/('provider-'+str(i)+'.json');nonce=uuid.uuid4().hex;stream=(root/('provider-'+str(i)+'.log')).open('wb')
            process=subprocess.Popen([getattr(sys,'_base_executable',sys.executable),'-B','-X','utf8','-c',FIXTURE,str(ready),nonce],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            children.append((process,stream));deadline=time.monotonic()+20
            while not ready.exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.05)
            self.assertTrue(ready.exists(),'Owned HTTP fixture did not start.')
            value=json.loads(ready.read_text());self.assertEqual(value['nonce'],nonce);self.assertEqual(value['pid'],process.pid)
            urls.append(value['url'])
        backends={'primary':RemoteFixture('sugan-scripted-http-primary',urls[0]),'fallback':RemoteFixture('sugan-scripted-http-fallback',urls[1])}
        app=create_app(replace(stack.client_settings,role='gateway',root=root/'chaos-gateway'),store=stack.store,
            backends=backends,profiles={key:['primary','fallback'] for key in ('chat','classify','extract','plan','eval')})
        server=HTTPServer(app);self.addCleanup(server.close)
        first=children[0][0];first.kill();first.wait(timeout=5)
        replies=[]
        http=httpx.Client(timeout=15,trust_env=False,event_hooks={'response':[lambda r:replies.append((r.status_code,r.read().decode()))]})
        self.addCleanup(http.close)
        client=GatewayClient(replace(stack.client_settings,gateway_url=server.url),stack.p,'killed-fixture-'+uuid.uuid4().hex,client=http);self.addCleanup(client.close)
        try:result=client.converse(**stack.payload())
        except Exception:
            self.fail('Synthetic gateway transport rejected: '+str(replies))
        self.assertEqual(result['desk']['provider'],'sugan-scripted-http-fallback')
        self.assertEqual(result['desk']['safe_predispatch_fallbacks'],['sugan-scripted-http-primary'])
        self.assertIn('Fixture upstream',result['output']['message']['content'][0]['text'])
        self.assertEqual(result['desk']['provider_requests'],0)
        with stack.store.tx(stack.p) as c:states=c.execute('SELECT provider,state FROM sugan_usage WHERE user_id=%s ORDER BY created_at',(stack.p.user,)).fetchall()
        self.assertEqual([(r['provider'],r['state']) for r in states],[('sugan-scripted-http-primary','not_dispatched'),('sugan-scripted-http-fallback','settled')])


if __name__=='__main__':unittest.main()
