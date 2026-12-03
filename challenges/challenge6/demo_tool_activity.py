"""Approved twelve-question Kimi conversation run; never retries a question."""
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(Path(__file__).parent))
import desk
import presentation as ui
from configuration import selected_account
from model import DeskError, make_client
from tool_calling.registry import Registry
from naive_rag.vector_store import ingest_lock
from live_validation import Budget, CountedClient, ENDPOINT, digest, safe_payload, save
from demo_local import fingerprints

MODEL = 'us.moonshotai.kimi-k3.1'
GUIDE = Path(__file__).with_name('commands.md')
FOLDER = Path(__file__).parent/'evidence/conversation-demo-20261202'


def questions():
    sections = re.findall(r'^## (\d+)\. .*?\n(.*?)(?=^## |\Z)', GUIDE.read_text(encoding='utf-8'), re.M | re.S)
    result = [(int(n), re.search(r'```text\n(.*?)\n```', body, re.S)[1]) for n, body in sections]
    if [n for n, _ in result] != list(range(1, 13)):
        raise DeskError('Expected the twelve numbered original demo questions.')
    return result


class DemoBudget(Budget):
    """Separate authorization; old exhausted ledgers and route constants stay intact."""
    def __init__(self, folder, binding):
        if binding.get('cap') != 24 or binding.get('max_output_tokens') != 2048:
            raise DeskError('This demo is bound to 24 requests and 2048 output tokens.')
        self.cap, self.folder, self.binding = 24, Path(folder), binding
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder/'ledger.json'
        with ingest_lock(self.folder/'budget-lock'):
            if self.path.exists(): self.read()
            else: save(self.path, {'version': 1, 'binding': binding, 'requests': []})

    def reserve(self, *, case, purpose, payload):
        if purpose != 'chat' or case not in self.binding['cases']:
            raise DeskError('Unapproved demo question or purpose.')
        if payload.get('modelId') != MODEL or payload.get('inferenceConfig', {}).get('maxTokens') != 2048:
            raise DeskError('Unapproved provider model or output cap.')
        expected = self.binding['cases'][case]['question']
        if payload.get('messages', [{}])[0] != {'role': 'user', 'content': [{'text': expected}]}:
            raise DeskError('Only the approved question with fresh history may be transmitted.')
        with ingest_lock(self.folder/'budget-lock'):
            value = self.read()
            if len(value['requests']) >= 24:
                raise DeskError('24/24 request budget exhausted; no inference sent.')
            if sum(r['case'] == case for r in value['requests']) >= 2:
                raise DeskError('Question already used its selection/synthesis allowance; no rerun.')
            row = {'sequence': len(value['requests'])+1, 'id': uuid.uuid4().hex, 'case': case,
                   'purpose': purpose, 'reserved_utc': datetime.now(timezone.utc).isoformat(),
                   'payload_sha256': digest(payload), 'model': MODEL, 'max_output_tokens': 2048,
                   'state': 'reserved'}
            value['requests'].append(row)
            save(self.path, value)  # Charge durably before transmission, including failures.
            save(self.folder/('request-%02d.json' % row['sequence']), safe_payload(payload))
        return row


def record_inline(number, output, errors, tools, used, status):
    content = GUIDE.read_text(encoding='utf-8')
    section = re.search(rf'^## {number}\. .*?(?=^## |\Z)', content, re.M | re.S)
    original = section[0]
    if '<!-- actual-demo-20261202 -->' in original:
        raise DeskError('An actual output is already recorded; do not overwrite or rerun it.')
    end_prompt = original.index('```', original.index('```text')+7)+3
    capture = (f'\n\n<!-- actual-demo-20261202 -->\n'
               f'Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. '
               f'Provider calls: **{used}**. Selected tools: {", ".join(tools) or "none"}. '
               f'Application outcome: **{status}**.\n\n```text\n{output.strip()}\n```\n')
    if errors.strip(): capture += f'\nActual error output:\n\n```text\n{errors.strip()}\n```\n'
    capture += f'\n[Full capture and audit evidence](evidence/conversation-demo-20261202/q{number:02d}/conversation.txt).\n'
    replacement = original[:end_prompt]+capture+original[end_prompt:]
    GUIDE.write_text(content[:section.start()]+replacement+content[section.end():], encoding='utf-8')


