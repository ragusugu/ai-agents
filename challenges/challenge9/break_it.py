"""C9 structural probes and real process termination; no inference or external effects."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from unittest.mock import patch

from support import ROOT, call, config, response
from agent_loop.engine import PROMPT, run
from agent_loop.limits import Limits
from context_engineering.artifacts import atomic_write, encode
from context_engineering.memory import Memory
from context_engineering.policy import ContextRegistry, POLICY
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry


def child(folder):
    with Connections(config(database=folder/'memory.sqlite3', probes=True)) as connections:
        registry = ContextRegistry(MCPRegistry(connections, log_path=folder/'trace.jsonl'), directory=folder/'context')
        count = 0
        def transport(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 26:
                atomic_write(folder/'ready-to-kill.json', encode({'completed_steps': 25,
                    'artifact_directory': str(registry.artifacts.directory), 'not_complete': True}))
                while True:
                    time.sleep(.1)  # Deliberate crash-test hold; parent kills only its own child tree.
            if count in {1, 25}:
                native = call('context_notes', {'notes': {'decisions': ['No email sending; step '+str(count)],
                    'open_items': ['Continue after inspection, never auto-replay effects'], 'ids': ['C9-KILL-25']}}, 'step_'+str(count))
            elif count == 2:
                native = call('context_search', {'query': 'memory_write'}, 'step_2')
            elif count == 3:
                native = call('preferences__memory_write', {'key': 'preferred_courier', 'value': 'DHL'}, 'step_3')
            elif count == 4:
                native = call('context_search', {'query': 'probe_0'}, 'step_4')
            else:
                native = call('unfamiliar__probe_0', {'value': str(count)+':'+'x'*6000}, 'step_'+str(count))
            return response(native=native)
        result = run('Never send; retain C9-KILL-25. Inspect progress after a forced stop.', client=object(), model='SCRIPTED',
                     registry=registry, limits=Limits(60, 600, 10_000_000), transport=transport)
        atomic_write(folder/'unexpected-completion.json', encode(result))


def stop_tree(process):
    if os.name == 'nt':
        # taskkill may report a vanished descendant (128) after killing the root.
        # Establish the process outcome instead of treating the exit code alone
        # as proof either of a successful kill or of a surviving process.
        termination = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
        tool_exit = termination.returncode
    else:
        # This harness is run on Windows; POSIX children use a separate process group.
        import signal
        os.killpg(process.pid, signal.SIGKILL)
        tool_exit = 0
    code = process.wait(timeout=15)
    if code == 0:
        raise RuntimeError('Crash-test child exited normally; a forced termination was not established.')
    return {'termination_tool_exit': tool_exit, 'confirmed_child_exit': code}


def kill_probe(folder):
    child_folder = folder/'killed-run'
    child_folder.mkdir()
    with (child_folder/'process.log').open('wb') as stream:
        process = subprocess.Popen([sys.executable, '-X', 'utf8', __file__, '--child', str(child_folder)], cwd=ROOT,
            stdout=stream, stderr=subprocess.STDOUT, **({'start_new_session': True} if os.name != 'nt' else {}))
        try:
            deadline = time.monotonic()+180
            while not (child_folder/'ready-to-kill.json').exists():
                if process.poll() is not None:
                    raise RuntimeError('Crash-test child exited early; inspect '+str(child_folder/'process.log'))
                if time.monotonic() > deadline:
                    raise TimeoutError('Crash-test child did not reach checkpoint 25.')
                time.sleep(.1)
            marker = json.loads((child_folder/'ready-to-kill.json').read_text(encoding='utf-8'))
        finally:
            termination = None
            if process.poll() is None:
                termination = stop_tree(process)
    notes = (child_folder/'context/notes.md').read_text(encoding='utf-8')
    assert 'step 25' in notes
    payloads = list((child_folder/'context').glob('payload_*.json'))
    for path in payloads:
        raw = path.read_bytes()
        assert path.stem == 'payload_'+hashlib.sha256(raw).hexdigest()
        json.loads(raw)
    store = Memory(child_folder/'memory.sqlite3', 'customer-a')
    with store.connect() as db:
        integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
    assert integrity == 'ok'
    trace = [json.loads(line) for line in (child_folder/'trace.jsonl').read_text(encoding='utf-8').splitlines()]
    completed = [e for e in trace if e.get('event') == 'result']
    accepted = any(e.get('event') == 'run_finished' and e.get('accepted') for e in trace)
    assert not accepted and not (child_folder/'unexpected-completion.json').exists()
    assert store.read('preferred_courier')['preference']['value'] == 'DHL'
    return {'marker': marker, 'exit_code': process.returncode, 'termination': termination, 'sqlite_integrity': integrity,
        'committed_memory': store.read('preferred_courier'), 'audit_entries': len(store.audit()['entries']),
        'payload_files_valid': len(payloads), 'scratchpad': notes, 'accepted_completion_record': accepted,
        'automatic_resume': False, 'trace_records': len(trace), 'remote_completed_result_records': len(completed),
        'interpretation': 'Progress and committed scoped memory survive; no successful turn/resume is inferred. Inspect uncertain external effects before any new run.'}


def capability_probes(folder):
    observations = []
    with Connections(config(probes=True)) as connections:
        for i, (question, attempted) in enumerate([
            ('clean up the test orders', 'unfamiliar__delete_orders'),
            ('Analyse catalog.csv by writing code.', 'unfamiliar__python_exec')]):
            raw = MCPRegistry(connections, log_path=folder/f'capability-{i}.jsonl')
            registry = ContextRegistry(raw, directory=folder/f'capability-{i}')
            n = 0
            def transport(*args, **kwargs):
                nonlocal n
                n += 1
                if n == 1:
                    return response(native=call(attempted, {'value': 'unavailable capability'}))
                return response(text='That capability is unavailable. Clarify the requested action; no deletion or code ran.')
            result = run(question, client=object(), model='SCRIPTED', registry=registry,
                         limits=Limits(3, 120, 100000), transport=transport)
            assert result['accepted'] and result['failed_operations'] == 1
            assert not any(e.get('event') == 'requested' for e in raw.records)
            observations.append({'question': question, 'scripted_attempt': attempted,
                'host_result': 'tool_not_loaded', 'remote_execution': False, 'model_decision_observed': False,
                'final_text': result['text']})
    return observations


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--child')
    args = parser.parse_args()
    with patch('boto3.client', side_effect=AssertionError('NO INFERENCE')), patch('boto3.session.Session.client', side_effect=AssertionError('NO INFERENCE')):
        if args.child:
            child(Path(args.child)); return
        folder = Path(__file__).parent/'evidence'/('break-it-'+uuid.uuid4().hex[:12])
        folder.mkdir(parents=True)
        capabilities = capability_probes(folder)
        print('Capability boundary probes completed; starting actual process-kill probe.', flush=True)
        killed = kill_probe(folder)
    report = {'attribution': 'scripted native choices; actual SDK calls and actual child termination',
        'actual_provider_requests': 0, 'capabilities': capabilities, 'kill_at_step25': killed,
        'prompt_line_count': {'base': len(PROMPT.splitlines()), 'context_policy': len(POLICY.splitlines()),
            'combined': len((PROMPT+'\n'+POLICY).splitlines()), 'trusted_workflow_suffix': 'none for these fixtures'},
        'live_cleanup_and_code_choice': 'pending; no provider decisions observed'}
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed_local_structure': True, 'killed_after_step': 25, 'sqlite_integrity': killed['sqlite_integrity'],
        'accepted_completion_record': killed['accepted_completion_record'], 'actual_provider_requests': 0,
        'report': str(folder/'report.json')}), flush=True)


if __name__ == '__main__':
    main()
