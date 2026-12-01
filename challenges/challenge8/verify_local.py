"""Reproducible C8/C7/C6 verification; external public fetch is explicit opt-in."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def external_fetch(folder):
    sys.path.insert(0, str(ROOT/'src'))
    from mcp_client.config import load_config
    from mcp_client.connections import Connections
    from mcp_client.registry import MCPRegistry
    with Connections(load_config(ROOT/'challenges/challenge8/config/with-fetch.json')) as clients:
        registry = MCPRegistry(clients, log_path=folder/'fetch-trace.jsonl')
        output = registry.execute({'name': 'fetch__fetch', 'toolUseId': 'public-fetch',
            'input': {'url': 'https://example.com', 'max_length': 2000, 'raw': True}})
        assert output['toolResult']['content'][0]['json']['ok'], output
        assert 'Example Domain' in json.dumps(output), output
        report = {'attribution': 'actual SDK stdio to unmodified pinned third-party reference server; public GET only',
            'server_package': 'mcp-server-fetch==2026.11.27', 'configured_servers': list(clients.discovery),
            'protocol_versions': {name: item['protocol_version'] for name, item in clients.discovery.items()},
            'meridian_credentials_forwarded': False, 'actual_provider_requests': 0,
            'question': 'Fetch the public example page.', 'call': {'name': 'fetch__fetch',
                'arguments': {'url': 'https://example.com', 'max_length': 2000, 'raw': True}}, 'result': output}
        (folder/'fetch.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps({'fetch_passed': True, 'protocol_versions': report['protocol_versions'],
                          'evidence': str(folder/'fetch.json')}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--external-fetch', action='store_true', help='explicit public network GET; no model inference')
    parser.add_argument('--fetch-only', action='store_true')
    args = parser.parse_args()
    folder = Path(__file__).parent/'evidence'/('tests-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    rows = []
    if not args.fetch_only:
        for challenge in ['challenge8', 'challenge7', 'challenge6']:
            code = ("import os,unittest;from unittest.mock import patch;os.environ['AWS_EC2_METADATA_DISABLED']='true';"
                "a=patch('boto3.client',side_effect=AssertionError('NO INFERENCE'));"
                "b=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));a.start();b.start();"
                f"s=unittest.defaultTestLoader.discover('challenges/{challenge}',pattern='test_*.py');"
                "assert s.countTestCases();r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(not r.wasSuccessful())")
            log = folder/(challenge+'.txt')
            with log.open('wb') as stream:
                try:
                    status = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                        stdout=stream, stderr=subprocess.STDOUT, timeout=360).returncode
                except subprocess.TimeoutExpired:
                    status = None
            match = re.search(r'Ran (\d+) tests?', log.read_text(encoding='utf-8', errors='replace'))
            rows.append({'suite': challenge, 'exit_code': status, 'tests': int(match[1]) if match else None,
                         'log': str(log.relative_to(ROOT))})
            (folder/'summary.json').write_text(json.dumps({'attribution': 'offline models; real local MCP transports in C8',
                'actual_provider_requests': 0, 'suites': rows}, indent=2)+'\n', encoding='utf-8')
            print(json.dumps(rows[-1]), flush=True)
    if args.external_fetch:
        external_fetch(folder)
    elif args.fetch_only:
        parser.error('--fetch-only requires --external-fetch')
    return int(any(row['exit_code'] != 0 for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
