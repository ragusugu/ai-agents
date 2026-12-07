"""Minimal container entrypoint. Booting a service never invokes a model."""
import argparse
from pathlib import Path
import subprocess
import sys
import uuid

from model import DeskError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component',choices=('api','worker','gateway','mcp','balancer','gate'))
    parser.add_argument('--env',default='/run/secrets/service.env');parser.add_argument('--port',type=int)
    parser.add_argument('--targets',nargs='+')
    args=parser.parse_args()
    if args.component=='gate':
        from production.releases import GATE_TESTS
        for pattern in GATE_TESTS:
            result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests','-p',pattern,'-v'],check=False)
            if result.returncode:return result.returncode
        return 0
    from production.__main__ import main as serve
    nonce=uuid.uuid4().hex
    command=['--component',args.component,'--env',args.env,'--instance',nonce,'--stop-file','/tmp/'+nonce+'.stop']
    if args.port:command+=['--port',str(args.port)]
    if args.targets:command+=['--targets',*args.targets]
    return serve(command)


if __name__=='__main__':
    try:raise SystemExit(main())
    except DeskError as exc:print(str(exc));raise SystemExit(1)
