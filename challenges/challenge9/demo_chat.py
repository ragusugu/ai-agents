"""Actual Desk chat/save/load/reset dispatch, native scripted stream, actual scoped MCP."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
import uuid
from unittest.mock import Mock, patch

from support import ROOT, config, call
sys.path.insert(0, str(ROOT/'challenges/challenge6'))
from test_tool_calling import events
from agent_loop.engine import run
from context_engineering.memory import Memory
import desk


def main():
    folder = Path(__file__).parent/'evidence'/('chat-'+uuid.uuid4().hex[:12])
    folder.mkdir(parents=True)
    database = folder/'memory.sqlite3'
    configured = config(database=database)
    filename = folder/'config.json'
    filename.write_text(configured.model_dump_json(indent=2), encoding='utf-8')
    question = 'Remember that this synthetic customer prefers DHL. Never send email.'
    history = [{'role': role, 'content': [{'text': f'Accepted old {i}: reference MS-{10000+i}; '+('x'*800)}]}
        for i in range(40) for role in ('user', 'assistant')]
    stage, outputs = 0, []
    def transport(**request):
        nonlocal stage
        stage += 1
        if stage == 1:
            assert question in json.dumps(request['messages'])
            assert 'Compacted context data' in json.dumps(request['messages'])
            output = events(call('context_search', {'query': 'memory_write'}, 'search'), reasoning=True)
        elif stage == 2:
            # Schema changes must discard ALL stale signed-prefix reasoning.
            assert 'reasoningContent' not in json.dumps(request['messages'])
            output = events(call('preferences__memory_write', {'key': 'preferred_courier', 'value': 'DHL'}, 'write'))
        elif stage == 3:
            assert '"stored": true' in json.dumps(request['messages'])
            output = events(text='Stored the explicit DHL courier preference in scoped local memory. No email sent.')
        elif stage == 4:
            output = events(text='REJECTED DRAFT MUST NOT BE SAVED', stop='max_tokens')
        else:
            raise AssertionError('Unexpected model request')
        return {'stream': output}
    client = Mock()
    client.converse_stream.side_effect = transport
    def capture(*args, **kwargs):
        result = run(*args, **kwargs)
        outputs.append(result)
        return result
    commands = ['/load long_history', question, 'Cause a controlled interrupted draft.', '/save c9_chat', '/reset', '/exit']
    save = folder/'sessions'
    save.mkdir()
    (save/'long_history.json').write_text(json.dumps({'messages': history, 'model': 'SCRIPTED', 'total_in': 0, 'total_out': 0}), encoding='utf-8')
    stdout, stderr = io.StringIO(), io.StringIO()
    with patch('boto3.client', side_effect=AssertionError('NO INFERENCE')), \
         patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')), \
         patch('desk.make_client', return_value=client), patch('desk.get_model', return_value='SCRIPTED-NATIVE'), \
         patch('agent_loop.engine.run', side_effect=capture), patch('presentation.enabled', return_value=False), \
         patch('chat_commands.chat_reader', return_value=Mock(side_effect=commands)), \
         patch('session.SAVE_DIR', str(save)), patch.dict(os.environ, {'DESK_HISTORY_TOKENS': '100'}), \
         redirect_stdout(stdout), redirect_stderr(stderr):
        desk.cmd_chat(desk.build_parser().parse_args(['chat', '--agent', '--mcp-config', str(filename),
            '--context-engineering', '--context-threshold', '6000', '--agent-seconds', '300']))
    transcript = stdout.getvalue()+stderr.getvalue()
    (folder/'conversation.txt').write_text(transcript, encoding='utf-8')
    assert len(outputs) == 2 and outputs[0]['accepted'] and not outputs[1]['accepted'], outputs
    stored = json.loads((save/'c9_chat.json').read_text(encoding='utf-8'))
    assert stored['messages'][:80] == history and len(stored['messages']) == 82
    assert not any('REJECTED DRAFT' in json.dumps(m) for m in stored['messages'])
    assert 'not saved' in transcript and outputs[0]['context']['compactions'] >= 2
    preference = Memory(database, 'customer-a').read('preferred_courier')
    assert preference['preference']['value'] == 'DHL', preference
    report = {'attribution': 'real Desk chat/option parsing/native stream adapter/MCP/save/load/reset; scripted model',
        'actual_provider_requests': 0, 'mocked_sdk_invocations': stage, 'typed_inputs': commands,
        'initial_accepted_messages': 80, 'saved_messages': len(stored['messages']), 'rejected_draft_saved': False,
        'compactions_first_task': outputs[0]['context']['compactions'], 'memory_survives_reset': preference,
        'first_result': outputs[0], 'failed_result': outputs[1]}
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed': True, 'actual_provider_requests': 0, 'saved_messages': 82,
        'rejected_draft_saved': False, 'compactions': outputs[0]['context']['compactions'], 'report': str(folder/'report.json')}))


if __name__ == '__main__':
    main()
