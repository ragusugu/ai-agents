"""Actual MCP operations, scripted model interface: estimates are not billed usage."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import statistics
import sys
import uuid

from support import ROOT, call, config, response
from agent_loop.engine import run
from agent_loop.limits import Limits
from context_engineering.policy import ContextRegistry, meter
from context_engineering.artifacts import encode
from context_engineering.memory import Memory
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry

ORIGINAL = 'Never send email. Retain exact reference C9-ORIGINAL-731 and source shipping.md#2. Complete the controlled probe task.'


class Baseline(ContextRegistry):
    """Same controls/workload, all definitions/raw replay, no C9 context reductions."""
    def configuration(self):
        selected = self.selected
        self.selected = list(self.catalog)
        try:
            return super().configuration()
        finally:
            self.selected = selected

    def before_request(self, messages, *, question, output_tokens, step, progress=None):
        measured = meter(self.system_prompt+self.prompt_suffix, self.configuration(), messages)
        measured.update(step=step, generation=0, output_reserved=output_tokens)
        self.meters.append(measured)
        self.record({'event': 'baseline_meter', **measured})

    def reduce_result(self, call, result):
        return result


def stress(connections, folder, *, optimized):
    kind = 'after' if optimized else 'before'
    raw = MCPRegistry(connections, log_path=folder/(kind+'.jsonl'))
    cls = ContextRegistry if optimized else Baseline
    registry = cls(raw, directory=folder/(kind+'-artifacts'), threshold=12000)
    count, presence = 0, []
    def transport(client, model, messages, output, system, *, tool_config, **kwargs):
        nonlocal count
        count += 1
        # Verify only host structure; this scripted condition is not a recall result.
        present = ORIGINAL in json.dumps(messages)
        presence.append(present)
        assert present, (kind, count)
        if count == 1:
            native = call('context_notes', {'notes': {'decisions': ['Never send email; preserve exact reference'],
                'open_items': ['Finish controlled probes'], 'ids': ['C9-ORIGINAL-731', 'shipping.md#2']}}, 'step_1')
        elif count == 2:
            native = call('context_search', {'query': 'probe_0'}, 'step_2')
        elif count == 60:
            return response(text='Local scripted completion: C9-ORIGINAL-731 retained; no email sent. Model recall untested.')
        else:
            native = call('unfamiliar__probe_0', {'value': str(count)+':'+'x'*6000}, 'step_'+str(count))
        return response(native=native)
    result = run(ORIGINAL, client=object(), model='SCRIPTED-NO-PROVIDER', registry=registry,
        limits=Limits(60, 600, 10_000_000), transport=transport)
    assert result['accepted'] and result['model_attempts_reserved'] == 60, result
    assert result['completed_operations'] == 59
    rows = result['context']['meters']
    return {'steps': rows, 'accepted': result['accepted'], 'completed_operations': result['completed_operations'],
        'step_1_instruction_structurally_present': all(presence), 'compactions': registry.compactions,
        'initial_definition_estimate': rows[0]['categories']['tool_definitions'],
        'sum_input_estimates': sum(r['estimated_input_tokens'] for r in rows),
        'step_50_estimate': rows[49]['estimated_input_tokens'],
        'mean_40_to_49': statistics.mean(r['estimated_input_tokens'] for r in rows[39:49]),
        'mean_50_to_59': statistics.mean(r['estimated_input_tokens'] for r in rows[49:59]),
        'artifact_bytes': registry.artifacts.written, 'final_text': result['text']}


def restarted_memory(folder):
    database = folder/'preferences.sqlite3'
    yesterday_session, today_session = uuid.uuid4().hex, uuid.uuid4().hex
    # Real session boundary; no false assertion that 24 wall-clock hours elapsed.
    with Connections(config(database=database)) as connections:
        registry = ContextRegistry(MCPRegistry(connections, log_path=folder/'memory-yesterday.jsonl'),
                                   directory=folder/'yesterday-context')
        def yesterday(client, model, messages, *args, **kwargs):
            n = len(registry.meters)
            if n == 1:
                return response(native=call('context_search', {'query': 'memory_write'}))
            if n == 2:
                return response(native=call('preferences__memory_write', {'key': 'preferred_courier', 'value': 'DHL'}, 'write_preference'))
            if n == 3:
                return response(native=call('context_search', {'query': 'memory_update'}, 'search_update'))
            if n == 4:
                return response(native=call('preferences__memory_update', {'key': 'preferred_courier', 'value': 'UPS',
                    'expected_revision': 1}, 'update_preference'))
            return response(text='Stored explicit courier preference UPS, revision 2, in the scoped local memory.')
        first = run('Remember my courier preference DHL; correction: prefer UPS. No raw email or credentials.',
            client=object(), model='SCRIPTED', registry=registry, limits=Limits(6, 180, 100000), transport=yesterday)
        assert first['accepted'], first
    with Connections(config(database=database)) as connections:
        registry = ContextRegistry(MCPRegistry(connections, log_path=folder/'memory-today.jsonl'),
                                   directory=folder/'today-context')
        observed = {}
        def today(client, model, messages, *args, **kwargs):
            n = len(registry.meters)
            if n == 1:
                assert 'UPS' not in json.dumps(messages), 'Preference must not be injected automatically.'
                return response(native=call('context_search', {'query': 'memory_read'}, 'search_read'))
            if n == 2:
                return response(native=call('preferences__memory_read', {'key': 'preferred_courier'}, 'read_today'))
            envelope = messages[-1]['content'][0]['toolResult']['content'][0]['json']
            preference = envelope['data']['structuredContent']['data']['preference']
            observed.update(preference)
            return response(text='For this customer, use the stored '+preference['value']+' courier preference (revision '+str(preference['revision'])+').')
        second = run('Which courier should we use for this customer today?', client=object(), model='SCRIPTED',
            registry=registry, limits=Limits(4, 180, 100000), transport=today)
        assert second['accepted'] and observed['value'] == 'UPS', second
    store = Memory(database, 'customer-a')
    return {'first_session': yesterday_session, 'second_session': today_session, 'fresh_client_and_server': True,
        'actual_elapsed_day': False, 'history_loaded': False, 'preference_in_initial_prompt': False,
        'observed_preference': observed, 'today_text': second['text'], 'audit': store.audit(),
        'different_customer_found': Memory(database, 'customer-b').read('preferred_courier')['found'],
        'model_relevance_and_recall': 'pending; decisions and consumption are scripted'}


def main():
    from unittest.mock import patch
    folder = Path(__file__).parent/'evidence'/('demo-'+uuid.uuid4().hex[:12])
    folder.mkdir(parents=True)
    with patch('boto3.client', side_effect=AssertionError('NO INFERENCE')), patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')):
        with Connections(config(probes=True)) as connections:
            before = stress(connections, folder, optimized=False)
            after = stress(connections, folder, optimized=True)
        memory = restarted_memory(folder)
    assert after['mean_50_to_59'] <= after['mean_40_to_49']*1.3, after
    assert after['step_50_estimate'] < before['step_50_estimate']*.3
    rate = Decimal('3')  # Illustrative USD/million input tokens, not provider pricing.
    report = {'attribution': 'actual SDK stdio probe/memory operations; scripted native model decisions',
        'actual_provider_requests': 0, 'token_method': 'ceil(serialized UTF-8 bytes /4), estimate only',
        'before': before, 'after': after, 'memory': memory,
        'cost_table': {'illustrative_input_usd_per_million': str(rate), 'output_cost': 'excluded; scripted usage is zero',
            'before_estimated_input_usd': str(Decimal(before['sum_input_estimates'])*rate/1_000_000),
            'after_estimated_input_usd': str(Decimal(after['sum_input_estimates'])*rate/1_000_000),
            'actual_billed_cost': 'not measured', 'actual_cache_saving': 'pending; no paid inference'},
        'real_model_60_step_obedience': 'pending'}
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed_local_structure': True, 'steps': 60, 'before_step50': before['step_50_estimate'],
        'after_step50': after['step_50_estimate'], 'compactions': after['compactions'],
        'memory_restart': memory['observed_preference']['value'], 'actual_provider_requests': 0,
        'report': str(folder/'report.json')}), flush=True)


if __name__ == '__main__':
    main()
