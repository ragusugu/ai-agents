"""Short-lived instance-local MCP credentials, with a fixed destination."""
from urllib.parse import urlsplit
import httpx2

from identity import service_token
from model import DeskError


class DelegatedMCPAuth(httpx2.Auth):
    def __init__(self, principal, signing_file, url):
        self.principal, self.signing_file = principal, signing_file
        self.target = urlsplit(url)

    def auth_flow(self, request):
        target = urlsplit(str(request.url))
        if (target.scheme, target.netloc, target.path.rstrip('/')) != (
            self.target.scheme, self.target.netloc, self.target.path.rstrip('/')):
            raise DeskError('Delegated MCP credential destination differs from its configured server.')
        request.headers['Authorization'] = 'Bearer '+service_token(
            self.principal, self.signing_file, 'sugan-mcp', 'read')
        yield request
