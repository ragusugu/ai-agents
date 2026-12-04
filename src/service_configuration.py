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
    def __post_init__(self):
        if self.environment!='local' and (not self.jwks_url or self.provider_mode=='scripted'):raise DeskError('Production identity and actual provider route are required.')
        if not self.internal_public_key:raise DeskError('Internal service verification key is missing.')
        if self.role in {'api','worker'} and not self.internal_key:raise DeskError('Internal signing credential is missing.')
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
            root=Path(values.get('DESK_RUNTIME_ROOT','.desk/c15')),internal_public_key=values.get('DESK_INTERNAL_PUBLIC_KEY',''),role=component)
