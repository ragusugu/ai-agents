"""Request-local SDK-compatible HTTP client; no global provider credentials."""
from types import SimpleNamespace
import httpx
from identity import service_token, AccessError
from model import DeskError


class NativeStream:
    def __init__(self, response): self.response = response; self.closed = False
    def __iter__(self):
        import json
        event = None; ended = False
        try:
            for line in self.response.iter_lines():
                if line.startswith('event:'): event = line[6:].strip()
                elif line.startswith('data:'):
                    value = json.loads(line[5:].strip())
                    if event == 'error': raise DeskError('Gateway rejected response; draft not saved.')
                    if event == 'end': ended = value.get('validated') is True; break
                    if event != 'native' or not isinstance(value, dict): raise DeskError('Invalid gateway stream framing.')
                    yield value
            if not ended: raise DeskError('Gateway stream interrupted; draft not saved.')
        finally: self.close()
    def close(self):
        if not self.closed: self.closed = True; self.response.close()


class GatewayClient:
    def __init__(self, settings, principal, prefix, *, purpose='chat', counter=0, client=None):
        self.settings = settings; self.principal = principal; self.prefix = prefix
        self.preserve_reasoning_replay=settings.provider_mode=='foundry'
        self.purpose = purpose; self.counter = counter; self.owned = client is None
        self.http = client or httpx.Client(timeout=httpx.Timeout(120, connect=10), trust_env=False, follow_redirects=False)
        self.meta = SimpleNamespace(endpoint_url=settings.gateway_url,
            config=SimpleNamespace(retries={'total_max_attempts': 1}),
            service_model=SimpleNamespace(operation_model=lambda _: SimpleNamespace(
                input_shape=SimpleNamespace(members={'outputConfig': True}))))

    def request(self, payload, path, *, stream=False):
        self.counter += 1
        token = service_token(self.principal, self.settings.internal_key, 'sugan-gateway', 'inference')
        from observability import trace_headers
        request = self.http.build_request('POST', self.settings.gateway_url.rstrip('/')+path,
            headers={'Authorization': 'Bearer '+token,**trace_headers()}, json={
                'request_id': self.prefix+':'+str(self.counter), 'purpose': self.purpose, 'release':self.settings.release,'payload': payload})
        result = self.http.send(request, stream=stream)
        if result.status_code != 200:
            status = result.status_code; result.close()
            if status in {401, 403}: raise AccessError('Gateway identity or permission rejected.', status)
            raise DeskError('Gateway request rejected; no direct provider fallback.')
        return result

    def converse(self, **payload):
        result = self.request(payload, '/v1/converse')
        try: return result.json()
        finally: result.close()

    def converse_stream(self, **payload):
        return {'stream': NativeStream(self.request(payload, '/v1/converse-stream', stream=True))}

    def close(self):
        if self.owned: self.http.close()
