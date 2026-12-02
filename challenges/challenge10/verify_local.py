"""C10 and affected regressions, guarded provider factories, isolated child logs."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    folder = Path(__file__).parent/'evidence'/('tests-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    suites = [('challenge10', 'test_*.py'), ('challenge9', 'test_*.py'), ('challenge8', 'test_*.py'), ('challenge7', 'test_*.py'),
              ('challenge6', 'test_*.py'), ('challenge3', 'test_chat_completion.py'),
              ('challenge3', 'test_chat_skills.py')]
    rows = []
    for challenge, pattern in suites:
        code = ("import os,unittest;from unittest.mock import patch;os.environ['AWS_EC2_METADATA_DISABLED']='true';"
            "os.environ['DESK_AWS_ACCOUNT']='original';"
            "a=patch('boto3.client',side_effect=AssertionError('NO INFERENCE'));"
            "b=patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE'));a.start();b.start();"
            f"s=unittest.defaultTestLoader.discover('challenges/{challenge}',pattern={pattern!r});"
            "assert s.countTestCases();r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(not r.wasSuccessful())")
        log = folder/(challenge+'-'+pattern.replace('*', 'all')+'.txt')
        with log.open('wb') as stream:
            try:
                status = subprocess.run([sys.executable, '-X', 'utf8', '-c', code], cwd=ROOT,
                    stdout=stream, stderr=subprocess.STDOUT, timeout=360).returncode
            except subprocess.TimeoutExpired:
                status = None
        match = re.search(r'Ran (\d+) tests?', log.read_text(encoding='utf-8', errors='replace'))
        rows.append({'suite': challenge, 'pattern': pattern, 'exit_code': status,
                     'tests': int(match[1]) if match else None, 'log': str(log.relative_to(ROOT))})
        (folder/'summary.json').write_text(json.dumps({'actual_provider_requests': 0,
            'attribution': 'guarded offline/scripted model interfaces; actual local MCP transports in C8/C9', 'suites': rows}, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(rows[-1]), flush=True)
        if status != 0:
            return 1
    print('Evidence: '+str(folder.resolve()), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
