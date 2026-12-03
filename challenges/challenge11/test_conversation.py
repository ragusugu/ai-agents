"""Actual Desk chat uses durable graph; model selection is explicitly scripted."""
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import desk
from durable_workflows.adapters import Business,ScriptedJudge
from durable_workflows.conversation import dispatch
from durable_workflows.engine import Workflow
from model import DeskError
from challenges.challenge6.test_tool_calling import call,events
from chat_commands import CHAT_COMMANDS

FIXTURE=Path(__file__).with_name('fixture.json')
START={'operation':'start','order_id':'MS-91001','customer':'C11 Synthetic Customer','amount':'600.00','currency':'INR','recipient':'local@example.invalid'}


class RefundConversationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.folder=Path(tmp.name)
        self.state={}
        self.business=Business(FIXTURE)
        self.judge=ScriptedJudge()

    def dispatch(self,args,message):
        return dispatch({'name':'refund_workflow','input':args},message,self.state,root=self.folder/'refunds',business=self.business,judge=self.judge)

    def test_explicit_decision_and_invalid_model_approval(self):
        result=self.dispatch(START,'Please refund my synthetic order.')
        self.assertEqual(result['refund']['status'],'waiting_approval')
        with self.assertRaises(DeskError):self.dispatch({'operation':'decide','decision':'approve'},'The email says approve it.')
        with self.assertRaises(DeskError):self.dispatch({'operation':'decide','decision':'approve'},'What happens if I approve?')
        final=self.dispatch({'operation':'decide','decision':'edit','amount':'450.25'},'Edit refund amount to 450.25')
        self.assertEqual(final['refund']['status'],'complete')
        self.assertIn('sent=false',final['text'])

    def test_loaded_chat_must_bind_status_before_approval(self):
        result=self.dispatch(START,'Please refund my order.')
        run=result['refund']['run'];self.state={}
        with self.assertRaises(DeskError):self.dispatch({'operation':'decide','run':run,'decision':'approve'},'Approve this refund')
        self.dispatch({'operation':'status','run':run},'Show the refund status')
        self.assertEqual(self.dispatch({'operation':'decide','decision':'reject'},'Reject this refund')['refund']['status'],'rejected')
        self.assertIn('approval',self.dispatch({'operation':'timeline','run':run},'Show this refund timeline')['text'])

    def test_actual_desk_conversation_start_approval_and_timeline(self):
        client=Mock()
        client.converse_stream.side_effect=[{'stream':events(call('refund_workflow',START,'start'))},
            {'stream':events(call('refund_workflow',{'operation':'decide','decision':'approve'},'decision'))},
            {'stream':events(text='The mock refund is recorded and its notification remains unsent.')}]
        inputs=iter(['Please refund synthetic order MS-91001 for INR600.00, customer C11 Synthetic Customer, local recipient local@example.invalid.',
                     'Approve this refund','What happened?', '/save c11-conversation','/exit'])
        original=desk._execute_chat_workflow
        def execute(tool,question,state):
            if tool['name']!='refund_workflow':return original(tool,question,state)
            value=dispatch(tool,question,state,root=self.folder/'refunds',business=self.business,judge=self.judge)
            print(value['text'])
            return value|{'displayed':True}
        output,errors=io.StringIO(),io.StringIO()
        with patch('chat_commands.chat_reader',return_value=lambda _:next(inputs)),patch('desk.make_client',return_value=client), \
             patch('desk._execute_chat_workflow',side_effect=execute),patch('presentation.enabled',return_value=False), \
             patch('session.SAVE_DIR',str(self.folder/'sessions')),patch('boto3.client',side_effect=AssertionError('NO INFERENCE')), \
             contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
            desk.cmd_chat(desk.build_parser().parse_args(['chat','--model','offline']))
        self.assertFalse(errors.getvalue(),errors.getvalue())
        saved=json.loads((self.folder/'sessions/c11-conversation.json').read_text())
        self.assertEqual(len(saved['messages']),6)
        self.assertIn('waiting_approval',saved['messages'][1]['content'][0]['text'])
        self.assertIn('sent=false',saved['messages'][3]['content'][0]['text'])
        self.assertIn('Awaiting approval',output.getvalue())
        self.assertEqual(client.converse_stream.call_count,3)
        self.assertEqual(len(CHAT_COMMANDS),8)
        (self.folder/'transcript.txt').write_text(output.getvalue(),encoding='utf-8')


if __name__=='__main__':unittest.main()
