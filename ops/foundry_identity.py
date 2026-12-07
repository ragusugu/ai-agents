"""Root-owned fixed-audience token broker; never mints Key Vault tokens.

Host firewall permits this loopback port only for gateway UID10002 and root.
Both application UIDs are denied direct IMDS access. Host bootstrap uses its
separate user-assigned vault identity, which this broker never selects.
"""
from http.server import BaseHTTPRequestHandler,HTTPServer
import json,time,urllib.request
class Handler(BaseHTTPRequestHandler):
    token=None;expires=0
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path!='/token':self.send_error(404);return
        try:
            if Handler.expires<time.time()+120:
                url='http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fcognitiveservices.azure.com%2F'
                req=urllib.request.Request(url,headers={'Metadata':'true'})
                with urllib.request.urlopen(req,timeout=5) as r:value=json.load(r)
                Handler.token=value['access_token'];Handler.expires=int(value['expires_on'])
            raw=json.dumps({'access_token':Handler.token,'expires_on':Handler.expires}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
        except Exception:self.send_error(503,'Managed identity unavailable')
if __name__=='__main__':HTTPServer(('127.0.0.1',8890),Handler).serve_forever()
