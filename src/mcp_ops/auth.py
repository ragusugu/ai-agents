"""Independent bearer validation; keys never enter schemas or tool arguments."""
import os
import math
from pathlib import Path

import jwt
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.shared.exceptions import MCPError

READ = 'meridian:read'
WRITE = 'meridian:write'


class JWTVerifier:
    def __init__(self, key, issuer, audience):
        if len(key.encode()) < 32:
            raise ValueError('The development JWT signing key must be at least 32 bytes.')
        self.key, self.issuer, self.audience = key, issuer, audience

    async def verify_token(self, token):
        try:
            claims = jwt.decode(token, self.key, algorithms=['HS256'], issuer=self.issuer,
                                audience=self.audience,
                                options={'require': ['iss', 'aud', 'exp', 'iat', 'sub']})
            scope = claims.get('scope', '')
            if not isinstance(scope, str) or not isinstance(claims['sub'], str):
                return None
            return AccessToken(token=token, client_id=claims['sub'], subject=claims['sub'],
                               scopes=scope.split(), expires_at=claims['exp'],
                               resource=self.audience, claims={'iss': self.issuer})
        except (jwt.PyJWTError, ValueError, TypeError):
            return None


def http_auth(audience):
    key_path = os.environ.get('MERIDIAN_MCP_KEY_FILE')
    if not key_path:
        raise ValueError('HTTP requires MERIDIAN_MCP_KEY_FILE; use a private development key file.')
    key = Path(key_path).read_text(encoding='utf-8').strip()
    issuer = os.environ.get('MERIDIAN_MCP_ISSUER', 'http://127.0.0.1:8766')
    return JWTVerifier(key, issuer, audience), AuthSettings(
        issuer_url=issuer, resource_server_url=audience,
        validate_token_resource=True, required_scopes=[])


def scope_middleware(enabled):
    async def guard(ctx, call_next):
        if enabled:
            token = get_access_token()
            name = (ctx.params or {}).get('name')
            # Server-owned dispatch policy, independent of tool annotations/list visibility.
            needed = WRITE if ctx.method == 'tools/call' and name == 'draft_email' else READ
            # Discovery is authenticated, but either independent scope may discover tools.
            if ctx.method in {'server/discover', 'tools/list'}:
                allowed = token is not None and bool({READ, WRITE} & set(token.scopes))
            else:
                allowed = token is not None and needed in token.scopes
            if not allowed:
                raise MCPError(code=-32000, message='insufficient_scope',
                               data={'required_scope': needed})
        from .service import REQUEST_SNAPSHOT, REQUEST_DEADLINE
        snapshot = (ctx.meta or {}).get('desk/snapshot')
        if snapshot is not None and (not isinstance(snapshot, str) or len(snapshot) != 64):
            raise MCPError(code=-32602, message='Invalid source snapshot metadata')
        deadline = (ctx.meta or {}).get('desk/deadline-unix')
        if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
            raise MCPError(code=-32602, message='Invalid deadline metadata')
        context_token = REQUEST_SNAPSHOT.set(snapshot)
        deadline_token = REQUEST_DEADLINE.set(deadline)
        try:
            return await call_next(ctx)
        finally:
            REQUEST_SNAPSHOT.reset(context_token)
            REQUEST_DEADLINE.reset(deadline_token)
    return guard
