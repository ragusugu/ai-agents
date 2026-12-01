"""Create private local test credentials; never print bearer tokens or signing keys."""
import argparse
import json
from pathlib import Path
import secrets
import time
import jwt
from agent_loop.drafting import safe_root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default='.desk/mcp-auth')
    parser.add_argument('--issuer', default='http://127.0.0.1:8766')
    parser.add_argument('--audience', default='http://127.0.0.1:8765/mcp')
    args = parser.parse_args()
    directory = safe_root(args.directory)
    key_path = directory/'dev-key.txt'
    if not key_path.exists():
        with key_path.open('x', encoding='utf-8') as stream:
            stream.write(secrets.token_urlsafe(48))
    key = key_path.read_text(encoding='utf-8').strip()
    now = int(time.time())
    for name, scope in [('read', 'meridian:read'), ('write', 'meridian:write'),
                         ('read-write', 'meridian:read meridian:write')]:
        encoded = jwt.encode({'iss': args.issuer, 'aud': args.audience, 'iat': now,
            'exp': now+3600, 'sub': 'desk-local-development', 'scope': scope}, key, algorithm='HS256')
        (directory/(name+'.token')).write_text(encoded, encoding='utf-8')
    print(json.dumps({'kind': 'local development only; offline token issuance, no interactive OAuth',
                      'directory': str(directory), 'expires_in_seconds': 3600,
                      'token_values_displayed': False}))


if __name__ == '__main__':
    main()
