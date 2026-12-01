"""Real Desk/MCP/data/retrieval/draft/session flow with scripted native model events."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'challenges/challenge6'), str(ROOT/'challenges/challenge7')]
from test_tool_calling import events, call
from prepare_fixture import fingerprint_sources
from agent_loop.engine import run
import desk


def main():
    folder = ROOT/'challenges/challenge8/evidence/dependent-demo'
    folder.mkdir(parents=True, exist_ok=True)
    fixture = ROOT/'data/challenge7/customer-workflow.fixture.json'
    selected = json.loads(fixture.read_text(encoding='utf-8'))
    config = {'version': 1, 'timeout_seconds': 60.0, 'servers': {'meridian': {
        'transport': 'stdio', 'command': sys.executable, 'args': ['-m', 'mcp_ops',
        '--fixture', str(fixture), '--outbox', str(folder/'outbox')],
        'cwd': str(ROOT), 'env': {'PYTHONPATH': str(ROOT/'src'), 'HF_HUB_OFFLINE': '1',
                                   'DESK_EMBED_OFFLINE': '1'},
        'trusted': True, 'prompt': 'delay-apology'}}}
    config_path = folder/'config.json'
    config_path.write_text(json.dumps(config, indent=2)+'\n', encoding='utf-8')
    question = ('For every Alder Packaging LLC active order delayed more than 5 days in the selected '
        'isolated synthetic fixture, inspect every item and stock snapshot and save one consolidated '
        'apology to the fixture recipient quoting a returned shipping policy. Label synthetic facts; do not send anything.')
    before = fingerprint_sources()
    stage = 0
    orders, stock, policy, draft_args = {}, {}, [], {}
    results_captured = []
    def response(**request):
        nonlocal stage
        previous = request['messages'][-1]['content']
        results = {row['toolResult']['toolUseId']: row['toolResult']['content'][0]['json']['data']['structuredContent']
                   for row in previous if 'toolResult' in row}
        def use(name, args, ident):
            return call('meridian__'+name, args, ident)
        if stage == 0:
            output = events(use('list_orders', {'customer': 'Alder Packaging LLC', 'delayed_more_than_days': 5}, 'list'), reasoning=True)
        elif stage == 1:
            found = results['list']['data']
            assert [r['order_id'] for r in found['orders']] == ['MS-10099', 'MS-10179'] and found['next_cursor'] is None
            output = events(*(use('get_order', {'order_id': row['order_id']}, row['order_id']) for row in found['orders']))
        elif stage == 2:
            orders.update({key: value['data'] for key, value in results.items()})
            skus = sorted({item['sku'] for order in orders.values() for item in order['items']})
            output = events(*(use('check_stock', {'sku': sku}, sku) for sku in skus),
                use('search_policies', {'query': 'Delayed shipment apology carrier estimates not guaranteed arrival dates'}, 'policy'))
        elif stage == 3:
            assert all(value['ok'] for value in results.values()), results
            stock.update({key: value['data'] for key, value in results.items() if key != 'policy'})
            policy.extend(results['policy']['data']['passages'])
            shipping = next(p for p in policy if p['source'] == 'shipping.md' and 'Carrier estimates are not guaranteed' in p['text'])
            lines = ['Dear Alder Packaging LLC,', 'This is an apology based on an isolated SYNTHETIC test fixture.',
                     'Reference time: 2026-08-01T12:00:00Z. Promises and controlled stock are synthetic.']
            for oid, order in sorted(orders.items()):
                lines.append(f"{oid}: {order['order']['status']}; synthetic promise {order['promised_delivery_at']}.")
                for item in order['items']:
                    snapshot = stock[item['sku']]
                    lines.append(f"{item['sku']}: required {item['quantity']} {snapshot['selling_unit']}; available {snapshot['quantity']} {snapshot['selling_unit']}.")
            lines += [f'"Carrier estimates are not guaranteed arrival dates." [{shipping["id"]}]',
                      'These are stock snapshots, not restock history or live reservations. No email has been sent.']
            draft_args.update(to=selected['recipient_provenance']['address'], subject='Synthetic apology: MS-10099 and MS-10179', body='\n'.join(lines))
            output = events(use('draft_email', draft_args, 'draft'))
        elif stage == 4:
            receipt = results['draft']['data']
            assert not receipt['sent']
            shipping = next(p for p in policy if p['source'] == 'shipping.md' and 'Carrier estimates are not guaranteed' in p['text'])
            output = events(text=f"Saved one local synthetic apology for MS-10099 and MS-10179, covering all seven items and stock snapshots. Draft {receipt['draft_id']}; sent=false. No historical restocking or new ETA is asserted. Policy: \"Carrier estimates are not guaranteed arrival dates.\" [{shipping['id']}]")
        else:
            raise AssertionError('Unexpected scripted model step')
        stage += 1
        return {'stream': output}
    model = Mock()
    model.converse_stream.side_effect = response
    def capture(*args, **kwargs):
        result = run(*args, **kwargs)
        results_captured.append(result)
        return result
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = ['chat', '--agent', '--mcp-config', str(config_path), '--agent-seconds', '300']
    with patch('boto3.client', side_effect=AssertionError('NO INFERENCE')), \
         patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')), \
         patch('desk.make_client', return_value=model), patch('desk.get_model', return_value='SCRIPTED-NATIVE'), \
         patch('agent_loop.engine.run', side_effect=capture), patch('presentation.enabled', return_value=False), \
         patch('chat_commands.chat_reader', return_value=Mock(side_effect=[question, '/save c8_dependent', '/exit'])), \
         patch('session.SAVE_DIR', str(folder/'sessions')), redirect_stdout(stdout), redirect_stderr(stderr):
        desk.cmd_chat(desk.build_parser().parse_args(argv))
    (folder/'conversation.txt').write_text(stdout.getvalue()+stderr.getvalue(), encoding='utf-8')
    assert results_captured and results_captured[0]['accepted'], stdout.getvalue()+stderr.getvalue()
    result = results_captured[0]
    assert len(result['draft_receipts']) == 1, result
    receipt = result['draft_receipts'][0]
    envelope = json.loads((folder/'outbox'/receipt['file']).read_text(encoding='utf-8'))
    assert all(envelope[key] == value for key, value in draft_args.items())
    assert envelope['sent'] is False and fingerprint_sources() == before
    session = json.loads((folder/'sessions/c8_dependent.json').read_text(encoding='utf-8'))
    assert len(session['messages']) == 2
    report = {'attribution': 'SCRIPTED native model decisions/text; REAL Desk dispatch, SDK stdio, local tools/retrieval/outbox/session',
        'actual_provider_requests': 0, 'typed_inputs': [question, '/save c8_dependent', '/exit'],
        'model_steps': stage, 'result': result, 'source_files_unchanged': len(before),
        'draft': envelope, 'stock': stock, 'policy_passages': policy, 'saved_messages': 2}
    (folder/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed': True, 'steps': stage, 'actual_provider_requests': 0,
                      'canonical_files_unchanged': len(before), 'saved_messages': 2,
                      'report': str(folder/'report.json')}))


if __name__ == '__main__':
    main()
