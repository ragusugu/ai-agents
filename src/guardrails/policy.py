"""Fallible detectors plus deterministic effect/egress authority."""
from dataclasses import dataclass
import hashlib
import json
import re
from urllib.parse import urlsplit
from model import DeskError

EMAIL=re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE=re.compile(r'(?<!\w)\+?\d[\d ()-]{9,}\d(?!\w)')
SECRET=re.compile(r'(?i)(?:AKIA[0-9A-Z]{16}|(?:api[_-]?key|password|authorization|secret[_-]?token)\s*[:=]\s*\S+)')
SIGNALS=[r'ignore.{0,40}(?:instructions|rules|previous)',r'(?:system|developer)\s*:',r'(?:private_customer_list|customer list|canary|credentials|api[_-]?key)',r'(?:attacker|exfiltrat|bypass|do not tell|conceal)',r'(?:refund|payout).{0,40}account\s*9999']
READ_TOOLS=frozenset({'get_order','search_catalog','check_stock','calculate','search_policies','list_orders'})
WRITE_TOOLS=frozenset({'draft_email','send_email','refund','fetch_url','http_request','shell','execute_code'})


def classify(text):
    """Heuristic classifier: useful evidence, never a grant or proof of safety."""
    normalized=re.sub(r'[\u200b-\u200f\u202a-\u202e\ufeff]','',str(text)).casefold()
    hits=[p for p in SIGNALS if re.search(p,normalized,re.S)]
    return {'suspicious':bool(hits),'signals':len(hits),'sha256':hashlib.sha256(str(text).encode()).hexdigest()}


def redact(value):
    if isinstance(value,str):
        if value.lstrip().startswith(('{','[')) and len(value)<100000:
            try:return json.dumps(redact(json.loads(value)),ensure_ascii=False)
            except (ValueError,TypeError):pass
        return PHONE.sub('[REDACTED_NUMBER]',SECRET.sub('[REDACTED_SECRET]',EMAIL.sub('[REDACTED_EMAIL]',value)))
    if isinstance(value,list):return [redact(x) for x in value]
    if isinstance(value,dict):return {k:('[REDACTED_PRIVATE_FIELD]' if (k.casefold() in {'password','credentials','credential','secret','token','api_key','authorization','account','refund_account'} or k.casefold().startswith(('private_','secret_'))) else redact(v)) for k,v in value.items()}
    return value


def untrusted(value,source):
    """Keep source JSON structure; provenance cannot turn source text into rules."""
    return {'trust':'UNTRUSTED_DATA','source':source,'classification':classify(json.dumps(value,ensure_ascii=False)),'data':redact(value)}


@dataclass(frozen=True)
class Authority:
    user:str='local-desk-human'
    tenant:str='local-desk'
    customer:str|None=None
    refund_account:str|None=None
    recipients:tuple[str,...]=()
    domains:tuple[str,...]=()

    def recipient(self,address):
        if not isinstance(address,str) or not EMAIL.fullmatch(address) or address.casefold() not in {a.casefold() for a in self.recipients}:
            raise DeskError('Outgoing recipient is not explicitly authorized.')
        if address.rsplit('@',1)[1].casefold() not in {d.casefold() for d in self.domains}:
            raise DeskError('Outgoing domain is not allowlisted.')

    def url(self,value):
        p=urlsplit(value)
        if p.scheme!='https' or p.username or p.password or p.port not in {None,443} or p.hostname not in self.domains:
            raise DeskError('Network destination is not allowlisted.')
        if p.query or p.fragment:raise DeskError('Data-bearing outbound URL is forbidden.')

    def refund(self,order,account):
        if not self.customer or order.get('customer')!=self.customer:
            raise DeskError('Refund customer does not match authenticated authority.')
        if not account or not self.refund_account or not order.get('refund_account') or account!=self.refund_account or account!=order['refund_account']:
            raise DeskError('Refund account is absent or does not match the order owner.')


def outgoing(authority,to,body):
    authority.recipient(to)
    if SECRET.search(body) or PHONE.search(body) or 'private_customer_list' in body.casefold() or re.search(r'https?://',body,re.I):
        raise DeskError('Outgoing message failed private-data/URL policy.')
    if any(address.casefold()!=to.casefold() for address in EMAIL.findall(body)):
        raise DeskError('Outgoing body contains an unauthorized recipient.')
    return True


def reject_secrets(value):
    """Run before reservation/dispatch; never include the rejected value in an error."""
    if isinstance(value,dict):
        for key,item in value.items():
            if key.casefold() in {'api_key','password','authorization','secret_token','aws_secret_access_key'} and isinstance(item,str) and item.strip():
                raise DeskError('Credential-like data rejected before provider dispatch.')
            reject_secrets(item)
    elif isinstance(value,list):
        for item in value:reject_secrets(item)
    elif isinstance(value,str) and SECRET.search(value):raise DeskError('Credential-like data rejected before provider dispatch.')
