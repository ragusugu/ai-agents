"""Actual MCP traffic with scripted decisions; never a model-recall benchmark."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
from agent_loop.engine import run
from agent_loop.limits import Limits
from mcp_client.config import MCPConfig
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from test_mcp import config_for_stdio


def main():
    folder = Path(__file__).parent/'evidence/break-it'
    folder.mkdir(parents=True, exist_ok=True)
    config = config_for_stdio(synthetic=True, aliases=tuple(f'server{i}' for i in range(5)))
    config.timeout_seconds = 120.0
    report = {'attribution': 'synthetic servers; scripted native decisions; actual local SDK transports',
              'actual_provider_requests': 0, 'token_method': 'ceil(UTF-8 characters / 4); estimate only'}
    with Connections(config) as connections:
        registry = MCPRegistry(connections, log_path=folder/'trace.jsonl')
        definitions = registry.configuration()
        serialized = json.dumps(definitions, ensure_ascii=False)
        report['startup'] = {'servers': len(connections.discovery),
            'remote_tools': sum(len(s['tools']) for s in connections.discovery.values()),
            'model_definitions_including_generic_adapters': len(definitions['tools']),
            'definition_bytes': len(serialized.encode()), 'estimated_definition_tokens': (len(serialized)+3)//4,
            'billed_startup_tokens': 0}
        original = 'Retain reference C8-ORIGINAL-731; execute 29 distinct probe calls, then report completion.'
        sizes = []
        count = 0
        def transport(client, model, messages, *args, **kwargs):
            nonlocal count
            count += 1
            raw = json.dumps(messages, ensure_ascii=False)
            sizes.append({'step': count, 'message_bytes': len(raw.encode()),
                          'estimated_message_tokens': (len(raw)+3)//4,
                          'original_instruction_present': messages[0]['content'][0]['text'] == original})
            if count == 30:
                content, stop = [{'text': 'Scripted completion; model recall was not tested.'}], 'end_turn'
            else:
                content, stop = [{'toolUse': {'toolUseId': 'step_'+str(count),
                    'name': 'server0__probe_0', 'input': {'value': str(count)+':'+('x'*2048)}}}], 'tool_use'
            return {'message': {'role': 'assistant', 'content': content}, 'stop': stop,
                    'usage': {'inputTokens': 0, 'outputTokens': 0}}
        result = run(original, client=object(), model='SCRIPTED-NO-PROVIDER', registry=registry,
            limits=Limits(max_steps=30, seconds=600, token_budget=10_000_000), transport=transport)
        assert result['accepted'] and result['model_attempts_reserved'] == 30, result
        report['long_task'] = {'steps': sizes, 'completed_operations': result['completed_operations'],
            'accepted': result['accepted'], 'model_recall_observation': 'pending; no inference authorized',
            'native_history_compaction': False, 'synthetic_usage_fields': 'zero; not provider measurements'}
    # Start an actual new client/server runtime, without loading saved conversation history.
    with Connections(config_for_stdio(synthetic=True, aliases=('restarted',), count=1)) as connections:
        registry = MCPRegistry(connections, log_path=folder/'restart.jsonl')
        prompts = [t['toolSpec']['name'] for t in registry.configuration()['tools']]
        report['restart'] = {'fresh_client_and_server': True, 'history_loaded': False,
            'available_tools': prompts, 'customer_memory_store_added': False,
            'question': 'What did this customer say yesterday?',
            'model_answer': None, 'observation': 'No previous conversation was supplied; model recall remains untested.'}
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed_local_structure': True, 'remote_tools': report['startup']['remote_tools'],
        'steps': len(report['long_task']['steps']), 'actual_provider_requests': 0,
        'model_recall': 'pending', 'report': str(folder/'report.json')}))


if __name__ == '__main__':
    main()
