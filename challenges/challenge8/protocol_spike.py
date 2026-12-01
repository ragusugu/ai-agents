"""Official SDK compatibility gate; actual local JSON-RPC, never inference."""
import argparse
import asyncio
import importlib.metadata
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
REVISION = '2026-07-28'


def server(transport, port):
    from mcp.server import MCPServer
    app = MCPServer('desk-protocol-spike')

    @app.tool()
    def echo(value: str) -> dict:
        """Return the supplied text without inference or side effects."""
        return {'value': value}

    if transport == 'stdio':
        app.run(transport='stdio')
    else:
        app.run(transport='streamable-http', host='127.0.0.1', port=port,
                stateless_http=True, json_response=True)


def request(method, params=None, ident=1):
    return {'jsonrpc': '2.0', 'id': ident, 'method': method,
            'params': {**(params or {}), '_meta': {
                'io.modelcontextprotocol/protocolVersion': REVISION,
                'io.modelcontextprotocol/clientInfo': {'name': 'desk-spike', 'version': '1'},
                'io.modelcontextprotocol/clientCapabilities': {}}}}


async def stdio_check():
    process = await asyncio.create_subprocess_exec(
        sys.executable, str(Path(__file__).resolve()), '--server', 'stdio',
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE)
    try:
        # Deliberately no initialize and no discovery before this first call.
        payload = request('tools/call', {'name': 'echo', 'arguments': {'value': 'stdio-modern'}})
        process.stdin.write((json.dumps(payload)+'\n').encode())
        await process.stdin.drain()
        raw = await asyncio.wait_for(process.stdout.readline(), timeout=30)
        response = json.loads(raw)
        assert 'result' in response, response
        assert 'stdio-modern' in json.dumps(response), response
        return {'request': payload, 'response': response, 'handshake_sent': False}
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except TimeoutError:
            process.kill()
            await process.wait()


def http_check():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    directory = Path(__file__).parent/'evidence'
    directory.mkdir(exist_ok=True)
    with (directory/'spike-http.log').open('wb') as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                    '--server', 'http', '--port', str(port)],
                                   stdout=log, stderr=log, cwd=ROOT)
        try:
            deadline = time.monotonic()+30
            while True:
                if process.poll() is not None:
                    raise RuntimeError('HTTP server exited; inspect evidence/spike-http.log')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.3):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('HTTP spike startup exceeded 30 seconds')
                    time.sleep(.1)
            payload = request('tools/call', {'name': 'echo', 'arguments': {'value': 'http-modern'}})
            headers = {'Content-Type': 'application/json',
                       'Accept': 'application/json, text/event-stream',
                       'MCP-Protocol-Version': REVISION,
                       'Mcp-Method': 'tools/call', 'Mcp-Name': 'echo'}
            req = Request(f'http://127.0.0.1:{port}/mcp',
                          data=json.dumps(payload).encode(), headers=headers)
            with urlopen(req, timeout=20) as response:
                result = json.loads(response.read())
                assert 'result' in result, result
                assert 'http-modern' in json.dumps(result), result
                assert not response.headers.get('Mcp-Session-Id'), response.headers
                return {'request': payload, 'response': result,
                        'http_status': response.status, 'handshake_sent': False,
                        'session_header': response.headers.get('Mcp-Session-Id')}
        finally:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            else:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


async def main():
    result = {'sdk': importlib.metadata.version('mcp'), 'python': sys.version,
              'protocol': REVISION, 'actual_provider_requests': 0}
    result['stdio'] = await stdio_check()
    result['http'] = await asyncio.to_thread(http_check)
    # Also exercise the selected high-level SDK client, rather than only raw RPC.
    from mcp import Client, StdioServerParameters
    async with Client(StdioServerParameters(command=sys.executable,
            args=[str(Path(__file__).resolve()), '--server', 'stdio'])) as client:
        tools = await client.list_tools()
        output = await client.call_tool('echo', {'value': 'sdk-client'})
        result['sdk_client'] = {'tools': [t.name for t in tools.tools],
                                'response': output.model_dump(mode='json', by_alias=True)}
    destination = Path(__file__).parent/'evidence'/'protocol-spike.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed': True, 'sdk': result['sdk'], 'protocol': REVISION,
                      'transports': ['stdio', 'streamable-http'],
                      'actual_provider_requests': 0, 'evidence': str(destination)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--server', choices=['stdio', 'http'])
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if args.server:
        server(args.server, args.port)
    else:
        asyncio.run(main())
