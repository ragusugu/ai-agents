"""Authenticated server-owned identity shared by API, workers, gateway and tools."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import uuid
import jwt
from guardrails.policy import Authority
from model import DeskError

class AccessError(DeskError):
    def __init__(self,message='Not authorized.',status=403):super().__init__(message);self.status=status

@dataclass(frozen=True)
class Principal(Authority):
    scopes:frozenset[str]=frozenset()
    issuer:str=''
    subject:str=''
    def __post_init__(self):
        uuid.UUID(self.tenant)
        if not self.user or len(self.user)>200:raise AccessError()
    def require(self,scope):
        if scope not in self.scopes:raise AccessError('Required permission is missing.')
    @property
    def key(self):return hashlib.sha256((self.tenant+'|'+self.user).encode()).hexdigest()
    @property
    def authority_key(self):
        import json
        value={'tenant':self.tenant,'user':self.user,'customer':self.customer,'scopes':sorted(self.scopes),
            'refund_account':self.refund_account,'recipients':sorted(self.recipients),'domains':sorted(self.domains)}
        return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

current=ContextVar('desk_authenticated_principal',default=None)
@contextmanager
def bind(principal):
    token=current.set(principal)
    try:yield principal
    finally:current.reset(token)

def authenticated():
    value=current.get()
    if value is None:raise AccessError('Authenticated principal required.',401)
    return value

class Authenticator:
    def __init__(self,store,*,issuer,audience,jwks_url=None,local_key=None,allow_local=False):
        self.store=store;self.issuer=issuer;self.audience=audience;self.allow_local=allow_local;self.local_key=local_key
        if not issuer or not audience:raise DeskError('Identity issuer/audience must be configured.')
        if jwks_url:
            from urllib.parse import urlsplit
            parsed=urlsplit(jwks_url)
            if parsed.scheme!='https' or parsed.hostname not in {'login.microsoftonline.com'}:raise DeskError('Unapproved identity key endpoint.')
            self.jwks=jwt.PyJWKClient(jwks_url,cache_keys=True,lifespan=300)
        else:self.jwks=None
        if not self.jwks and not(allow_local and local_key and len(local_key)>=32):raise DeskError('Production requires a configured verified identity provider.')
    def verify_identity(self,bearer):
        try:
            if not isinstance(bearer,str) or not bearer.startswith('Bearer '):raise ValueError()
            token=bearer[7:]
            key=self.jwks.get_signing_key_from_jwt(token).key if self.jwks else self.local_key
            claims=jwt.decode(token,key,algorithms=['RS256'] if self.jwks else ['HS256'],issuer=self.issuer,audience=self.audience,
                              options={'require':['exp','iat','iss','aud','sub']},leeway=5)
            if self.jwks and 'Desk.Access' not in str(claims.get('scp','')).split():raise ValueError()
            subject=claims.get('oid') or claims['sub']
            if not isinstance(subject,str) or not subject or len(subject)>200:raise ValueError()
            identity=hashlib.sha256((self.issuer+'|'+subject).encode()).hexdigest()
            return identity,subject
        except (jwt.PyJWTError,ValueError,KeyError,TypeError) as exc:raise AccessError('Invalid identity or tenant membership.',401) from exc

    def verify(self,bearer,tenant=None):
        identity,subject=self.verify_identity(bearer)
        member=self.store.membership(identity,tenant)
        return Principal(user=identity,tenant=str(member['tenant_id']),customer=member.get('customer'),refund_account=member.get('refund_account'),
            recipients=tuple(member.get('recipients') or []),domains=tuple(member.get('domains') or []),scopes=frozenset(member['scopes']),issuer=self.issuer,subject=subject)

def service_token(principal,key_file,audience,scope,*,seconds=120):
    """Only API/worker signer capabilities create delegated service assertions."""
    from pathlib import Path
    import time
    key=Path(key_file).read_bytes();now=int(time.time())
    return jwt.encode({'iss':'sugan-desk-services','aud':audience,'sub':principal.user,'tenant':principal.tenant,'scope':scope,'iat':now,'exp':now+seconds},key,algorithm='RS256')

def verify_service(bearer,public_file,store,audience,scope):
    from pathlib import Path
    try:
        if not bearer.startswith('Bearer '):raise ValueError()
        claims=jwt.decode(bearer[7:],Path(public_file).read_bytes(),algorithms=['RS256'],issuer='sugan-desk-services',audience=audience,
                          options={'require':['exp','iat','iss','aud','sub','tenant','scope']},leeway=5)
        if claims['scope']!=scope:raise ValueError()
        member=store.membership(claims['sub'],uid_tenant(claims['tenant']))
        return Principal(user=claims['sub'],tenant=str(member['tenant_id']),customer=member.get('customer'),refund_account=member.get('refund_account'),
            recipients=tuple(member['recipients']),domains=tuple(member['domains']),scopes=frozenset(member['scopes']))
    except (jwt.PyJWTError,ValueError,KeyError,TypeError) as exc:raise AccessError('Invalid delegated service assertion.',401) from exc

def uid_tenant(value):return str(uuid.UUID(str(value)))
