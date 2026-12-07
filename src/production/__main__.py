"""Explicit service process entrypoint; no bootstrap, inference or credential copying."""
import argparse
from dataclasses import replace
from pathlib import Path
import signal
import threading

from model import DeskError
from service_configuration import Settings


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--component',choices=('api','worker','gateway','mcp','balancer'),required=True)
    parser.add_argument('--env',required=True);parser.add_argument('--port',type=int)
    parser.add_argument('--instance',required=True);parser.add_argument('--stop-file',required=True)
    parser.add_argument('--mcp-review');parser.add_argument('--tenant')
    parser.add_argument('--targets',nargs='+')
    args=parser.parse_args(argv)
    import re
    if not re.fullmatch(r'[0-9a-f]{32}',args.instance):raise DeskError('Invalid owned service instance.')
    marker=Path(args.stop_file)
    if marker.name!=args.instance+'.stop' or marker.is_symlink():raise DeskError('Invalid owned stop marker.')
    stop=threading.Event()
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:stop.set())
    def watch():
        while not stop.wait(.2):
            if marker.exists():stop.set();return
    threading.Thread(target=watch,daemon=True).start()
    if args.component=='balancer':
        from production.mcp_balancer import create_app
        app=create_app(args.targets or [])
    else:
        settings=Settings.load(args.env,component=args.component)
        if args.mcp_review:settings=replace(settings,mcp_review=args.mcp_review)
        if args.component=='worker':
            from production.worker import Worker
            worker=Worker(settings,tenant=args.tenant)
            try:worker.run(stop)
            finally:worker.close()
            return 0
        if args.component=='mcp':
            from production.mcp_service import create_server
            app=create_server(settings).streamable_http_app(stateless_http=True,json_response=True)
        elif args.component=='api':
            from production.api import create_app
            app=create_app(settings)
        else:
            from production.gateway_service import create_app
            app=create_app(settings)
    if not args.port or not 1024<=args.port<=65535:raise DeskError('Explicit unprivileged service port required.')
    import uvicorn
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=args.port,log_level='warning',access_log=False,timeout_graceful_shutdown=10))
    def shutdown():stop.wait();server.should_exit=True
    threading.Thread(target=shutdown,daemon=True).start()
    try:server.run()
    finally:stop.set()
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except DeskError as exc:print(str(exc));raise SystemExit(1)
    except Exception as exc:print('Service stopped: '+type(exc).__name__+'. Inspect scoped operator diagnostics; no provider fallback.');raise SystemExit(1)
