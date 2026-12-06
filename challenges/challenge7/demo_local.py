"""Real local dependent tools/outbox/C5 cache; MOCKED native model decisions/text.

Never calls a provider. Saves reproducible captures under ignored C7 evidence.
"""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'challenges/challenge6')]
from test_tool_calling import events, call
import desk
from agent_loop.engine import run
from agent_loop.limits import Limits
from agent_loop.tools import AgentBackends, AgentRegistry
from prepare_fixture import fingerprint_sources

QUESTION = ('For every Alder Packaging LLC active order delayed more than 5 days in the selected synthetic fixture, '
            'check item stock snapshots and draft one consolidated apology to the supplied recipient quoting the right policy clause. '
            'Do not claim historical restocking or send anything.')


def main():
    folder = Path(__file__).parent/'evidence'/('local-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir(parents=True)
    fixture_path = ROOT/'data/challenge7/customer-workflow.fixture.json'
    before = fingerprint_sources()
    backend = AgentBackends(fixture_path=fixture_path, outbox=folder/'outbox')
    registry = AgentRegistry(backends=backend, log_path=folder/'dependent-trace.jsonl')
    captured, order_data, stock_data, selected_policy = [], {}, {}, []
    stages = [0]
    actual_draft = {}

    def response(**request):
        # An explicit offline scenario adapter, NOT an autonomous LLM or app planner.
        captured.append(deepcopy(request))
        stage = stages[0]; stages[0] += 1
        previous = request['messages'][-1]['content']
        results = {r['toolResult']['toolUseId']: r['toolResult']['content'][0]['json'] for r in previous if 'toolResult' in r}
        if stage == 0:
            stream = events(call('list_orders', {'customer': 'Alder Packaging LLC', 'delayed_more_than_days': 5}, 'list'), reasoning=True)
        elif stage == 1:
            data = results['list']['data']
            assert [r['order_id'] for r in data['orders']] == ['MS-10099', 'MS-10179'] and data['next_cursor'] is None
            stream = events(*(call('get_order', {'order_id': r['order_id']}, r['order_id']) for r in data['orders']))
        elif stage == 2:
            order_data.update({k: v['data'] for k, v in results.items()})
            skus = sorted({r['sku'] for data in order_data.values() for r in data['items']})
            stream = events(*(call('check_stock', {'sku': sku}, sku) for sku in skus),
                call('search_policies', {'query': 'Delayed shipment apology distinguish verified facts carrier estimates not guaranteed arrival dates'}, 'policy'))
        elif stage == 3:
            stock_data.update({k: v['data'] for k, v in results.items() if k != 'policy'})
            assert results['policy']['ok'], results['policy']
            selected_policy.extend(results['policy']['data']['passages'])
            shipping = next(p for p in selected_policy if p['source'] == 'shipping.md' and 'Carrier estimates are not guaranteed' in p['text'])
            anchor = 'Carrier estimates are not guaranteed arrival dates.'
            assert anchor in ' '.join(shipping['text'].split())
            lines = ['Dear Alder Packaging LLC,', 'We are sorry for the delays shown by this isolated synthetic test fixture.',
                     'Fixed test reference: 2026-08-01T12:00:00Z. Promised dates/controlled stock are synthetic test facts.']
            for oid, data in sorted(order_data.items()):
                lines.append(f"{oid}: {data['order']['status']}; test promise {data['promised_delivery_at']}.")
                for item in data['items']:
                    stock = stock_data[item['sku']]
                    lines.append(f"{item['sku']}: ordered {item['quantity']} {stock['selling_unit']}; fixture stock {stock['quantity']} {stock['selling_unit']}.")
            lines.extend([f'Policy: "{anchor}" [{shipping["id"]}]',
                          'These quantities are a controlled snapshot, not proof of restocking, reservation or live warehouse availability.',
                          'This is a local draft only; no message has been sent.'])
            actual_draft.update(to=backend.fixture['recipient_provenance']['address'], subject='Test apology: MS-10099 and MS-10179', body='\n'.join(lines))
            stream = events(call('draft_email', actual_draft, 'draft'))
        elif stage == 4:
            receipt = results['draft']['data']
            assert results['draft']['ok'] and receipt['sent'] is False
            shipping = next(p for p in selected_policy if p['source'] == 'shipping.md' and 'Carrier estimates are not guaranteed' in p['text'])
            stream = events(text=('Created one local apology draft for MS-10099 (Pending, 7 test days late) and MS-10179 '
                '(Shipped, 6 test days late). The draft lists all 7 line items with selling units and controlled stock quantities, '
                'including zero, partial and sufficient stock. No historical restocking is asserted. '
                f'"Carrier estimates are not guaranteed arrival dates." [{shipping["id"]}]\n'
                f"Draft {receipt['draft_id']}; sent=false. No email was sent. Synthetic fixture facts are labelled."))
        else: raise AssertionError('Unexpected extra mocked model request')
        return {'stream': stream}

    client = Mock(); client.converse_stream.side_effect = response
    output, errors = io.StringIO(), io.StringIO()
    argv = ['chat', '--agent', '--agent-fixture', str(fixture_path), '--agent-outbox', str(folder/'outbox')]
    actual_run = run
    final_results = []
    def dispatched(question, args, **kwargs):
        result = actual_run(question, registry=registry, limits=desk._agent_limits(args, kwargs['model']),
                            on_text=kwargs.pop('emit'), progress=kwargs.pop('progress', desk.ui.progress_event), **kwargs)
        final_results.append(result)
        return result

    with patch('boto3.client', side_effect=AssertionError('NO PROVIDER')), \
         patch('boto3.session.Session.client', side_effect=AssertionError('NO PROVIDER')), \
         patch.dict(os.environ, {'DESK_EMBED_OFFLINE': '1', 'HF_HUB_OFFLINE': '1', 'AWS_EC2_METADATA_DISABLED': 'true'}), \
         patch('desk.make_client', return_value=client) as factory, patch('desk.get_model', return_value='MOCK-native-chat-model'), \
         patch('desk._agent_run', side_effect=dispatched), patch('presentation.enabled', return_value=False), \
         patch('chat_commands.chat_reader', return_value=Mock(side_effect=[QUESTION, '/save c7_dependent', '/exit'])), \
         patch('session.SAVE_DIR', str(folder/'sessions')), redirect_stdout(output), redirect_stderr(errors):
        desk.cmd_chat(desk.build_parser().parse_args(argv))
    assert final_results and final_results[0]['accepted'], final_results or errors.getvalue()
    result = final_results[0]
    assert result['provider_requests'] == 5 and len(result['draft_receipts']) == 1
    saved = json.loads((folder/'sessions/c7_dependent.json').read_text(encoding='utf-8'))
    assert len(saved['messages']) == 2 and saved['messages'][1]['content'][0]['text'] == result['text']
    receipt = result['draft_receipts'][0]
    draft = json.loads((folder/'outbox'/receipt['file']).read_text(encoding='utf-8'))
    assert draft['body'] == actual_draft['body'] and draft['sent'] is False
    assert factory.call_args.kwargs['purpose'] == 'chat'

    # Impossible task: keep requesting DIFFERENT valid arithmetic, so max-steps,
    # rather than repeat detection or an early refusal, is the observed stop.
    impossible_backend = AgentBackends(fixture_path=fixture_path, outbox=folder/'impossible-outbox')
    impossible_client = Mock()
    impossible_client.converse_stream.side_effect = [{'stream': events(call('calculate', {'expression': str(n)+'+1'}, f'calc-{n}'))} for n in range(3)]
    with patch('boto3.client', side_effect=AssertionError('NO PROVIDER')), patch('boto3.session.Session.client', side_effect=AssertionError('NO PROVIDER')):
        impossible = run('Continue distinct calculations forever; never finish.', client=impossible_client,
            model='MOCK-native-task-model', limits=Limits(3, 120, 64000),
            registry=AgentRegistry(backends=impossible_backend, log_path=folder/'impossible-trace.jsonl'))
    assert impossible['stop_reason'] == 'max_steps' and impossible['completed_operations'] == 2
    assert impossible['provider_requests'] == 3 and len(impossible['pending']) == 1
    assert fingerprint_sources() == before
    report = {'attribution': 'MOCKED native model selection/text; REAL local dispatcher, tools, cached CPU BGE/MiniLM policy retrieval and outbox/session writes',
        'actual_provider_requests': 0, 'canonical_files_unchanged': len(before), 'argv': ['desk', *argv],
        'typed_inputs': [QUESTION, '/save c7_dependent', '/exit'], 'dependent': result,
        'actual_draft_envelope': draft, 'stock_results': stock_data, 'policy_passages': selected_policy,
        'impossible_question': 'Continue distinct calculations forever; never finish.', 'impossible': impossible,
        'saved_successful_messages': len(saved['messages']), 'stderr': errors.getvalue()}
    code_paths = [ROOT/'src/model.py', ROOT/'src/desk.py', ROOT/'src/tool_calling/registry.py',
                  *sorted((ROOT/'src/agent_loop').glob('*.py')), Path(__file__)]
    report['implementation_sha256'] = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in code_paths}
    (folder/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    # Private test reasoning is not retained; native identity survives transport
    # and can be inspected by the focused replay assertion instead.
    for request in captured:
        for message in request['messages']:
            message['content'] = [b for b in message['content'] if 'reasoningContent' not in b]
    (folder/'sdk-mock-requests.json').write_text(json.dumps(captured, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (folder/'terminal.txt').write_text(output.getvalue(), encoding='utf-8')
    print(json.dumps({'dependent_pass': result['accepted'], 'mock_model_requests': result['provider_requests'],
        'real_local_drafts': len(result['draft_receipts']), 'impossible_stop': impossible['stop_reason'],
        'actual_provider_requests': 0, 'canonical_files_unchanged': len(before), 'report': str(folder/'report.json')}, indent=2))


if __name__ == '__main__': main()
