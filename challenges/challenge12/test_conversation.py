"""Actual ordinary Desk chat selects the real local C12 pipeline."""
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
from multi_agent.conversation import dispatch
from multi_agent.models import Scripted
from test_audit import fixture
from challenges.challenge6.test_tool_calling import call,events
from chat_commands import CHAT_COMMANDS


class DeskAuditTests(unittest.TestCase):
    def test_actual_chat_runs_local_a2a_pipeline_and_saves_compact_result(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);corpus=fixture(folder/'data');sdk=Mock()
            sdk.converse_stream.return_value={'stream':events(call('audit_orders',{'period':'seed'},'audit'))}
            inputs=iter(['Audit all historical synthetic seed orders by customer.','/save audit-test','/exit'])
            def execute(tool,question,state):
                result=dispatch(tool,question,state,corpus=corpus,model=Scripted(),root=folder/'audits')
                print(result['text']);return result|{'displayed':True}
            output,errors=io.StringIO(),io.StringIO()
            with patch('chat_commands.chat_reader',return_value=lambda _:next(inputs)),patch('desk.make_client',return_value=sdk), \
                 patch('desk._execute_chat_workflow',side_effect=execute),patch('presentation.enabled',return_value=False), \
                 patch('session.SAVE_DIR',str(folder/'sessions')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
                desk.cmd_chat(desk.build_parser().parse_args(['chat','--model','offline']))
            self.assertFalse(errors.getvalue(),errors.getvalue());self.assertEqual(sdk.converse_stream.call_count,1)
            saved=json.loads((folder/'sessions/audit-test.json').read_text())
            self.assertEqual(len(saved['messages']),2);self.assertIn('120/120',saved['messages'][1]['content'][0]['text'])
            self.assertLess(len(saved['messages'][1]['content'][0]['text']),4000);self.assertEqual(len(CHAT_COMMANDS),8)
            report=json.loads(next((folder/'audits').glob('*/report.json')).read_text())
            self.assertEqual(report['a2a_requests'],3);self.assertEqual(len(report['pricing']),6)


if __name__=='__main__':unittest.main()
