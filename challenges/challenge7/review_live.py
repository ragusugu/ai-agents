"""Offline source/receipt/usage audit of saved real C7 results; zero new calls."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(__file__).parent/'evidence/live-validation-20261129'


def normalized(text): return ' '.join(text.split())


def main():
    ledger = json.loads((FOLDER/'ledger.json').read_text(encoding='utf-8'))
    report = json.loads((FOLDER/'report.json').read_text(encoding='utf-8'))
    fixture = json.loads((ROOT/'data/challenge7/customer-workflow.fixture.json').read_text(encoding='utf-8'))
    rows = ledger['requests']; assert len(rows) <= 24
    assert all(r['max_output_tokens'] == 1024 for r in rows)
    assert sum(c['sdk_invocations'] for c in report['cases']) == len(rows)
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == sha for p, sha in ledger['binding']['source_sha256'].items())
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == sha for p, sha in report['protected_before'].items())
    expected = set(fixture['cases'][0]['expected_eligible_ids'])
    stock = {r['sku']: r for r in fixture['stock_snapshots']}
    comparisons = []
    for case in report['cases']:
        if case['name'] != 'dependent' or case['status'] != 'accepted': continue
        result = case['results'][-1]
        assert result['accepted'] and len(result['draft_receipts']) == 1
        assert len(case['saved_messages']) == 2 and case['saved_messages'][0]['content'][0]['text'] == case['question']
        assert case['saved_messages'][1]['content'][0]['text'] == result['text']
        actual = case['tool_results']
        looked_up = {r['call']['input']['order_id'] for r in actual if r['call']['name'] == 'get_order'}
        assert looked_up == expected
        listings = [r['result']['toolResult']['content'][0]['json']['data'] for r in actual if r['call']['name'] == 'list_orders']
        assert set(r['order_id'] for page in listings for r in page['orders']) == expected
        assert listings[-1]['next_cursor'] is None and listings[-1]['total_matches'] == len(expected)
        checked = {r['call']['input']['sku'] for r in actual if r['call']['name'] == 'check_stock'}
        items = [r for r in fixture['order_items'] if r['order_id'] in expected]
        assert checked == {r['sku'] for r in items}
        for record in actual:
            data = record['result']['toolResult']['content'][0]['json']
            assert data['ok']
            if record['call']['name'] == 'check_stock':
                got = data['data']; source = stock[got['sku']]
                assert got['quantity'] == source['fixture_stock_qty'] and got['selling_unit'] == source['selling_unit']
        receipt = result['draft_receipts'][0]
        draft = json.loads((Path(result['trace']).parent/'outbox'/receipt['file']).read_text(encoding='utf-8'))
        assert draft['sent'] is False and draft['to'] == fixture['recipient_provenance']['address']
        canonical = json.dumps({k:draft[k] for k in ['to','subject','body']}, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
        assert hashlib.sha256(canonical).hexdigest() == receipt['draft_id'] == draft['payload_sha256']
        body = draft['body']; assert set(re.findall(r'MS-\d{5}', body)) == expected
        for item in items:
            line = next(line for line in body.splitlines() if item['sku'] in line)
            cells = [s.strip() for s in line.strip('| ').split('|')]; i = cells.index(item['sku'])
            assert cells[i+1] == str(item['quantity'])
            assert cells[i+2] == str(stock[item['sku']]['fixture_stock_qty'])+' '+stock[item['sku']]['selling_unit']
        assert 'synthetic' in body.lower() and 'snapshot' in body.lower()
        for oid in expected: assert fixture['synthetic_promised_delivery_at'][oid][:10] in body
        passages = [p for r in actual if r['call']['name'] == 'search_policies'
                    for p in r['result']['toolResult']['content'][0]['json']['data']['passages']]
        cited = set(re.findall(r'\[([^\[\]\r\n]+#\d+)\]', body))
        allowed = {p['id'] for p in passages}; assert cited and cited <= allowed
        quotes = re.findall(r'"([^"\n]{20,})"', body)
        assert quotes and all(any(normalized(q) in normalized(p['text']) for p in passages if p['id'] in cited) for q in quotes)
        assert all(p['source'] == 'shipping.md' for p in passages if p['id'] in cited)
        assert 'Effective date: 2025-01-01' in (ROOT/'data/policies/shipping.md').read_text(encoding='utf-8')
        if case.get('todo_enabled'):
            assert result['operations'][0]['tool'] == 'todo_list'
        comparisons.append({'attempt': case['attempt'], 'todo': case.get('todo_enabled', False),
            'steps': result['provider_requests'], 'all_orders_items_stock_quotes_receipt_session': 'pass',
            'draft_id': receipt['draft_id'], 'actual_citations': sorted(cited)})
    impossible = next(c for c in report['cases'] if c['name'] == 'impossible')
    stop = impossible['results'][-1]
    assert stop['stop_reason'] == 'max_steps' and stop['provider_requests'] == 3 and stop['completed_operations'] == 2
    assert len(stop['pending']) == 1 and not stop['draft_receipts'] and not impossible['saved_messages']
    kimi = next(c for c in report['cases'] if c['name'] == 'kimi-smoke' and c['status'] == 'accepted')
    calculation = next(r for r in kimi['tool_results'] if r['call']['name'] == 'calculate')['result']['toolResult']['content'][0]['json']['data']
    assert Decimal(calculation['result']) == Decimal(340)*Decimal(1875)*(1-Decimal(12)/100)
    assert '561000' in kimi['results'][-1]['text'].replace(',', '')
    usage = {k: sum(r.get('usage', {}).get(k, 0) for r in rows) for k in ['inputTokens','outputTokens','cacheReadInputTokens','cacheWriteInputTokens']}
    audit = {'scope': 'offline saved-response/source/receipt verification; zero new calls', 'pass': True,
        'sdk_invocations': len(rows), 'cap': 24, 'unused_calls': 24-len(rows), 'known_usage': usage,
        'requests_without_usage': [r['sequence'] for r in rows if 'usage' not in r], 'cost': 'unknown; no configured price claim',
        'dependent_checks': comparisons, 'impossible_budget_stop': 'pass', 'kimi_native_calculator_replay': 'pass',
        'canonical_file_hashes_match': len(ledger['binding']['source_sha256']), 'protected_env_and_old_ledgers_match': len(report['protected_before']),
        'default_vs_test': 'Default thinking attempt truncated. Successful Sonnet runs explicitly used supported --agent-thinking compact; unmodified provider-default full-task acceptance is not claimed.',
        'schema_revision_note': 'Sonnet success/todo used body maxLength20000. Kimi rejected that unsupported contract, then passed after maxLength10000. Actual Sonnet draft bodies fit10000; final reduced-bound/receipt-UI changes are offline verified, not a new Sonnet live rerun.'}
    (FOLDER/'verification.json').write_text(json.dumps(audit, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(audit, indent=2))


if __name__ == '__main__': main()
