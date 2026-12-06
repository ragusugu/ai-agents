"""Native C6 transport boundaries, no external model or business effects."""
from copy import deepcopy
import contextlib
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import model

CONFIG={'tools':[{'toolSpec':{'name':'neutral_capability','description':'Synthetic read','inputSchema':{'json':{'type':'object','properties':{}}}}}]}

def events(usage):
    return iter([{'messageStart':{'role':'assistant'}},
                 {'contentBlockStart':{'contentBlockIndex':0,'start':{'toolUse':{'toolUseId':'native-1','name':'neutral_capability'}}}},
                 {'contentBlockDelta':{'contentBlockIndex':0,'delta':{'toolUse':{'input':'{}'}}}},
                 {'contentBlockStop':{'contentBlockIndex':0}},
                 {'messageStop':{'stopReason':'tool_use'}}, {'metadata':{'usage':usage}}])

class NativeBoundary(unittest.TestCase):
    def invoke(self,client,messages,identifier='us.moonshotai.kimi-k3.1'):
        return model.stream_tool_turn(client,identifier,messages,512,'Synthetic',tool_config=CONFIG)

    def client(self):
        client=Mock();client.converse_stream.return_value={'stream':events({'inputTokens':10,'outputTokens':2})};return client

    def history(self):
        return [{'role':'user','content':[{'text':'Synthetic task'}]},
                {'role':'assistant','content':[{'reasoningContent':{'reasoningText':{'text':'ephemeral','signature':'signed-fragment'}}},
                                               {'toolUse':{'toolUseId':'earlier-id','name':'neutral_capability','input':{}}}]},
                {'role':'user','content':[{'toolResult':{'toolUseId':'earlier-id','content':[{'json':{'value':'1.20'}}]}}]}]

    def test_bad_native_usage_cannot_publish_an_executable_tool_selection(self):
        for key in ('inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens'):
            for value in (-1,True,1.5,'2'):
                with self.subTest(key=key,value=value):
                    client=self.client();client.converse_stream.return_value={'stream':events({'inputTokens':10,'outputTokens':2,key:value})}
                    with self.assertRaises(model.DeskError):self.invoke(client,[{'role':'user','content':[{'text':'q'}]}])

    def test_kimi_replay_strips_reasoning_only_and_preserves_ids_and_original(self):
        for identifier in ('us.moonshotai.kimi-k3.1','global.moonshotai.kimi-k3.1','moonshotai.kimi-k3.1'):
            with self.subTest(identifier=identifier):
                history=self.history();original=deepcopy(history);client=self.client();self.invoke(client,history,identifier)
                sent=client.converse_stream.call_args.kwargs['messages']
                self.assertEqual(sent[1]['content'],[original[1]['content'][1]])
                self.assertEqual(sent[2],original[2]);self.assertEqual(history,original)

    def test_other_models_keep_signed_replay_exact(self):
        history=self.history();original=deepcopy(history);client=self.client();self.invoke(client,history,'anthropic.synthetic')
        self.assertEqual(client.converse_stream.call_args.kwargs['messages'],original)
        self.assertEqual(history,original)

    def test_reasoning_only_kimi_history_is_rejected_before_transport(self):
        client=self.client();history=[{'role':'assistant','content':[self.history()[1]['content'][0]]}]
        with self.assertRaises(model.DeskError):self.invoke(client,history)
        client.converse_stream.assert_not_called()

    def test_native_cli_invalid_local_options_make_no_client(self):
        import desk
        for args,env in [([],{'DESK_MAX_TOKENS':'bad'}),([] ,{'DESK_MAX_TOKENS':'0'}),
                         (['--temperature','nan'],{}),([] ,{'DESK_PRICE_CACHE_WRITE':'NaN'})]:
            with self.subTest(args=args,env=env),patch.dict(os.environ,{'DESK_AWS_ACCOUNT':'original','DESK_MODEL':'synthetic',**env}),patch.object(desk,'make_client',side_effect=AssertionError('No inference')) as factory,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(desk.main(['ask','synthetic question','--tools',*args]),1)
                factory.assert_not_called();self.assertNotIn('Traceback',err.getvalue())

    def test_agent_cli_preflights_temperature_and_blank_question(self):
        import desk
        for question,args in [('synthetic',['--temperature','nan']),('   ',[])]:
            with self.subTest(question=question,args=args),patch.dict(os.environ,{'DESK_AWS_ACCOUNT':'original','DESK_MODEL':'synthetic'}),patch.object(desk,'make_client',side_effect=AssertionError('No client before preflight')) as factory,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(desk.main(['ask',question,'--agent',*args]),1)
                factory.assert_not_called()

    def test_rejected_kimi_history_does_not_charge_request_start(self):
        client=self.client();started=Mock();history=[{'role':'assistant','content':[self.history()[1]['content'][0]]}]
        with self.assertRaises(model.DeskError):
            model.stream_tool_turn(client,'us.moonshotai.kimi-k3.1',history,512,'Synthetic',tool_config=CONFIG,on_request=started)
        client.converse_stream.assert_not_called();started.assert_not_called()

if __name__=='__main__':unittest.main()
