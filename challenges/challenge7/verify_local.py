"""Proportionate C7 and affected C6 regression checks; no network/model calls."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    directory = Path(__file__).parent/'evidence'/('tests-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    directory.mkdir(parents=True)
    rows = []
    for name in ['challenge7', 'challenge6']:
        code = ("import os,unittest;from unittest.mock import patch;os.environ['AWS_EC2_METADATA_DISABLED']='true';"
                "a=patch('boto3.client',side_effect=AssertionError('NO NETWORK'));"
                "b=patch('boto3.session.Session.client',side_effect=AssertionError('NO NETWORK'));a.start();b.start();"
                f"s=unittest.defaultTestLoader.discover('challenges/{name}',pattern='test_*.py');"
                "assert s.countTestCases();r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(not r.wasSuccessful())")
        path = directory/(name+'.txt')
        with path.open('wb') as output:
            try: exit_code = subprocess.run([sys.executable, '-c', code], cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, timeout=180).returncode
            except subprocess.TimeoutExpired: exit_code = None
        match = re.search(r'Ran (\d+) tests?', path.read_text(encoding='utf-8', errors='replace'))
        rows.append({'suite': name, 'exit_code': exit_code, 'tests': int(match[1]) if match else None,
                     'log': path.relative_to(ROOT).as_posix()})
        (directory/'summary.json').write_text(json.dumps({'attribution': 'offline; both SDK factories blocked', 'actual_provider_requests': 0, 'suites': rows}, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(rows[-1]), flush=True)
    print('Evidence: '+str(directory.resolve()), flush=True)
    return int(any(row['exit_code'] != 0 for row in rows))


if __name__ == '__main__': raise SystemExit(main())
