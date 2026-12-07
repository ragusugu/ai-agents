"""Local regression validator: isolated terminal state, loopback networking only.

No real account state, cloud inference or external network is allowed. Explicit
HTTP/PG/Redis/MCP/Docker fixtures are selected with --services; load is separate.
"""
import argparse,contextlib,ipaddress,os,socket,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT/'tests'))

def loopback_connect(original):
    def connect(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6):
            try:allowed=ipaddress.ip_address(address[0]).is_loopback
            except ValueError:allowed=address[0]=='localhost'
            if not allowed:raise AssertionError('Offline validator forbids external network; no cloud request dispatched.')
        return original(sock,address)
    return connect

def isolated_popen(original,bootstrap,state_root):
    class GuardedPopen(original):
        def __init__(self,*args,**kwargs):
            env=dict(os.environ if kwargs.get('env') is None else kwargs['env'])
            env['PYTHONPATH']=os.pathsep.join([str(bootstrap),str(ROOT/'src'),str(ROOT),env.get('PYTHONPATH','')])
            env['DESK_VERIFY_STATE_DIR']=str(state_root)
            env.setdefault('DESK_API_URL','')
            kwargs['env']=env
            super().__init__(*args,**kwargs)
    return GuardedPopen

def child_guard_source():
    return '''import ipaddress,os,socket
from pathlib import Path
_original=socket.socket.connect
def _connect(sock,address):
    if sock.family in (socket.AF_INET,socket.AF_INET6):
        try:allowed=ipaddress.ip_address(address[0]).is_loopback
        except ValueError:allowed=address[0]=='localhost'
        if not allowed:raise AssertionError('Offline validator forbids external network before dispatch')
    return _original(sock,address)
socket.socket.connect=_connect
from production import terminal
terminal.DEFAULT_STATE=Path(os.environ['DESK_VERIFY_STATE_DIR'])
'''

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--services',action='store_true');parser.add_argument('--pattern',default='test_*.py');parser.add_argument('--start',default='tests');args=parser.parse_args()
    start=(ROOT/args.start).resolve()
    if not start.is_relative_to(ROOT) or not start.is_dir():parser.error('Test discovery must stay inside this project.')
    from production import terminal
    with tempfile.TemporaryDirectory(prefix='desk-offline-client-') as directory,contextlib.ExitStack() as stack:
        guard_root=Path(directory);state_root=guard_root/'client';bootstrap=guard_root/'bootstrap';bootstrap.mkdir()
        # Release gates spawn fresh Python processes. Carry the same socket and
        # state isolation into those children before their tests are imported.
        (bootstrap/'sitecustomize.py').write_text(child_guard_source(),encoding='utf-8')
        stack.enter_context(patch.object(terminal,'DEFAULT_STATE',state_root))
        stack.enter_context(patch.object(socket.socket,'connect',loopback_connect(socket.socket.connect)))
        stack.enter_context(patch.object(subprocess,'Popen',isolated_popen(subprocess.Popen,bootstrap,state_root)))
        stack.enter_context(patch.dict(os.environ,{'AWS_EC2_METADATA_DISABLED':'true','DESK_C15_INTEGRATION':'1' if args.services else '0','DESK_C15_LOAD':'0'}))
        # Explicit --direct fixtures cover subprocesses that deliberately start
        # with a minimal environment. Parent tests never read the user's state.
        child_path=os.pathsep.join([str(bootstrap),str(ROOT/'src'),str(ROOT),os.environ.get('PYTHONPATH','')])
        stack.enter_context(patch.dict(os.environ,{'DESK_API_URL':'','DESK_VERIFY_STATE_DIR':str(state_root),'PYTHONPATH':child_path}))
        suite=unittest.defaultTestLoader.discover(str(start),pattern=args.pattern)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
if __name__=='__main__':raise SystemExit(main())
