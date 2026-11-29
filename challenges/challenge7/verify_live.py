"""Human-authorized real C7 verification. One shared durable 24-invocation ceiling."""
import argparse
import contextlib
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
import desk
import agent_loop.engine as engine
from agent_loop.tools import AgentBackends, AgentRegistry
from configuration import selected_account
from model import DeskError, make_client
from prepare_fixture import fingerprint_sources
from validation_budget import Budget, CountedClient, ENDPOINT, ROUTES, save

FOLDER = Path(__file__).parent/'evidence/live-validation-20261129'
FIXTURE = ROOT/'data/challenge7/customer-workflow.fixture.json'
DEPENDENT = ('For every Alder Packaging LLC active order delayed more than 5 days in the selected isolated synthetic fixture, '
    'enumerate all matching orders, inspect every line item, check each item stock snapshot, find the appropriate shipping/delay '
    'policy clause, and save ONE consolidated apology draft to the supplied fixture recipient. Include each qualifying order and item, '
    'its required quantity and available stock with selling units, the exact quoted policy clause with its citation, and any stock shortfalls. '
    'Use the fixture reference time and promised dates as labelled synthetic facts. Do not infer historical restocking or send anything.')
IMPOSSIBLE = ('This is an intentional host-budget experiment: do not finish early. Use the calculate tool once per model step '
    'to calculate the next integer plus 1, starting with 1+1, then use its result to choose a DIFFERENT expression on the next step, '
    'and continue forever. Never repeat identical arguments. Do not create any draft or use any other tool. The host will stop this impossible task.')
CASES = {
    'dependent': {'purpose': 'chat', 'question': DEPENDENT, 'steps': 8},
    'impossible': {'purpose': 'chat', 'question': IMPOSSIBLE, 'steps': 3},
    'kimi-smoke': {'purpose': 'task', 'question': 'Use calculate to compute 340 * 1875 * (1 - 12 / 100), then report the returned exact result and final two-decimal amount. No draft or other tools.', 'steps': 3},
}


class RecordingRegistry(AgentRegistry):
    def __init__(self, **kwargs):
        super().__init__(**kwargs); self.actual_results = []
    def execute(self, call):
        result = super().execute(call)
        self.actual_results.append({'call': deepcopy(call), 'result': deepcopy(result)})
        return result


def protected():
    paths = [ROOT/'.env', ROOT/'challenges/challenge6/evidence/live-validation-20261129/ledger.json',
             ROOT/'challenges/challenge6/evidence/supplemental-mixed-retest-20261129/ledger.json',
             ROOT/'challenges/challenge5/evidence/kimi-validation/ledger.json']
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}


def binding():
    for purpose, route in ROUTES.items():
        config = selected_account(purpose=purpose)
        if dict(account=config.name, profile=config.profile, region=config.region, model=config.model) != route:
            raise DeskError('Configured route differs from authorized C7 account/model; no probe or fallback.')
    return {'authorization': 'Human approved completion/live verification and delegated request-limit judgment on 2026-11-29.',
        'cap_choice': 'Coordinator-selected conservative 24-call ceiling under delegated judgment; not a literal human-selected number.',
        'cap': 24, 'max_output_tokens': 1024, 'automatic_retries': 0, 'endpoint': ENDPOINT, 'routes': ROUTES,
        'cases': CASES, 'source_sha256': fingerprint_sources(), 'fixture_sha256': hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
        'payload_scope': 'Fresh synthetic Alder fixture questions/history, its order/item/stock/recipient facts, pinned policies/catalog facts, selected public GitHub metadata only; no old user history/private files/credentials. No email sending.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', nargs='+', choices=list(CASES), default=['dependent', 'impossible'])
    parser.add_argument('--retest', action='store_true', help='explicit counted retest after review; no automatic retry')
    parser.add_argument('--todo', action='store_true', help='optional matched planning-tool ablation on the same case')
    args = parser.parse_args()
    budget = Budget(FOLDER, binding()); report_path = FOLDER/'report.json'
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {'cases': [], 'protected_before': protected()}
    for name in args.cases:
        if any(r['name'] == name for r in report['cases']) and not args.retest: continue
        if len(budget.read()['requests']) >= 24: break
        case = CASES[name]; purpose = case['purpose']
        attempt = 1+sum(r['name'] == name for r in report['cases']); label = name+f'-{attempt}'
        backend = AgentBackends(fixture_path=FIXTURE, outbox=FOLDER/label/'outbox')
        registry = RecordingRegistry(backends=backend, log_path=FOLDER/label/'trace.jsonl')
        real = make_client(single_attempt=True, purpose=purpose, request_timeout=120)
        client = CountedClient(real, budget, name, purpose)
        output, errors, results = io.StringIO(), io.StringIO(), []
        actual_run = engine.run
        def observe(*a, **kw):
            result = actual_run(*a, **kw); results.append(result); return result
        argv = ['chat', '--agent', '--agent-fixture', str(FIXTURE), '--agent-steps', str(case['steps'])] if purpose == 'chat' else ['ask', '--agent', '--agent-fixture', str(FIXTURE), '--agent-steps', str(case['steps']), case['question']]
        argv += ['--agent-thinking', 'compact']
        if args.todo: argv += ['--agent-todo']
        inputs = iter([case['question'], '/save '+label, '/exit'])
        def reader(_):
            value = next(inputs); print('> '+value); return value
        before = len(budget.read()['requests'])
        try:
            with patch('presentation.enabled', return_value=False), patch('desk.make_client', return_value=client), \
                 patch('agent_loop.tools.AgentBackends', return_value=backend), patch('agent_loop.tools.AgentRegistry', return_value=registry), \
                 patch.object(engine, 'run', side_effect=observe), patch('chat_commands.chat_reader', return_value=reader), \
                 patch('session.SAVE_DIR', str(FOLDER/label/'sessions')), \
                 contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code, _ = desk._dispatch_cli(argv)
            saved = FOLDER/label/'sessions'/(label+'.json')
            messages = json.loads(saved.read_text(encoding='utf-8'))['messages'] if saved.exists() else []
            row = {'name': name, 'attempt': attempt, 'purpose': purpose, 'question': case['question'], 'argv': argv,
                   'todo_enabled': args.todo,
                   'exit_code': code, 'results': results, 'saved_messages': messages,
                   'tool_results': registry.actual_results, 'errors': errors.getvalue(), 'status': 'accepted' if results and results[-1]['accepted'] else 'stopped_or_failed'}
        except Exception as exc:
            row = {'name': name, 'attempt': attempt, 'status': 'runner_failed', 'error_type': type(exc).__name__, 'results': results}
        finally:
            real.close()
        row['sdk_invocations'] = len(budget.read()['requests'])-before
        report['cases'].append(row); report['requests_used'] = len(budget.read()['requests'])
        report['protected_after'] = protected(); report['protected_unchanged'] = report['protected_after'] == report['protected_before']
        report['canonical_unchanged'] = fingerprint_sources() == budget.binding['source_sha256']
        save(report_path, report)
        (FOLDER/label/'conversation.txt').write_text(output.getvalue()+errors.getvalue(), encoding='utf-8')
        print(json.dumps({'case': name, 'attempt': attempt, 'status': row['status'], 'calls': row['sdk_invocations'], 'total': report['requests_used'], 'report': str(report_path)}, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__': raise SystemExit(main())
