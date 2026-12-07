"""One async SDK task per Desk session, bridged to the existing synchronous CLI."""
import asyncio
from concurrent.futures import Future, TimeoutError as FutureTimeout
from contextlib import AsyncExitStack
import json
import queue
import threading
import time
from pathlib import Path
import uuid

import httpx2
from mcp import Client, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
from model import DeskError


class Connections:
    def __init__(self, config, *, http_auth=None):
        self.config = config
        # Auth objects belong to this connection, never to process environment.
        # This also permits refreshing short-lived delegated service assertions.
        self.http_auth = dict(http_auth or {})
        if set(self.http_auth) - set(config.servers):
            raise DeskError('HTTP authentication names an unknown MCP server.')
        self.timeout = config.timeout_seconds
        self.inbox = queue.Queue()
        self.ready = Future()
        self.clients, self.discovery, self.unavailable = {}, {}, {}
        self.closed = False
        self.started_at = time.monotonic()
        self.startup_pending = True
        self.log_directory = Path(__file__).resolve().parents[2]/'.desk/mcp-servers'/uuid.uuid4().hex
        self.thread = threading.Thread(target=self._thread_main, name='desk-mcp', daemon=True)
        self.thread.start()
        try:
            self.ready.result(timeout=self.timeout+5)
        except Exception as exc:
            self.close()
            raise DeskError('MCP discovery failed or exceeded its deadline; no local fallback was used.') from exc

    def _thread_main(self):
        try:
            asyncio.run(self._serve())
        except BaseException as exc:
            if not self.ready.done():
                self.ready.set_exception(exc)

    async def _connect(self, alias, server, stack):
        if server.transport == 'stdio':
            from guardrails.mcp import child_environment
            safe_env=child_environment(server,self.log_directory/(alias+'-home'))
            params = StdioServerParameters(command=server.command, args=server.args,
                cwd=server.cwd, env=safe_env)
            self.log_directory.mkdir(parents=True, exist_ok=True)
            errlog = stack.enter_context((self.log_directory/(alias+'.log')).open('w', encoding='utf-8'))
            transport = stdio_client(params, errlog=errlog)
        else:
            import os
            auth = self.http_auth.get(alias)
            if auth is not None and server.bearer_env:
                raise DeskError('MCP HTTP authentication must have one explicit source.')
            headers = {'Authorization': 'Bearer '+os.environ[server.bearer_env]} if server.bearer_env else {}
            http = await stack.enter_async_context(httpx2.AsyncClient(headers=headers,
                auth=auth, timeout=httpx2.Timeout(self.timeout), follow_redirects=False,
                trust_env=False))
            transport = streamable_http_client(server.url, http_client=http, terminate_on_close=False)
        client = await stack.enter_async_context(Client(transport,
            mode='auto' if server.allow_legacy else '2026-07-28',
            read_timeout_seconds=self.timeout, input_required_max_rounds=0))
        version = client.session.protocol_version
        if version != '2026-07-28' and not server.allow_legacy:
            raise DeskError('Configured server does not support required protocol revision 2026-07-28.')
        tools = await self._pages(client, 'list_tools', 'tools')
        self.clients[alias] = client
        self.discovery[alias] = {'tools': tools, 'protocol_version': version,
                                 'prompt': None}
        if server.prompt:
            prompt = await client.get_prompt(server.prompt, server.prompt_arguments)
            self.discovery[alias]['prompt'] = prompt.model_dump(mode='json', by_alias=True)

    async def _pages(self, client, operation, field):
        found, cursor, seen = [], None, set()
        for _ in range(100):
            result = await getattr(client, operation)(cursor=cursor, cache_mode='refresh')
            found.extend(item.model_dump(mode='json', by_alias=True) for item in getattr(result, field))
            if len(found) > 1000:
                raise DeskError('MCP discovery exceeds the explicit 1000-entry limit.')
            cursor = result.next_cursor
            if cursor is None:
                return found
            if cursor in seen:
                raise DeskError('MCP pagination cursor repeated.')
            seen.add(cursor)
        raise DeskError('MCP discovery pagination exceeded 100 pages.')

    async def _serve(self):
        async with AsyncExitStack() as stack:
            # AsyncExitStack and SDK task groups are entered/exited by this same task.
            for alias, server in self.config.servers.items():
                if not server.enabled:
                    continue
                child = AsyncExitStack()
                await stack.enter_async_context(child)
                try:
                    remaining = self.timeout-(time.monotonic()-self.started_at)
                    if remaining <= 0:
                        raise TimeoutError('MCP discovery deadline expired.')
                    async with asyncio.timeout(remaining):
                        await self._connect(alias, server, child)
                except Exception:
                    await child.aclose()
                    self.clients.pop(alias, None)
                    self.discovery.pop(alias, None)
                    if server.required:
                        raise
                    self.unavailable[alias] = 'optional server unavailable; no fallback'
            self.ready.set_result(True)
            while True:
                item = await asyncio.to_thread(self.inbox.get)
                if item is None:
                    break
                alias, method, args, kwargs, seconds, output = item
                if output.cancelled():
                    continue
                try:
                    async with asyncio.timeout(seconds):
                        if method == '_catalog':
                            value = await self._pages(self.clients[alias], *args)
                        else:
                            value = await getattr(self.clients[alias], method)(*args, **kwargs)
                            value = value.model_dump(mode='json', by_alias=True)
                    if not output.cancelled():
                        output.set_result(value)
                except Exception as exc:
                    if not output.cancelled():
                        output.set_exception(exc)

    def call(self, alias, method, *args, seconds=None, **kwargs):
        if self.closed or alias not in self.clients or not self.thread.is_alive():
            raise DeskError('MCP server is unavailable; no fallback was used.')
        output = Future()
        seconds = min(self.timeout, seconds) if seconds is not None else self.timeout
        if seconds <= 0:
            raise DeskError('MCP request deadline expired before execution.')
        self.inbox.put((alias, method, args, kwargs, seconds, output))
        try:
            return output.result(timeout=seconds+1)
        except (FutureTimeout, KeyboardInterrupt):
            output.cancel()
            # The task has its own bounded deadline; never retry uncertain writes.
            raise DeskError('MCP call interrupted/timed out; effects may be uncertain; no retry was attempted.')
        except Exception as exc:
            # Third-party exceptions may contain URLs or headers; expose no credential material.
            raise DeskError('MCP request failed; no automatic retry or local fallback was used.') from exc

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.inbox.put(None)
        if threading.current_thread() is not self.thread:
            self.thread.join(timeout=self.timeout+5)
        if self.thread.is_alive():
            raise DeskError('MCP cleanup exceeded its deadline; inspect child processes before restarting.')

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
