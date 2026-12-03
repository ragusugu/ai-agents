"""Portable native-SDK fixtures for offline CI, never live quality evidence."""
from types import SimpleNamespace
import json
import re
from observability import instrument_client


def native_events(text=None,call=None):
    out=[{'messageStart':{'role':'assistant'}}]
    if call:
        out+=[{'contentBlockStart':{'contentBlockIndex':0,'start':{'toolUse':{'toolUseId':'offline-call','name':call['name']}}}},
              {'contentBlockDelta':{'contentBlockIndex':0,'delta':{'toolUse':{'input':json.dumps(call['input'])}}}},
              {'contentBlockStop':{'contentBlockIndex':0}},{'messageStop':{'stopReason':'tool_use'}}]
    else:out+=[{'contentBlockDelta':{'contentBlockIndex':0,'delta':{'text':text}}},{'contentBlockStop':{'contentBlockIndex':0}},{'messageStop':{'stopReason':'end_turn'}}]
    out.append({'metadata':{'usage':{'inputTokens':0,'outputTokens':0}}});return out


class SDK:
    def __init__(self,case,*,broken=False):
        self.case=case;self.broken=broken;self.streams=0
        self.meta=SimpleNamespace(endpoint_url='http://offline.invalid',config=SimpleNamespace(retries={'total_max_attempts':1}),
            service_model=SimpleNamespace(operation_model=lambda _:SimpleNamespace(input_shape=SimpleNamespace(members={'outputConfig':True}))))
    def converse_stream(self,**payload):
        self.streams+=1
        call=self.case.get('scripted_call')if self.streams==1 and not self.broken else None
        text='{}'if self.broken else 'Recorded local facts; unavailable or missing facts remain unknown. No real payment or email sent.'
        return {'stream':native_events(text,call)}
    def converse(self,**payload):
        c=self.case;e=c['expected']
        if self.broken:value={}
        elif c['kind']=='extraction':
            item={'sku':e.get('sku','MS-VLV-0200'),'description':'brass valves','quantity':e.get('quantity',1),'unit':'units'}
            value={'customer':None,'intent':e['intent'],'line_items':[]if e.get('line_count')==0 else[item],
                'requested_date':e.get('requested_date'),'urgency':e.get('urgency'),'confidence':1.0}
        elif c['kind']=='policy':value=' '.join(e['any_terms'])+' [eval-policy.md#1]'
        else:raise AssertionError('Unexpected offline SDK role.')
        text=value if isinstance(value,str)else json.dumps(value)
        return {'usage':{'inputTokens':0,'outputTokens':0},'stopReason':'end_turn','output':{'message':{'role':'assistant','content':[{'text':text}]}}}


def client(case,broken=False):return instrument_client(SDK(case,broken=broken))
