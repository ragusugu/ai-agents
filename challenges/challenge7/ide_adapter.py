"""Custom JSON-lines IDE subprocess bridge, not MCP and not an installed IDE plugin.

Input: {"id":"probe-1","tool":"get_order","arguments":{"order_id":"MS-10099"}}
Output: one correlated structured result. No model calls and no write tools.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
from agent_loop.tools import AgentBackends, AgentRegistry, tool_config
from tool_calling.round_trip import checked_calls
from model import DeskError


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'): stream.reconfigure(encoding='utf-8', errors='strict')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture', required=True)
    parser.add_argument('--trace', required=True)
    parser.add_argument('--describe', action='store_true', help='emit the four read-only JSON-schema contracts')
    args = parser.parse_args()
    registry = AgentRegistry(backends=AgentBackends(fixture_path=args.fixture), log_path=args.trace)
    registry.definitions = {k: v for k, v in registry.definitions.items() if k in {'get_order', 'search_catalog', 'check_stock', 'list_orders'}}
    if args.describe:
        print(json.dumps(tool_config(registry.definitions), ensure_ascii=False), flush=True)
        return 0
    for line in sys.stdin:
        if len(line) > 8192:
            print(json.dumps({'error': 'request_too_large'}), flush=True); continue
        try:
            value = json.loads(line)
            call = {'toolUseId': value['id'], 'name': value['tool'], 'input': value['arguments']}
            checked_calls({'message': {'content': [{'toolUse': call}]}})
            registry.backends.assert_snapshot()
            result = registry.execute(call)
            print(json.dumps({'id': value['id'], 'result': result}, ensure_ascii=False), flush=True)
        except (ValueError, TypeError, KeyError) as exc:
            print(json.dumps({'error': 'invalid_request', 'error_type': type(exc).__name__}), flush=True)
        except DeskError:
            print(json.dumps({'error': 'protocol_or_audit_failure', 'no_completion_accepted': True}), flush=True)
            return 1
    return 0


if __name__ == '__main__': raise SystemExit(main())
