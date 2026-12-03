"""Owned OTLP/protobuf HTTP backend with durable SQLite and readable traces."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import html
import json
from pathlib import Path
import re
import sqlite3
import threading
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest,ExportTraceServiceResponse


ALLOWED={'gen_ai.operation.name','gen_ai.provider.name','gen_ai.request.model','gen_ai.agent.name','gen_ai.tool.name',
'gen_ai.usage.input_tokens','gen_ai.usage.output_tokens','gen_ai.usage.cache_read.input_tokens','gen_ai.usage.cache_creation.input_tokens',
'desk.operation.name','desk.case.id','desk.trial','desk.execution.mode','desk.prompt.version','desk.grade.code_passed','desk.grade.judge_passed','desk.grade.failure_mode',
'desk.worker.id','desk.workflow.node','desk.cost.usd','desk.usage.incomplete','desk.approval.status','desk.tool.call_id','desk.task.kind','server.address','error.type'}


def scalar(value):
    field=value.WhichOneof('value')
    if field=='array_value':return [scalar(x)for x in value.array_value.values]
    return getattr(value,field) if field else None


def redact(value):
    if isinstance(value,str):
        value=re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}','[REDACTED_EMAIL]',value)
        value=re.sub(r'(?<!\w)\+?\d[\d ()-]{9,}\d(?!\w)','[REDACTED_NUMBER]',value)
        return value[:1000]
    if isinstance(value,list):return [redact(x)for x in value]
    if isinstance(value,dict):return {k:redact(v)for k,v in value.items()}
    return value


class TraceBackend:
    def __init__(self,root):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True);self.path=self.root/'spans.sqlite3'
        with closing(sqlite3.connect(self.path))as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS spans(trace TEXT,id TEXT,parent TEXT,name TEXT,start INTEGER,end INTEGER,status INTEGER,attributes TEXT,events TEXT,PRIMARY KEY(trace,id))')
        self.received=0

    def ingest(self,request):
        with closing(sqlite3.connect(self.path,timeout=10))as db,db:
            for resource in request.resource_spans:
                for scope in resource.scope_spans:
                    for s in scope.spans:
                        attributes={a.key:redact(scalar(a.value))for a in s.attributes if a.key in ALLOWED}
                        events=[{'name':redact(e.name),'at':e.time_unix_nano,'attributes':{a.key:redact(scalar(a.value))for a in e.attributes if a.key.startswith(('desk.','error.'))}}for e in s.events]
                        db.execute('INSERT OR REPLACE INTO spans VALUES(?,?,?,?,?,?,?,?,?)',(s.trace_id.hex(),s.span_id.hex(),s.parent_span_id.hex(),redact(s.name),s.start_time_unix_nano,s.end_time_unix_nano,s.status.code,json.dumps(attributes),json.dumps(events)))
                        self.received+=1

    def rows(self,trace=None):
        with closing(sqlite3.connect(self.path))as db:
            db.row_factory=sqlite3.Row
            rows=db.execute('SELECT * FROM spans'+(' WHERE trace=?'if trace else'')+' ORDER BY start',(trace,)if trace else()).fetchall()
            return [dict(r,attributes=json.loads(r['attributes']),events=json.loads(r['events']))for r in rows]

    def render(self):
        folder=self.root/'traces';folder.mkdir(exist_ok=True)
        rows=self.rows()
        for identifier in {r['trace']for r in rows}:
            selected=[r for r in rows if r['trace']==identifier]
            body=''.join('<tr><td>'+html.escape(r['name'])+'</td><td>'+html.escape(r['id'])+'</td><td>'+html.escape(r['parent'])+'</td><td>'+str(round((r['end']-r['start'])/1e6,2))+'</td><td>'+str(r['status'])+'</td><td><pre>'+html.escape(json.dumps(r['attributes'],indent=2))+'</pre></td></tr>'for r in selected)
            document='<!doctype html><meta charset="utf-8"><title>Desk trace</title><style>body{background:#111820;color:#e3edf4;font:14px system-ui;padding:24px}td,th{border-bottom:1px solid #39434f;padding:10px;text-align:left}pre{white-space:pre-wrap}</style><h1>Desk trace '+identifier+'</h1><p>OTLP backend; status2=ERROR. Attributes contain controlled metadata only.</p><table><tr><th>Span</th><th>ID</th><th>Parent</th><th>ms</th><th>Status</th><th>Attributes</th></tr>'+body+'</table>'
            (folder/(identifier+'.html')).write_text(document,encoding='utf-8')
        return folder

    def __enter__(self):
        backend=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                length=int(self.headers.get('Content-Length','0'))
                if self.path!='/v1/traces' or not 0<length<=2000000:
                    self.send_error(400);return
                request=ExportTraceServiceRequest()
                try:request.ParseFromString(self.rfile.read(length));backend.ingest(request)
                except Exception:self.send_error(400);return
                raw=ExportTraceServiceResponse().SerializeToString()
                self.send_response(200);self.send_header('Content-Type','application/x-protobuf');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.endpoint=f'http://127.0.0.1:{self.server.server_port}/v1/traces';return self

    def __exit__(self,*args):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=5);self.render()
