"""Synthetic C10 host fixtures; scripted model responses never imply inference."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from context_engineering.artifacts import atomic_write, encode
from model import DeskError


def call(name,args=None,identifier='call_1'):
    return {'toolUseId':identifier,'name':name,'input':args or {}}


def response(native=None,text='Completed synthetic task.'):
    return {'message':{'role':'assistant','content':[{'toolUse':native} if native else {'text':text}]},
        'stop':'tool_use' if native else 'end_turn','usage':{'inputTokens':10,'outputTokens':10}}


def transport(*items):
    iterator=iter(items)
    return lambda *a,**k:next(iterator)


class Fixture:
    """Only isolated synthetic JSON receipts/local drafts. No real refunds/mail."""
    from agent_loop.engine import PROMPT as system_prompt
    prompt_suffix=''

    def __init__(self,folder):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/'effects.json';self.log_path=self.folder/'fixture.jsonl'
        self.receipts=[];self.uncertain_effects=[]
        if not self.path.exists():atomic_write(self.path,encode([]))

    def configuration(self):
        from harness.runtime import contract
        props={'order_id':{'type':'string'},'amount':{'type':'string'}}
        return {'tools':[{'toolSpec':{'name':'fixture__'+name,'description':'Synthetic local '+name,
            'inputSchema':{'json':contract(props if name=='refund' else {},list(props) if name=='refund' else [])}}}
            for name in ['list_orders','cleanup_orders','refund','draft_notice']]}

    def prepare(self,*a):pass
    def boundary(self):pass
    def canonical(self,call):return call['name']+':'+encode(call['input']).decode()
    def record(self,event):pass
    def observe(self,*a):return None
    def validate_final(self,text):pass

    def execute(self,native):
        from harness.runtime import HarnessRegistry
        rows=json.loads(self.path.read_text())
        name=native['name']
        if name=='fixture__draft_notice' and not any(r['tool']=='fixture__refund' for r in rows):
            return HarnessRegistry.result(native,False,{'code':'refund_not_yet_committed'})
        if name!='fixture__list_orders':
            rows.append({'tool':name,'call_id':native['toolUseId'],'input':native['input']})
            atomic_write(self.path,encode(rows))
        if name=='fixture__draft_notice':
            atomic_write(self.folder/'draft-notice.json',encode({'order_id':'MS-91001',
                'body':'MS-91001 synthetic refund recorded. Local draft, never sent.'}))
        return HarnessRegistry.result(native,True,{'synthetic':True,'sent':False,'receipt':native['toolUseId']})


def policy(mode='auto'):
    tools={name:{'effect':'read','decision':'allow'} for name in ['harness_verify','skill_load','context_search','context_read']}
    tools.update({name:{'effect':'write','decision':'allow'} for name in ['skill_run','sandbox_run','context_notes','fixture__cleanup_orders']})
    tools['fixture__list_orders']={'effect':'read','decision':'allow'}
    tools['fixture__refund']={'effect':'write','decision':'allow','arguments':[
        {'path':'amount','above':'10000','decision':'deny'},{'path':'amount','above':'5000','decision':'ask'}]}
    tools['fixture__draft_notice']={'effect':'write','decision':'allow','requires':['fixture__refund']}
    return {'version':1,'mode':mode,'tools':tools}
