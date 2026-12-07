"""Real SDK event-stream/loopback HTTP and actual CLI acceptance, zero AWS calls."""
import http.server
import json
import struct
import zlib
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]
BOOTSTRAP="import boto3,os,runpy,sys; sys.path.insert(0,os.path.join(os.getcwd(),'src')); native=boto3.session.Session.client; boto3.session.Session.client=lambda self,*a,**k:native(self,*a,endpoint_url=os.environ['REVIEW_ENDPOINT'],**k); sys.argv=['desk.py']+sys.argv[1:]; runpy.run_path('src/desk.py',run_name='__main__')"

def event_frame(kind,payload):
    headers=b""
    for name,value in [(":message-type","event"),(":event-type",kind),(":content-type","application/json")]:
        key=name.encode();data=value.encode();headers+=bytes([len(key)])+key+b"\x07"+struct.pack(">H",len(data))+data
    body=json.dumps(payload).encode();prelude=struct.pack(">II",16+len(headers)+len(body),len(headers))
    message=prelude+struct.pack(">I",zlib.crc32(prelude)&0xffffffff)+headers+body
    return message+struct.pack(">I",zlib.crc32(message)&0xffffffff)


class HttpAcceptance(unittest.TestCase):
    def run_case(self,status=200,args=None,extra=None):
        calls=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append({'path':self.path,'body':data})
                if status==200:
                    events=[("messageStart",{"role":"assistant"}),
                            ("contentBlockDelta",{"contentBlockIndex":0,"delta":{"text":"A ball valve uses a rotating ball to control flow."}}),
                            ("contentBlockStop",{"contentBlockIndex":0}),
                            ("messageStop",{"stopReason":"end_turn"}),
                            ("metadata",{"usage":{"inputTokens":12,"outputTokens":3,"totalTokens":15}})]
                    encoded=b"".join(event_frame(kind,payload) for kind,payload in events)
                else:encoded=json.dumps({'message':'Synthetic local service failure'}).encode()
                self.send_response(status);self.send_header('Content-Type','application/vnd.amazon.eventstream' if status==200 else 'application/json')
                if status!=200:self.send_header('x-amzn-ErrorType','ThrottlingException' if status==429 else 'AccessDeniedException')
                self.send_header('Content-Length',str(len(encoded)));self.end_headers();self.wfile.write(encoded)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        env={k:os.environ[k] for k in ['SYSTEMROOT','WINDIR','PATH','TEMP','TMP'] if k in os.environ}
        env.update(DESK_AWS_ACCOUNT='original',AWS_ACCESS_KEY_ID='synthetic-key',AWS_SECRET_ACCESS_KEY='synthetic-secret',AWS_SESSION_TOKEN='synthetic-token',AWS_EC2_METADATA_DISABLED='true',AWS_CONFIG_FILE=os.devnull,AWS_SHARED_CREDENTIALS_FILE=os.devnull,DESK_MODEL='synthetic-default',DESK_PRICE_IN='4.4',DESK_PRICE_OUT='22',REVIEW_ENDPOINT='http://127.0.0.1:'+str(server.server_port))
        env.update(extra or {})
        try:
            result=subprocess.run([sys.executable,'-B','-X','utf8','-c',BOOTSTRAP,*(['ask','What is a ball valve?','--direct','--no-rag']+(args or []))],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
        finally:server.shutdown();server.server_close();thread.join(timeout=3)
        return result,calls

    def test_actual_cli_and_sdk_answer_footer_and_environment_model(self):
        result,calls=self.run_case()
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(len(calls),1)
        self.assertIn('A ball valve',result.stdout);self.assertRegex(result.stdout,r'(?:in: 12 tok|input 12 tokens)');self.assertRegex(result.stdout,r'(?:out: 3 tok|output 3 tokens)');self.assertIn('$0.000119',result.stdout)
        self.assertIn('synthetic-default',calls[0]['path']);self.assertIn('system',calls[0]['body'])
        self.assertEqual(calls[0]['body']['messages'],[{'role':'user','content':[{'text':'What is a ball valve?'}]}])

    def test_actual_429_transport_is_at_most_three_requests(self):
        result,calls=self.run_case(429)
        self.assertEqual(result.returncode,1,result.stdout);self.assertEqual(len(calls),3)
        self.assertEqual(result.stderr.count('retrying'),2);self.assertNotIn('Traceback',result.stderr)

    def test_nonretryable_transport_has_one_request(self):
        result,calls=self.run_case(403)
        self.assertEqual(result.returncode,1);self.assertEqual(len(calls),1);self.assertIn('AccessDeniedException',result.stderr)

    def test_explicit_model_temperature_and_output_limit_reach_native_request(self):
        result,calls=self.run_case(args=['--model','synthetic-override','--temperature','0.25'],extra={'DESK_MAX_TOKENS':'777'})
        self.assertEqual(result.returncode,0,result.stderr);self.assertIn('synthetic-override',calls[0]['path'])
        self.assertEqual(calls[0]['body']['inferenceConfig'],{'maxTokens':777,'temperature':.25})

    def test_invalid_options_make_zero_http_requests(self):
        result,calls=self.run_case(args=['--temperature','nan'])
        self.assertEqual(result.returncode,1);self.assertEqual(calls,[]);self.assertNotIn('Traceback',result.stderr)

if __name__=='__main__':unittest.main()
