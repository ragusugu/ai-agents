"""Opt-in C7 custom integration: unauthenticated public GitHub metadata GET only."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, Request

from pydantic import Field, model_validator
from tool_calling.contracts import Input
from tool_calling.backends import ROOT, ToolError
from .tools import AgentBackends


class RepositoryInput(Input):
    owner: str = Field(pattern=r'^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$')
    repo: str = Field(pattern=r'^[A-Za-z0-9_.-]{1,100}$')

    @model_validator(mode='after')
    def safe_name(self):
        if self.repo in {'.', '..'}: raise ValueError('Invalid repository name.')
        return self


DEFINITION = (RepositoryInput, 'Read PUBLIC GitHub repository metadata by exact owner/repo, e.g. python/cpython. '
    'Unauthenticated fixed-host HTTPS GET only; no arbitrary URL, credentials, private repo access, files, issues, '
    'messages or writes. Returns bounded metadata and exact API provenance. One attempt, redirects rejected; errors are structured.')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None


class GitHubBackends(AgentBackends):
    def __init__(self, *, http_log=None, **kwargs):
        super().__init__(**kwargs)
        self.http_log = Path(http_log) if http_log else ROOT/'.desk/c7-github-http.jsonl'

    def http_record(self, value):
        self.http_log.parent.mkdir(parents=True, exist_ok=True)
        with self.http_log.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(value, ensure_ascii=False)+'\n'); stream.flush(); os.fsync(stream.fileno())

    def get_public_repository(self, owner, repo):
        args = RepositoryInput(owner=owner, repo=repo)
        url = f'https://api.github.com/repos/{args.owner}/{args.repo}'
        request = Request(url, method='GET', headers={'Accept': 'application/vnd.github+json',
            'X-GitHub-Api-Version': '2026-03-10', 'User-Agent': 'Desk-Challenge7-learning'})
        self.http_record({'event': 'http_requested', 'method': 'GET', 'url': url,
                          'at': datetime.now(timezone.utc).isoformat(), 'authenticated': False})
        try:
            with build_opener(NoRedirect()).open(request, timeout=10) as response:
                raw = response.read(262145)
                if len(raw) > 262144: raise ToolError('oversized_response', 'GitHub metadata exceeded the explicit response limit; not clipped.')
                data = json.loads(raw.decode('utf-8'))
                if data.get('private') is not False: raise ToolError('public_only', 'Only explicit public repository metadata is allowed.')
                result = {k: data.get(k) for k in ['full_name', 'html_url', 'description', 'language', 'default_branch',
                    'stargazers_count', 'forks_count', 'open_issues_count', 'archived', 'updated_at']}
                if any(isinstance(v, str) and len(v) > 4096 for v in result.values()):
                    raise ToolError('oversized_response', 'GitHub metadata field exceeds the bound; not clipped.')
                result['source'] = {'url': url, 'method': 'GET', 'api_version': '2026-03-10',
                    'read_at': datetime.now(timezone.utc).isoformat(), 'authenticated': False, 'response_bytes': len(raw)}
                self.http_record({'event': 'http_result', 'url': url, 'status': response.status, 'response_bytes': len(raw)})
                return result
        except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, ValueError, ToolError) as exc:
            self.http_record({'event': 'http_error', 'url': url, 'code': getattr(exc, 'code', type(exc).__name__), 'retry': False})
            if isinstance(exc, ToolError): raise
            raise ToolError('github_unavailable', 'Public GitHub metadata GET failed; no retry, credentials or writes used.') from exc


def enable_github(registry):
    registry.definitions = {**registry.definitions, 'get_public_repository': DEFINITION}
