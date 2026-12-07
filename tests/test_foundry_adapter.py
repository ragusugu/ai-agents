"""Local protocol validation; no live inference or credential chain."""
import json
from types import SimpleNamespace
import unittest
import httpx
from production.foundry import FoundryBackend,payload,tokens
from gateway import STRONG
from model import DeskError

class FoundryProtocol(unittest.TestCase):
    def native(self):return {'modelId':STRONG,'messages':[{'role':'user','content':[{'text':'Synthetic check'}]}],'inferenceConfig':{'maxTokens':64}}
    def backend(self,handler):return FoundryBackend(SimpleNamespace(foundry_endpoint='https://sugan-desk-ai.services.ai.azure.com/openai/v1',foundry_deployment='sugan-kimi-k31'),http=httpx.Client(transport=httpx.MockTransport(handler)),credential=lambda:'local-fixture-not-a-token')
    def test_exact_usage_cache_partition_and_reasoning_output(self):
        self.assertEqual(tokens({'prompt_tokens':100,'completion_tokens':20,'prompt_tokens_details':{'cached_tokens':30}}),{'inputTokens':70,'outputTokens':20,'cacheReadInputTokens':30,'cacheWriteInputTokens':0,'totalTokens':120})
        with self.assertRaises(DeskError):tokens({'prompt_tokens':1,'completion_tokens':2,'prompt_tokens_details':{'cached_tokens':3}})
    def test_native_tools_and_skill_schema_are_converted(self):
        value=self.native();value['messages'] += [{'role':'assistant','content':[{'toolUse':{'toolUseId':'id1','name':'calculate','input':{'expression':'1+2'}}}]},{'role':'user','content':[{'toolResult':{'toolUseId':'id1','content':[{'json':{'value':'3'}}]}}]}]
        value['outputConfig']={'textFormat':{'type':'json_schema','structure':{'jsonSchema':{'schema':json.dumps({'type':'object'})}}}}
        body=payload(value,'sugan-kimi-k31',False)
        self.assertEqual(body['messages'][-1]['tool_call_id'],'id1');self.assertEqual(body['messages'][-2]['tool_calls'][0]['id'],'id1')
        self.assertEqual(body['response_format']['json_schema']['schema'],{'type':'object'})
    def test_actual_sse_deltas_ids_and_reported_usage(self):
        rows=[{'choices':[{'delta':{'content':'Hello'},'finish_reason':None}]},{'choices':[{'delta':{},'finish_reason':'stop'}]},{'choices':[],'usage':{'prompt_tokens':8,'completion_tokens':2}}]
        wire=''.join('data: '+json.dumps(v)+'\n\n' for v in rows)+'data: [DONE]\n\n'
        seen=[]
        def handle(request):seen.append(json.loads(request.content));return httpx.Response(200,text=wire)
        events=list(self.backend(handle).stream(self.native()))
        self.assertEqual(len(seen),1);self.assertEqual(events[1]['contentBlockDelta']['delta']['text'],'Hello')
        self.assertEqual(events[-1]['metadata']['usage']['outputTokens'],2)
    def test_truncated_stream_and_http_errors_never_retry(self):
        seen=[]
        def handle(request):seen.append(1);return httpx.Response(429)
        with self.assertRaises(DeskError):self.backend(handle).converse(self.native())
        self.assertEqual(len(seen),1)
        with self.assertRaises(DeskError):list(self.backend(lambda r:httpx.Response(200,text='data: [DONE]\n\n')).stream(self.native()))
    def test_wrong_endpoint_and_model_fail_before_transport(self):
        with self.assertRaises(DeskError):FoundryBackend(SimpleNamespace(foundry_endpoint='https://wrong.example/openai/v1',foundry_deployment='sugan-kimi-k31'))
        value=self.native();value['modelId']='other'
        with self.assertRaises(DeskError):payload(value,'sugan-kimi-k31',True)
    def test_foundry_reasoning_replay_survives_without_changing_bedrock(self):
        from model import native_replay_messages,stream_tool_turn
        messages=[{'role':'assistant','content':[{'reasoningContent':{'reasoningText':{'text':'synthetic opaque fixture'}}},{'toolUse':{'toolUseId':'id1','name':'calculate','input':{'expression':'37/2'}}}]}]
        self.assertEqual(len(native_replay_messages(messages,STRONG)[0]['content']),1)
        self.assertIs(native_replay_messages(messages,STRONG,preserve_reasoning=True),messages)
        value=self.native();value['messages']=messages
        self.assertEqual(payload(value,'sugan-kimi-k31',True)['messages'][0]['reasoning_content'],'synthetic opaque fixture')
        def handler(req):
            rows=[{'choices':[{'delta':{'reasoning_content':'synthetic opaque fixture'},'finish_reason':None}]},{'choices':[{'delta':{'tool_calls':[{'index':0,'id':'id1','function':{'name':'calculate','arguments':'{"expression":"37/2"}'}}]},'finish_reason':None}]},{'choices':[{'delta':{},'finish_reason':'tool_calls'}]},{'choices':[],'usage':{'prompt_tokens':8,'completion_tokens':10}}]
            return httpx.Response(200,text=''.join('data: '+json.dumps(r)+'\n\n' for r in rows)+'data: [DONE]\n\n')
        backend=self.backend(handler)
        class Native:
            preserve_reasoning_replay=True
            def converse_stream(self,**kwargs):return {'stream':backend.stream(kwargs)}
        reply=stream_tool_turn(Native(),STRONG,self.native()['messages'],64,'Synthetic fixture',tool_config={})
        self.assertEqual(reply['message']['content'][0]['reasoningContent']['reasoningText']['text'],'synthetic opaque fixture')
        self.assertEqual(reply['message']['content'][1]['toolUse']['toolUseId'],'id1')

if __name__=='__main__':unittest.main()
