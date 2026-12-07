"""Immutable service settings; secret values never appear in repr or logs."""
from dataclasses import dataclass,field
import os
from pathlib import Path
from model import DeskError

@dataclass(frozen=True)
class Settings:
    database_url:str=field(repr=False)
    worker_database_url:str=field(repr=False)
    gateway_database_url:str=field(repr=False)
    redis_url:str=field(repr=False)
    local_auth_key:str=field(repr=False)
    internal_key:str=field(repr=False)
    issuer:str='https://local.sugan.desk'
    audience:str='sugan-desk-api'
    jwks_url:str|None=None
    environment:str='local'
    provider_mode:str='scripted'
    gateway_url:str='http://127.0.0.1:8871'
    root:Path=Path('.desk/c15')
    internal_public_key:str=''
    role:str='api'
    mcp_url:str='http://127.0.0.1:8874/mcp'
    worker_concurrency:int=2
    database_pool_size:int=20
    worker_database_pool_size:int=8
    lease_seconds:int=45
    mcp_review:str=''
    release_namespace:str='desk'
    release:str='current'
    prompt_suffix:str=''
    output_tokens:int=1024
    context_threshold:int=8000
    public_client_id:str=''
    api_scope:str=''
    sandbox_image:str=''
    docker_executable:str=''
    foundry_endpoint:str=''
    foundry_deployment:str='sugan-kimi-k31'
    def __post_init__(self):
        if self.environment!='local' and (not self.jwks_url or self.provider_mode=='scripted'):raise DeskError('Production identity and actual provider route are required.')
        if not self.internal_public_key:raise DeskError('Internal service verification key is missing.')
        if self.role in {'api','worker'} and not self.internal_key:raise DeskError('Internal signing credential is missing.')
        if type(self.worker_concurrency)is not int or not 1<=self.worker_concurrency<=8 or type(self.lease_seconds)is not int or not 2<=self.lease_seconds<=120:
            raise DeskError('Service worker/lease bounds rejected.')
        if type(self.database_pool_size)is not int or not 1<=self.database_pool_size<=20 or type(self.worker_database_pool_size)is not int or not 1<=self.worker_database_pool_size<=8:
            raise DeskError('Service database pool bounds rejected.')
        from urllib.parse import urlsplit
        for value in [self.gateway_url,self.mcp_url]:
            parsed=urlsplit(value)
            if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname or (parsed.scheme!='https' and not(self.environment=='local' and parsed.scheme=='http' and parsed.hostname in {'127.0.0.1','localhost','::1'})):
                raise DeskError('Internal service URL must use HTTPS or explicit local loopback.')
    @classmethod
    def load(cls,path=None,*,component='api'):
        values={}
        if path:
            for line in Path(path).read_text(encoding='utf-8').splitlines():
                if line and not line.startswith('#'):
                    key,value=line.split('=',1);values[key]=value
        values={**values,**{k:v for k,v in os.environ.items() if k.startswith('DESK_')}}
        role_key={'api':'DESK_DATABASE_URL','worker':'DESK_WORKER_DATABASE_URL','gateway':'DESK_GATEWAY_DATABASE_URL','mcp':'DESK_MCP_DATABASE_URL'}[component]
        dsn=values.get(role_key) or values.get('DESK_DATABASE_URL')
        if not dsn or not values.get('DESK_REDIS_URL'):raise DeskError('Scoped service database/Redis settings missing.')
        return cls(dsn,values.get('DESK_WORKER_DATABASE_URL',''),values.get('DESK_GATEWAY_DATABASE_URL',''),values['DESK_REDIS_URL'],
            values.get('DESK_LOCAL_AUTH_KEY',''),values.get('DESK_INTERNAL_KEY',''),issuer=values.get('DESK_ISSUER','https://local.sugan.desk'),
            audience=values.get('DESK_AUDIENCE','sugan-desk-api'),jwks_url=values.get('DESK_JWKS_URL'),environment=values.get('DESK_ENV','local'),
            provider_mode=values.get('DESK_PROVIDER_MODE','scripted'),gateway_url=values.get('DESK_GATEWAY_URL','http://127.0.0.1:8871'),
            root=Path(values.get('DESK_RUNTIME_ROOT','.desk/c15')),internal_public_key=values.get('DESK_INTERNAL_PUBLIC_KEY',''),role=component,
            mcp_url=values.get('DESK_MCP_URL','http://127.0.0.1:8874/mcp'),
            mcp_review=values.get('DESK_MCP_REVIEW',''),
            release_namespace=values.get('DESK_RELEASE_NAMESPACE','desk'),
            public_client_id=values.get('DESK_PUBLIC_CLIENT_ID',''),api_scope=values.get('DESK_API_SCOPE',''),
            sandbox_image=values.get('DESK_SANDBOX_IMAGE',''),docker_executable=values.get('DESK_DOCKER',''),
            worker_concurrency=int(values.get('DESK_WORKER_CONCURRENCY','2')),lease_seconds=int(values.get('DESK_LEASE_SECONDS','45')),
            database_pool_size=int(values.get('DESK_DATABASE_POOL_SIZE','20')),worker_database_pool_size=int(values.get('DESK_WORKER_DATABASE_POOL_SIZE','8')),
            foundry_endpoint=values.get('DESK_FOUNDRY_ENDPOINT',''),foundry_deployment=values.get('DESK_FOUNDRY_DEPLOYMENT','sugan-kimi-k31'))
