"""Run with PYTHONPATH=src: python -m mcp_ops [--transport streamable-http]."""
import argparse
import os
from .auth import http_auth
from .server import create_server
from .service import MeridianService


def main():
    parser = argparse.ArgumentParser(prog='meridian-ops')
    parser.add_argument('--transport', choices=['stdio', 'streamable-http'], default='stdio')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--fixture')
    parser.add_argument('--outbox')
    parser.add_argument('--db-dir')
    args = parser.parse_args()
    service = MeridianService(fixture=args.fixture, outbox=args.outbox, db_dir=args.db_dir)
    audience = os.environ.get('MERIDIAN_MCP_AUDIENCE', f'http://127.0.0.1:{args.port}/mcp')
    verifier, auth = http_auth(audience) if args.transport != 'stdio' else (None, None)
    app = create_server(service=service, verifier=verifier, auth=auth)
    if args.transport == 'stdio':
        app.run(transport='stdio')
    else:
        app.run(transport='streamable-http', host='127.0.0.1', port=args.port,
                stateless_http=True, json_response=True)


if __name__ == '__main__':
    main()
