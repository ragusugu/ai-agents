"""Closed API inputs. Identity, permissions, routing and effects are server-owned."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator,model_validator


class Closed(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')


class Chat(Closed):
    message:str=Field(min_length=1,max_length=10000)
    session_id:str|None=None

    @field_validator('message')
    @classmethod
    def nonempty(cls,value):
        if not value.strip():raise ValueError('Nonempty message required.')
        return value

    @field_validator('session_id')
    @classmethod
    def session(cls,value):return str(UUID(value)) if value is not None else None


class Job(Closed):
    kind:Literal['chat','audit','refund','ingest','extract']
    payload:dict


class AdmittedChat(Chat):
    delivery:Literal['stream','background']='background'


class Decision(Closed):
    request_id:str=Field(min_length=1,max_length=128)
    action:Literal['approve','reject','edit']
    amount:str|None=None


class Refund(Closed):
    request:str=Field(min_length=1,max_length=10000)
    order_id:str=Field(pattern=r'^MS-\d{5}$')
    amount:str
    currency:str=Field(pattern=r'^[A-Z]{3}$')
    recipient:str=Field(min_length=3,max_length=200)

    @field_validator('amount')
    @classmethod
    def exact_money(cls,value):
        from durable_workflows.contracts import money
        return money(value)


class AuditRequest(Closed):
    period:str=Field(pattern=r'^(?:seed|\d{4}-Q[1-4])$')


class UploadedSource(Closed):
    name:str=Field(min_length=1,max_length=200)
    content:str=Field(max_length=4_000_000)
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')

    @field_validator('name')
    @classmethod
    def filename(cls,value):
        import re
        if any(c in value for c in '/\\[]<>:"|?*') or any(ord(c)<32 for c in value) or value in {'.','..'} or value.endswith((' ','.')) or re.match(r'(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)',value):
            raise ValueError('Use an ordinary source filename without paths, control characters or citation brackets.')
        return value
    @model_validator(mode='after')
    def integrity(self):
        import hashlib
        try:raw=self.content.encode('utf-8')
        except UnicodeError:raise ValueError('Source is not valid UTF-8 text.') from None
        if len(raw)>4_000_000 or hashlib.sha256(raw).hexdigest()!=self.sha256:raise ValueError('Source byte limit or hash check failed.')
        return self


class IngestRequest(Closed):
    source_group:str=Field(pattern=r'^[0-9a-f]{64}$')
    source_kind:Literal['file','folder']
    files:list[UploadedSource]
    reset:bool=False
    mode:Literal['naive','advanced']='naive'
    chunk_size:int=Field(default=500,ge=1,le=510)
    overlap:int=Field(default=50,ge=0,le=509)

    @model_validator(mode='after')
    def sources(self):
        if self.source_kind=='file' and len(self.files)!=1:raise ValueError('A file update needs exactly one source.')
        if len({r.name for r in self.files})!=len(self.files) or any(not r.name.lower().endswith('.md') for r in self.files):
            raise ValueError('Select unique UTF-8 Markdown filenames.')
        if self.overlap>=self.chunk_size:raise ValueError('Overlap must be smaller than its chunk window.')
        if self.mode=='advanced' and (self.chunk_size!=500 or self.overlap!=50):raise ValueError('Advanced ingestion uses structure-aware chunks; token-window overrides require naive mode.')
        return self


class ExtractRequest(Closed):
    files:list[UploadedSource]=Field(min_length=1)
    max_tokens:int=Field(default=2048,ge=1,le=2048)
    retry_review:bool=False

    @model_validator(mode='after')
    def sources(self):
        from pathlib import PurePath
        if len({PurePath(r.name).stem.casefold() for r in self.files})!=len(self.files):raise ValueError('Email IDs must be unique.')
        if any(PurePath(r.name).suffix.lower() not in {'.txt','.eml'} or len(r.content.encode('utf-8'))>100000 or not r.content.strip() for r in self.files):
            raise ValueError('Select nonempty UTF-8 .txt/.eml emails, at most100000bytes each.')
        return self


class Feedback(Closed):
    passed:bool
    reason:str=Field(min_length=1,max_length=2000)


class Document(Closed):
    name:str=Field(min_length=4,max_length=200)
    body:str=Field(min_length=1,max_length=128000)


class Preference(Closed):
    key:Literal['preferred_courier','confirmation_channel']
    value:str=Field(min_length=1,max_length=100)

    @field_validator('value')
    @classmethod
    def operational_value(cls,value):
        import re
        if not re.fullmatch(r'[A-Za-z][A-Za-z .-]{0,39}',value):
            raise ValueError('Use a short operational label, not contact details or free-form private data.')
        from guardrails.policy import SECRET
        if SECRET.search(value):raise ValueError('Credential-like preferences are forbidden.')
        return value
