"""Versioned, explicit process/HTTP configuration. No shell expansion."""
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator
from model import DeskError


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    transport: str
    enabled: bool = True
    required: bool = True
    trusted: bool = False
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    cwd: str | None = None
    env: dict[str, str] = Field(default_factory=dict)
    env_refs: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    bearer_env: str | None = None
    allow_tools: list[str] | None = None
    egress_domains: list[str] = Field(default_factory=list)
    prompt: str | None = None
    prompt_arguments: dict[str, str] = Field(default_factory=dict)
    allow_legacy: bool = False

    @model_validator(mode='after')
    def transport_fields(self):
        if self.transport not in {'stdio', 'streamable-http'}:
            raise ValueError('Only stdio and Streamable HTTP are supported.')
        if self.transport == 'stdio':
            if not self.command or self.url or self.bearer_env:
                raise ValueError('Stdio requires a command and no HTTP credentials/URL.')
        else:
            if not self.url or self.command or self.args or self.env or self.env_refs or self.cwd:
                raise ValueError('HTTP requires a URL and no process fields.')
            parsed = urlsplit(self.url)
            if parsed.username or parsed.password or parsed.fragment or parsed.query:
                raise ValueError('URLs cannot contain credentials, query parameters or fragments.')
            if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in {'127.0.0.1', 'localhost', '::1'}):
                raise ValueError('Use HTTPS except for an explicit loopback development server.')
        if self.prompt and not self.trusted:
            raise ValueError('Automatic prompt loading requires an explicitly trusted server.')
        return self


class MCPConfig(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    version: int
    timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    servers: dict[str, ServerConfig]
    security_review: str | None = None

    @model_validator(mode='after')
    def version_and_names(self):
        if self.version != 1 or not self.servers or len(self.servers) > 20:
            raise ValueError('Expected config version 1 with 1–20 servers.')
        if any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', key) for key in self.servers):
            raise ValueError('Use stable 1–32 character alphanumeric server aliases.')
        return self


def load_config(filename):
    try:
        path = Path(filename).resolve()
        config = MCPConfig.model_validate_json(path.read_text(encoding='utf-8'))
        if not any(s.enabled for s in config.servers.values()):
            raise ValueError('At least one server must be enabled.')
        if config.security_review:config.security_review=str((path.parent/config.security_review).resolve())
        # Resolve every explicit reference before launching any process.
        for server in config.servers.values():
            if not server.enabled:
                continue
            for name in [*server.env_refs.values(), *([server.bearer_env] if server.bearer_env else [])]:
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) or name not in os.environ:
                    raise ValueError('A configured environment reference is missing or invalid.')
            server.command = sys.executable if server.command == '{python}' else server.command
            if server.cwd:
                server.cwd = str((path.parent/server.cwd).resolve())
            elif server.transport == 'stdio':
                server.cwd = str(path.parent)
            server.env = {**server.env, **{key: os.environ[value] for key, value in server.env_refs.items()}}
        return config
    except (OSError, ValueError, TypeError) as exc:
        # Do not echo config contents: credentials may have been entered by mistake.
        raise DeskError('Invalid/unavailable MCP configuration; check version, transports and environment references.') from exc
