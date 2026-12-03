"""Actual Desk chat runs canonical offline eval, prints scorecard, saves one turn."""
import contextlib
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
from evaluation.conversation import dispatch
from chat_commands import CHAT_COMMANDS
from challenges.challenge6.test_tool_calling import call,events


class EvalConversationTests(unittest.TestCase):
    def test_real_chat_executes_offline_matrix_and_returns_compact_scorecard(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);sdk=Mock();sdk.converse_stream.return_value={'stream':events(call('evaluate_desk',{'offline':True,'trials':3},'eval'))}
            questions=iter(['Run the offline Desk regression evaluation with three trials.','/save c13-eval','/exit'])
            def execute(tool,question,state):
                value=dispatch(tool,question,state,root=root/'evals');print(value['text']);return value|{'displayed':True}
            out,err=io.StringIO(),io.StringIO()
            with patch('chat_commands.chat_reader',return_value=lambda _:next(questions)),patch('desk.make_client',return_value=sdk),patch('desk._execute_chat_workflow',side_effect=execute), \
                 patch('presentation.enabled',return_value=False),patch('session.SAVE_DIR',str(root/'sessions')),patch('boto3.client',side_effect=AssertionError('NO PROVIDER')), \
                 contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
                desk.cmd_chat(desk.build_parser().parse_args(['chat','--model','offline']))
            self.assertFalse(err.getvalue(),err.getvalue());self.assertEqual(sdk.converse_stream.call_count,1)
            saved=json.loads((root/'sessions/c13-eval.json').read_text());self.assertEqual(len(saved['messages']),2)
            self.assertIn('150trials',saved['messages'][1]['content'][0]['text']);self.assertIn('gate=PASS',saved['messages'][1]['content'][0]['text'])
            self.assertEqual(len(CHAT_COMMANDS),8)
            report=json.loads(next((root/'evals').glob('*/scorecard.json')).read_text());self.assertEqual(report['provider_requests'],0)
            self.assertGreater(report['span_count'],900)


if __name__=='__main__':unittest.main()
