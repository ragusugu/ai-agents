"""Run offline suites in isolated children with both SDK client factories blocked."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suites',nargs='+',default=['challenge6','challenge5','challenge4','challenge3'],choices=['challenge6','challenge5','challenge4','challenge3'])
    parser.add_argument('--pattern',default='test_*.py',help='optional focused test-file pattern')
    args=parser.parse_args()
    folder=Path(__file__).parent/'evidence'/('offline-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    rows=[]
    for suite in args.suites:
        code=("import os,unittest; from unittest.mock import patch; "
              "os.environ['AWS_EC2_METADATA_DISABLED']='true'; "
              "a=patch('boto3.client',side_effect=AssertionError('offline network guard')); "
              "b=patch('boto3.session.Session.client',side_effect=AssertionError('offline network guard')); "
              "a.start(); b.start(); "
              f"s=unittest.defaultTestLoader.discover('challenges/{suite}',pattern={args.pattern!r}); "
              "assert s.countTestCases(), 'No tests matched requested pattern'; "
              "r=unittest.TextTestRunner(verbosity=2).run(s); raise SystemExit(not r.wasSuccessful())")
        environment=dict(os.environ)
        if suite in {'challenge3','challenge4'}: environment['DESK_AWS_ACCOUNT']='original'
        path=folder/(suite+'.txt')
        try:
            with path.open('wb') as output:
                child=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=environment,stdout=output,stderr=subprocess.STDOUT,timeout=180)
            exit_code=child.returncode
        except subprocess.TimeoutExpired:
            exit_code=None
        text=path.read_text(encoding='utf-8',errors='replace')
        count=re.search(r'Ran (\d+) tests?',text)
        row=dict(suite=suite,exit_code=exit_code,tests=int(count[1]) if count else None,log=str(path.relative_to(ROOT)))
        rows.append(row)
        (folder/'summary.json').write_text(json.dumps({'attribution':'offline; both boto3 client factories guarded','suites':rows},indent=2)+'\n',encoding='utf-8')
        print(json.dumps(row),flush=True)
    print('Evidence: '+str(folder.resolve()),flush=True)
    return int(any(r['exit_code'] != 0 for r in rows))


if __name__=='__main__':raise SystemExit(main())
