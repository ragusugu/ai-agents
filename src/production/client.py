"""Authenticated laptop terminal client. No direct provider or credential fallback."""
import json
from copy import deepcopy
from contextlib import closing
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
import uuid
import httpx
from identity import AccessError
from model import DeskError
from production.client_store import PrivateState,endpoint


def device_verification_uri(value):
    """Only Microsoft device-entry pages, without credentials or URL tokens."""
    try:
        if not isinstance(value,str) or any(ord(char)<33 for char in value):raise ValueError()
        parsed=urlsplit(value)
        destinations={'microsoft.com':{'/devicelogin'},'www.microsoft.com':{'/devicelogin'},
                      'login.microsoft.com':{'/device'}}
        if (parsed.scheme!='https' or parsed.hostname not in destinations or
            parsed.path not in destinations[parsed.hostname] or parsed.username is not None or parsed.password is not None or
            parsed.port not in (None,443) or parsed.query or parsed.fragment):raise ValueError()
        return value
    except (ValueError,TypeError):raise DeskError('Sign-in verification destination rejected.') from None


class Client:
    def __init__(self,origin,*,directory=None,http=None):
        self.origin=endpoint(origin);self.private=PrivateState(self.origin,directory)
        self.state=self.private.load();self.owned=http is None
        self.http=http or httpx.Client(base_url=self.origin,timeout=httpx.Timeout(180,connect=10),follow_redirects=False,trust_env=False)
    def close(self):
        if self.owned:self.http.close()
    def persist(self):self.private.save(self.state)
    def restore_conversation(self,previous,me):
        """Reauthentication never silently abandons an uncertain request."""
        pending=previous.get('pending') or previous.get('pending_upload')
        if previous.get('identity')!=me['identity']:
            if pending:raise DeskError('An interrupted request belongs to the previous signed-in identity. Resolve it as that identity or explicitly sign out before changing accounts.')
            return
        if previous.get('tenant') not in {m['id'] for m in me['memberships']}:
            if pending:raise DeskError('The interrupted request tenant is no longer authorized; previous request state is preserved for operator review.')
            return
        for key in ('tenant','session_id','pending','pending_upload','last_job'):
            if key in previous:self.state[key]=deepcopy(previous[key])
    def public_config(self):return self.request('GET','/v1/client-config',authenticated=False)
    def _msal(self):
        import msal
        config=self.state.get('oauth') or {}
        authority=config.get('authority','')
        if not re.fullmatch(r'https://login\.microsoftonline\.com/[0-9a-fA-F-]{36}',authority):raise DeskError('A configured Microsoft Entra authority is required.')
        cache=msal.SerializableTokenCache()
        if self.state.get('msal_cache'):cache.deserialize(self.state['msal_cache'])
        app=msal.PublicClientApplication(config['client_id'],authority=authority,token_cache=cache)
        return app,cache
    def _accept_token(self,result,cache=None):
        token=result.get('access_token');seconds=result.get('expires_in',3600)
        if not isinstance(token,str) or not token or type(seconds)is not int or not 0<seconds<=86400:
            raise DeskError('Sign-in did not return a valid bounded access token.')
        self.state['access_token']=token;self.state['expires_at']=time.time()+seconds
        if cache is not None:self.state['msal_cache']=cache.serialize()
    def login(self,*,display=print):
        config=self.public_config()
        if not config.get('interactive_login_ready'):raise DeskError('This service has no interactive Entra login configured. Ask its operator to finish client/API registration; local fixtures use the explicit local-profile helper.')
        issuer=config.get('issuer','')
        if not re.fullmatch(r'https://login\.microsoftonline\.com/[0-9a-fA-F-]{36}/v2\.0',issuer):raise DeskError('Service sign-in authority rejected.')
        client_id=str(uuid.UUID(config['public_client_id']))
        scope=config.get('scope','')
        if not re.fullmatch(r'api://[0-9a-fA-F-]{36}/Desk\.Access',scope):raise DeskError('Service delegated scope is not configured.')
        previous=self.state
        self.state={'version':1,'endpoint':self.origin,'oauth':{'authority':issuer[:-5],'client_id':client_id,'scope':scope}}
        try:
            app,cache=self._msal();flow=app.initiate_device_flow(scopes=[scope])
            if 'user_code' not in flow:raise DeskError('Microsoft device sign-in is unavailable; check application permissions/consent.')
            uri=device_verification_uri(flow.get('verification_uri',''))
            display('Open '+uri+' and enter code '+flow['user_code']+'. Complete Microsoft sign-in; no password is entered into Desk.')
            result=app.acquire_token_by_device_flow(flow)
            self._accept_token(result,cache)
            accounts=app.get_accounts()
            if len(accounts)!=1:raise DeskError('Sign-in cache is ambiguous; explicitly sign in with one account.')
            self.state['home_account_id']=accounts[0]['home_account_id']
            me=self.me()
            if not me['memberships']:raise AccessError('This signed-in identity has no active Desk tenant membership.')
            self.state['identity']=me['identity']
            if len(me['memberships'])==1:self.state['tenant']=me['memberships'][0]['id']
            self.restore_conversation(previous,me)
            self.persist();return me
        except BaseException:
            self.state=previous
            raise
    def set_local_token(self,token,expires_at):
        # Only the separate operator-owned loopback fixture helper calls this.
        # No public CLI accepts an arbitrary actor, tenant, permission or token.
        previous=self.state
        self.state={'version':1,'endpoint':self.origin,'access_token':token,'expires_at':expires_at,'mode':'local_fixture'}
        try:
            me=self.me()
            if not me['memberships']:raise AccessError('Local fixture has no active membership.')
            self.state['identity']=me['identity']
            if len(me['memberships'])==1:self.state['tenant']=me['memberships'][0]['id']
            self.restore_conversation(previous,me)
            self.persist();return me
        except BaseException:self.state=previous;raise
    def token(self):
        if self.state.get('expires_at',0)>time.time()+30 and self.state.get('access_token'):return self.state['access_token']
        if self.state.get('oauth'):
            app,cache=self._msal()
            account=next((a for a in app.get_accounts() if a['home_account_id']==self.state.get('home_account_id')),None)
            result=app.acquire_token_silent([self.state['oauth']['scope']],account=account) if account else None
            if result and result.get('access_token'):
                self._accept_token(result,cache);self.persist();return self.state['access_token']
        raise AccessError('Sign in with desk service login before using the hosted terminal.',401)
    def headers(self,*,tenant=True):
        headers={'Authorization':'Bearer '+self.token()}
        if tenant:
            if not self.state.get('tenant'):raise AccessError('Select an allowed tenant with desk service tenant first.')
            headers['X-Desk-Tenant']=self.state['tenant']
        return headers
    @staticmethod
    def check(response):
        if 300<=response.status_code<400:raise DeskError('Desk redirected this request; configure its final HTTPS origin explicitly.')
        if response.status_code in {401,403}:raise AccessError('Sign-in or current tenant permission rejected. Recheck login and allowed memberships.',response.status_code)
        if response.status_code>=400:
            code='request_rejected'
            try:
                candidate=response.json().get('error',{}).get('code','')
                if re.fullmatch(r'[A-Za-z0-9_-]{1,64}',candidate):code=candidate
            except (ValueError,AttributeError):pass
            raise DeskError('Desk service rejected the request ('+str(response.status_code)+', '+code+'). No local provider fallback was used.')
    def request(self,method,path,*,authenticated=True,tenant=True,idempotency_key=None,**kwargs):
        if not path.startswith('/v1/') and path!='/health':raise DeskError('Invalid Desk API path.')
        headers=self.headers(tenant=tenant) if authenticated else {}
        if idempotency_key is not None:
            if not isinstance(idempotency_key,str) or not re.fullmatch(r'[A-Za-z0-9:_-]{1,128}',idempotency_key):raise DeskError('Invalid request identity.')
            headers['Idempotency-Key']=idempotency_key
        try:
            result=self.http.request(method,self.origin+path,headers=headers,**kwargs)
            self.check(result)
            if len(result.content)>2_000_000:raise DeskError('Service response limit exceeded.')
            return result.json()
        except httpx.HTTPError as exc:raise DeskError('Desk service is unreachable or timed out; no retry or direct model fallback was used.') from exc
        except ValueError as exc:raise DeskError('Desk returned an invalid response; no fallback was used.') from exc
    def me(self):return self.request('GET','/v1/me',tenant=False)
    def choose_tenant(self,identifier):
        if self.state.get('pending') or self.state.get('pending_upload'):raise DeskError('Resolve the current interrupted request before changing tenant; its identity is preserved.')
        identifier=str(uuid.UUID(identifier));members=self.me()['memberships']
        if identifier not in {m['id'] for m in members}:raise AccessError('Tenant is not an active server-authorized membership.')
        self.state['tenant']=identifier;self.state.pop('session_id',None);self.state.pop('pending',None);self.persist()
        return next(m for m in members if m['id']==identifier)
    def new_session(self):
        if self.state.get('pending') or self.state.get('pending_upload'):raise DeskError('Resolve the interrupted request before resetting; its identity is preserved.')
        result=self.request('POST','/v1/sessions',json={})
        self.state['session_id']=str(result['session_id']);self.state.pop('pending',None);self.persist();return result
    def session(self):
        if not self.state.get('session_id'):return self.new_session()
        return self.request('GET','/v1/sessions/'+str(uuid.UUID(self.state['session_id'])))
    def ask(self,message,*,on_event=None,reconnect=False):
        if self.state.get('pending_upload'):raise DeskError('An upload admission is uncertain; reconnect to its saved request before starting another message.')
        if reconnect and self.state.get('pending'):
            pending=self.state['pending']
        else:
            if self.state.get('pending'):raise DeskError('A prior request needs status/reconnect before another message. No duplicate request was started.')
            session=self.session()
            pending={'key':uuid.uuid4().hex,'message':message,'session_id':str(session['session_id']),'after':0}
            self.state['pending']=pending;self.persist()
        if reconnect and pending.get('job_id'):
            return self.events(pending['job_id'],on_event=on_event,after=pending.get('after',0),pending=pending)
        headers={**self.headers(),'Idempotency-Key':pending['key']}
        request=self.http.build_request('POST',self.origin+'/v1/chat',headers=headers,json={'message':pending['message'],'session_id':pending['session_id']})
        return self._stream(request,on_event=on_event,pending=pending)
    def events(self,job,*,on_event=None,after=0,pending=None):
        job=str(uuid.UUID(job))
        if type(after)is not int or after<0:raise DeskError('Invalid event offset.')
        if pending is not None:
            current=self.job(job)
            if current['status'] in {'complete','failed','cancelled'}:
                value={'status':current['status'],'result':current['result']}
                self.state.pop('pending',None);self.persist()
                if on_event:on_event('final',value)
                return {'event':'final','data':value,'job_id':job}
            if current['status']=='waiting_approval':after=0  # Recover the real host-issued request, even after its cursor was persisted.
        request=self.http.build_request('GET',self.origin+'/v1/jobs/'+job+'/events',headers={**self.headers(),'Last-Event-ID':str(after)})
        return self._stream(request,on_event=on_event,pending=pending)
    def _stream(self,request,*,on_event=None,pending=None):
        event='message';lines=[];identifier=None;final=None;size=0;started=time.monotonic()
        try:
            with closing(self.http.send(request,stream=True)) as response:
                self.check(response)
                if pending is not None and response.headers.get('x-desk-job'):
                    pending['job_id']=str(uuid.UUID(response.headers['x-desk-job']));self.persist()
                for line in response.iter_lines():
                    size+=len(line.encode('utf-8'))
                    if size>4_000_000 or len(line)>128000 or time.monotonic()-started>1800:raise DeskError('Event stream byte/time checkpoint reached; use explicit reconnect.')
                    if line.startswith(':'):continue
                    if line.startswith('event:'):event=line[6:].strip()
                    elif line.startswith('id:'):
                        identifier=int(line[3:].strip())
                        if not 0<=identifier<2**63:raise DeskError('Invalid durable event ID.')
                    elif line.startswith('data:'):lines.append(line[5:].lstrip())
                    elif not line and lines:
                        value=json.loads('\n'.join(lines));lines=[]
                        if pending is not None and identifier is not None:
                            if identifier<=pending.get('after',0):event='message';identifier=None;continue
                            pending['after']=identifier;self.persist()
                        if on_event:on_event(event,value)
                        if event in {'final','approval_required'}:final={'event':event,'data':value,'job_id':pending.get('job_id') if pending else None}
                        if event=='error':raise DeskError('Stream rejected its draft; no successful turn was saved.')
                        event='message';identifier=None
            if final is None:raise DeskError('Event stream ended before an accepted final or real approval request; use job status/reconnect.')
            if pending is not None:self.state.pop('pending',None);self.persist()
            return final
        except (httpx.HTTPError,ValueError,KeyError) as exc:raise DeskError('Connection interrupted or event protocol rejected. Draft is not assumed accepted; request identity preserved for status/reconnect.') from exc
    def job(self,identifier):return self.request('GET','/v1/jobs/'+str(uuid.UUID(identifier)))
    def submit_job(self,kind,payload):
        import hashlib
        fingerprint=hashlib.sha256(json.dumps({'kind':kind,'payload':payload},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        pending=self.state.get('pending_upload')
        if pending and pending['sha256']!=fingerprint:raise DeskError('A previous upload/admission is uncertain. Reconnect or retry its exact source before changing the request.')
        if not pending:
            pending={'key':uuid.uuid4().hex,'kind':kind,'sha256':fingerprint}
            self.state['pending_upload']=pending;self.persist()
        result=self.request('POST','/v1/jobs',json={'kind':kind,'payload':payload},idempotency_key=pending['key'])
        self.state['last_job']=result['job_id'];self.state.pop('pending_upload',None);self.persist()
        return result
    def approve(self,job,request,action,amount=None):
        return self.request('POST','/v1/jobs/'+str(uuid.UUID(job))+'/approvals',json={'request_id':request,'action':action,'amount':amount})
    def recover_upload(self):
        pending=self.state.get('pending_upload')
        if not pending:raise DeskError('No interrupted upload/admission is saved.')
        result=self.request('GET','/v1/requests/'+pending['key'])
        if result.get('kind')!=pending['kind']:raise DeskError('Recovered request kind differs; saved state preserved.')
        self.state['last_job']=result['job_id'];self.state.pop('pending_upload',None);self.persist()
        return result
    def artifact(self,job,ref):
        import hashlib
        if ref.get('handle')!='payload_'+ref.get('sha256','') or not re.fullmatch(r'[0-9a-f]{64}',ref.get('sha256','')):
            raise DeskError('Invalid job artifact reference.')
        path='/v1/jobs/'+str(uuid.UUID(job))+'/artifacts/'+ref['handle'];parts=[];offset=0;size=0
        while offset is not None:
            value=self.request('GET',path,params={'offset':offset})
            if value.get('offset')!=offset or value.get('sha256')!=ref['sha256'] or value.get('handle')!=ref['handle']:
                raise DeskError('Artifact page identity changed.')
            text=value['text'];size+=len(text.encode('utf-8'))
            if size>4_000_000:raise DeskError('Artifact download limit exceeded.')
            parts.append(text);following=value.get('next_offset')
            if following is not None and (type(following)is not int or following!=offset+len(text) or following<=offset):
                raise DeskError('Artifact pagination did not advance.')
            offset=following
        raw=''.join(parts).encode('utf-8')
        if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise DeskError('Downloaded artifact hash differs.')
        return json.loads(raw)
    def logout(self):self.private.logout();self.state={'version':1,'endpoint':self.origin}
