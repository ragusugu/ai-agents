"""Explicit tool effects and argument constraints; modes never override deny/ask."""
from decimal import Decimal, InvalidOperation
import fnmatch
from jsonschema import Draft202012Validator
from model import DeskError
from .journal import digest

CONTRACT={'type':'object','properties':{
    'version':{'const':1},'mode':{'enum':['read-only','ask-on-write','auto']},
    'tools':{'type':'object','additionalProperties':{'type':'object','properties':{
        'effect':{'enum':['read','write']},'decision':{'enum':['allow','ask','deny']},
        'requires':{'type':'array','maxItems':8,'items':{'type':'string','minLength':1}},
        'arguments':{'type':'array','maxItems':20,'items':{'type':'object','properties':{
            'path':{'type':'string','pattern':'^[A-Za-z_][A-Za-z0-9_.]*$'},
            'above':{'type':'string','pattern':'^[0-9]+(?:\\.[0-9]+)?$'},
            'equals':{},'decision':{'enum':['ask','deny']}},'required':['path','decision'],
            'additionalProperties':False,'oneOf':[{'required':['above']},{'required':['equals']}]}}},
        'required':['effect','decision'],'additionalProperties':False}}},
    'required':['version','mode','tools'],'additionalProperties':False}


class Policy:
    def __init__(self,value):
        try:Draft202012Validator(CONTRACT).validate(value)
        except Exception as exc:raise DeskError('Invalid harness permission policy.') from exc
        self.value=value;self.hash=digest(value)

    def decide(self,call):
        matches=[(name,rule) for name,rule in self.value['tools'].items() if fnmatch.fnmatchcase(call['name'],name)]
        # Ambiguous overlapping rules fail closed rather than depend on JSON order.
        exact=[r for name,r in matches if name==call['name']]
        if len(exact)==1:rule=exact[0]
        elif len(matches)==1:rule=matches[0][1]
        else:return 'deny'
        decision=rule['decision']
        for condition in rule.get('arguments',[]):
            item=call['input']
            try:
                for part in condition['path'].split('.'):item=item[part]
                if 'above' in condition:
                    if type(item) not in (str,int):raise ValueError('exact decimal string or integer')
                    number=Decimal(str(item))
                    if not number.is_finite():raise ValueError('finite')
                    applies=number>Decimal(condition['above'])
                else:applies=item==condition['equals']
            except (KeyError,TypeError,ValueError,InvalidOperation):return 'deny'
            if applies:
                if condition['decision']=='deny':return 'deny'
                if decision!='deny':decision='ask'
        if rule['effect']=='write':
            if self.value['mode']=='read-only':return 'deny'
            if self.value['mode']=='ask-on-write' and decision=='allow':return 'ask'
        return decision

    def rule(self,name):
        matches=[rule for pattern,rule in self.value['tools'].items() if fnmatch.fnmatchcase(name,pattern)]
        return self.value['tools'].get(name) or (matches[0] if len(matches)==1 else None)