def main():
    cases = questions()
    route = selected_account(purpose='chat')
    if (route.name, route.model, route.region) != ('sugan', MODEL, 'us-east-1'):
        raise DeskError('Configured chat route differs from explicit approval; stopped.')
    binding = {'authorization': 'Explicit user approval: twelve commands.md questions, 24 total SDK calls, no retries, 2048 output tokens, Kimi Bedrock US East, 2 December 2026.',
               'cap': 24, 'max_output_tokens': 2048, 'endpoint': ENDPOINT,
               'route': {'account_alias': route.name, 'model': route.model, 'region': route.region},
               'cases': {str(n): {'question': q} for n, q in cases}, 'automatic_retries': 0}
    budget = DemoBudget(FOLDER, binding)
    report_path = FOLDER/'report.json'
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {
        'binding': binding, 'cases': [], 'protected_before': fingerprints(),
        'env_sha256_before': hashlib.sha256((ROOT/'.env').read_bytes()).hexdigest(),
        'source_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in [ROOT/'src/desk.py', ROOT/'src/presentation.py', ROOT/'src/tool_calling/round_trip.py']}}
    real = make_client(single_attempt=True, purpose='chat')
    try:
        for number, question in cases:
            if any(c['number'] == number for c in report['cases']): continue
            if any(r['case'] == str(number) for r in budget.read()['requests']):
                raise DeskError('Prior unfinished attempt exists; no automatic rerun permitted.')
            folder = FOLDER/f'q{number:02d}'
            folder.mkdir(parents=True, exist_ok=True)
            registry = Registry(log_path=folder/'tools.jsonl')
            wrapper = CountedClient(real, budget, str(number), 'chat')
            lines = iter([question, f'/save q{number:02d}', '/exit'])
            def reader(_):
                value = next(lines); print('> '+value); return value
            output, errors = io.StringIO(), io.StringIO()
            row = {'number': number, 'question': question, 'status': 'started'}
            report['cases'].append(row); save(report_path, report)
            try:
                # Only transport, input and capture adapters are injected. All model
                # responses and business tool results are real application output.
                with patch.dict(os.environ, {'DESK_MAX_TOKENS': '2048', 'HF_HUB_OFFLINE': '1'}), \
                     patch.object(ui, 'enabled', return_value=False), \
                     patch('chat_commands.chat_reader', return_value=reader), \
                     patch.object(desk, 'make_client', return_value=wrapper), \
                     patch('tool_calling.registry.Registry', return_value=registry), \
                     patch('session.SAVE_DIR', str(folder/'sessions')), \
                     patch.object(desk, '_run_chat_skill', side_effect=DeskError('Selected a skill workflow instead of the approved business-tool demo; no additional workflow run.')), \
                     contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    code, _ = desk._dispatch_cli(['chat'])
                saved_path = folder/f'sessions/q{number:02d}.json'
                saved = json.loads(saved_path.read_text(encoding='utf-8')) if saved_path.exists() else {'messages': []}
                row.update(exit_code=code, saved_messages=saved['messages'],
                           answer=saved['messages'][-1]['content'][0]['text'] if saved['messages'] else None)
                row['status'] = 'accepted' if row['answer'] else 'rejected or failed'
            except Exception as exc:
                row.update(status='runner failed', error_type=type(exc).__name__)
                errors.write(str(exc)+'\n')
            finally:
                row['tool_records'] = registry.records
                rows = [r for r in budget.read()['requests'] if r['case'] == str(number)]
                row['provider_calls'] = len(rows)
                selected = []
                for request in rows:
                    stream_path = FOLDER/('response-%02d.jsonl' % request['sequence'])
                    if stream_path.exists():
                        for line in stream_path.read_text(encoding='utf-8').splitlines():
                            event = json.loads(line)
                            tool = event.get('contentBlockStart', {}).get('start', {}).get('toolUse', {})
                            if tool: selected.append(tool['name'])
                row['selected_tools'] = selected
                row['errors'] = errors.getvalue()
                full = output.getvalue()
                (folder/'conversation.txt').write_text(full+errors.getvalue(), encoding='utf-8')
                body = full.split('> '+question+'\n', 1)[-1].split(f'> /save q{number:02d}', 1)[0]
                record_inline(number, body, errors.getvalue(), selected, len(rows), row['status'])
                report['requests_used'] = len(budget.read()['requests'])
                report['protected_unchanged'] = fingerprints() == report['protected_before']
                report['env_bytes_unchanged'] = hashlib.sha256((ROOT/'.env').read_bytes()).hexdigest() == report['env_sha256_before']
                save(report_path, report)
                print(f'Question {number}/12: {row["status"]}; tools={selected}; calls={len(rows)}; total={report["requests_used"]}/24', flush=True)
    finally:
        real.close()


if __name__ == '__main__': main()
