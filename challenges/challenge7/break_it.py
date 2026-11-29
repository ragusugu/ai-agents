"""Actual custom IDE bridge probe + one public GitHub GET; no model calls."""
from datetime import datetime, timezone
import argparse
import ast
import io
import json
from pathlib import Path
import subprocess
import sys
import tokenize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
from agent_loop.github_experiment import GitHubBackends
from validation_budget import save

FOLDER = Path(__file__).parent/'evidence/break-it-20261129'


def glue_count(path):
    source = path.read_text(encoding='utf-8')
    excluded = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                excluded.update(range(first.lineno, first.end_lineno+1))
    return sum(bool(line.strip()) and not line.lstrip().startswith('#') and i not in excluded
               for i, line in enumerate(source.splitlines(), 1))


def shared_wiring():
    # Explicit included lines make shared-file glue counting reproducible without
    # counting unrelated core agent implementation or entire shared modules.
    patterns = {
        'src/desk.py': ['backend_type = AgentBackends', "if getattr(args, 'agent_github'", 'from agent_loop.github_experiment',
                        'backend_type = GitHubBackends', 'backend = backend_type(', 'enable_github(registry)', "target.add_argument('--agent-github'"],
        'src/agent_loop/engine.py': ['tool_config=tool_config(registry.definitions)'],
        'src/agent_loop/tools.py': ['def tool_config(definitions=None)', 'for name, (contract, description) in (definitions if definitions is not None'],
    }
    return {name: [i for i, line in enumerate((ROOT/name).read_text().splitlines(), 1) if any(p in line for p in checks)]
            for name, checks in patterns.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-local', action='store_true', help='rerun only local bridge/schema probes and recount source; preserve original HTTP result')
    args = parser.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER/'report.json'
    if path.exists() and not args.refresh_local:
        print('Existing Break It checkpoint retained; no additional HTTP probe.'); return 0
    report = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'started': datetime.now(timezone.utc).isoformat(), 'actual_model_requests': 0}
    argv = [sys.executable, str(Path(__file__).parent/'ide_adapter.py'), '--fixture',
        str(ROOT/'data/challenge7/customer-workflow.fixture.json'), '--trace', str(FOLDER/'ide-tools.jsonl')]
    request = {'id': 'ide-probe-1', 'tool': 'get_order', 'arguments': {'order_id': 'MS-10099'}}
    child = subprocess.run(argv, input=json.dumps(request)+'\n', capture_output=True, text=True, encoding='utf-8', timeout=30, cwd=ROOT)
    report['ide_probe'] = {'argv': argv, 'request': request, 'returncode': child.returncode,
        'stdout': child.stdout, 'stderr': child.stderr, 'actual_ide_client_used': False,
        'boundary': 'Real local subprocess JSON-lines adapter probe; no IDE assistant installed/configured/tested; custom protocol is not MCP.'}
    reply = json.loads(child.stdout)
    assert child.returncode == 0 and reply['id'] == request['id']
    assert reply['result']['toolResult']['content'][0]['json']['data']['order']['order_id'] == 'MS-10099'
    described = subprocess.run([*argv, '--describe'], capture_output=True, text=True, encoding='utf-8', timeout=30, cwd=ROOT)
    assert described.returncode == 0
    assert len(json.loads(described.stdout)['tools']) == 4
    report['schema_probe'] = {'argv': [*argv, '--describe'], 'returncode': described.returncode, 'stdout': described.stdout}
    save(path, report)  # Preserve the successful local probe before HTTP.
    if 'github' not in report:
        backend = GitHubBackends(http_log=FOLDER/'http.jsonl')
        try:
            metadata = backend.get_public_repository('python', 'cpython')
            report['github'] = {'tool': 'get_public_repository', 'arguments': {'owner': 'python', 'repo': 'cpython'}, 'result': metadata, 'status': 'pass'}
        except Exception as exc:
            report['github'] = {'status': 'failed', 'error_type': type(exc).__name__, 'message': str(exc)}
    report['glue_rule'] = 'Nonblank, non-comment physical Python lines excluding AST-identified module/class/function docstrings; includes imports/config/definitions/string literal continuations. Integration total counts third-party adapter, IDE bridge and explicitly listed shared wiring lines only; runner/tests separate.'
    categories = {'third_party_adapter': ROOT/'src/agent_loop/github_experiment.py', 'ide_protocol_bridge': Path(__file__).parent/'ide_adapter.py', 'experiment_runner': Path(__file__), 'focused_tests': Path(__file__).parent/'test_experiments.py'}
    report['glue_lines'] = {name: {'file': p.relative_to(ROOT).as_posix(), 'lines': glue_count(p)} for name, p in categories.items()}
    report['shared_wiring_lines'] = shared_wiring()
    report['integration_only_lines'] = sum(report['glue_lines'][k]['lines'] for k in ['third_party_adapter','ide_protocol_bridge'])+sum(len(v) for v in report['shared_wiring_lines'].values())
    report['counted_source_sha256'] = {p.relative_to(ROOT).as_posix(): __import__('hashlib').sha256(p.read_bytes()).hexdigest() for p in categories.values()}
    report['scaling'] = {'agents': 5, 'systems': 10, 'potential_pairings': 50, 'actual_integrations_built': 1, 'ide_assistants_tested': 0}
    report['http_attempts'] = sum(json.loads(line)['event'] == 'http_requested' for line in (FOLDER/'http.jsonl').read_text().splitlines())
    save(path, report)
    print(json.dumps({'ide_local_probe': child.returncode == 0, 'github': report['github']['status'], 'http_attempts': report['http_attempts'], 'glue_lines': report['integration_only_lines'], 'report': str(path)}, indent=2))


if __name__ == '__main__': main()
