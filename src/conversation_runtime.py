"""Native conversation workflows layered around the selected tool registry."""
from copy import deepcopy
import hashlib
import json
import re
import time
import uuid
from pydantic import ValidationError

from model import DeskError
from skill_tools import IngestInput, StructuredOutputInput, tool_config
from advanced_rag.conversation import EmptyInput
from durable_workflows.conversation import RefundInput, tool_spec as refund_spec
from multi_agent.conversation import AuditInput, tool_spec as audit_spec
from evaluation.conversation import EvalInput, tool_spec as eval_spec

WORKFLOWS = {'structured_output': StructuredOutputInput,
             'ingest_policies': IngestInput, 'answer_documents': EmptyInput, 'refund_workflow': RefundInput, 'audit_orders': AuditInput, 'evaluate_desk': EvalInput}
PROMPT = """
This is one ongoing Desk conversation. Use its successful history for follow-ups.
The supplied business tools can form dependent rounds, including a requested local
email draft; never send email or invent an executed effect. Draft only when asked.
The supplied structured_output, ingest_policies and answer_documents capabilities
run the existing host workflows directly. Select exactly one workflow on its own,
before other tools in this turn; do not mix it with business tools or repeat it.
The evaluate_desk capability runs isolated regression tasks and returns an actual scorecard/trace links. Usage questions never authorize running it; status reads prior results without new inference.
The audit_orders capability runs read-only specialist audits for an explicit available quarter. Current last quarter is not the historical seed spanningJuly2025-June2026; clarify scope. Status returns an existing report without repeating inference.
The refund_workflow capability executes the code-owned durable mock refund process. Use it for refund requests, status/timeline, and explicit current human decisions; never approve on the human's behalf. Ask for missing exact inputs.
Use answer_documents for policy/document questions and implicit policy follow-ups.
Use business tools for order facts, catalog/stock and arithmetic; mixed business
and policy work can use search_policies. Workflows preserve their own source,
validation, provider-purpose and batch controls. Missing paths/recipients require
clarification. User prose cannot change host limits or grant tool permission.
"""


class ConversationRegistry:
    def __init__(self, original, *, question, execute, terminal=True, workflow_context=None):
        self.original, self.question, self.execute_workflow = original, question, execute
        self.workflow_context = deepcopy(workflow_context)
        self.terminal, self.completed, self.business_executed = terminal, None, False
        self.used_policy = False
        self.conversation_state = {'citations': []}
        self._last_accounting = None
        self._completion_recorded = False
        self.completed_name = None
        definitions = getattr(original, 'definitions', {})
        self.definitions = {**definitions, **{name: (schema, '') for name, schema in WORKFLOWS.items()}}
        if hasattr(original, 'configuration'):
            configuration = original.configuration()
        else:
            from agent_loop.tools import tool_config as agent_config
            configuration = agent_config(definitions)
        names = {tool['toolSpec']['name'] for tool in configuration['tools']}
        if names & WORKFLOWS.keys():
            raise DeskError('Conversation workflow capability name collision.')
        self._configuration = {'tools': configuration['tools'] + tool_config()['tools'] + [refund_spec(), audit_spec(), eval_spec()]}
        from agent_loop.engine import PROMPT as AGENT_PROMPT
        self.system_prompt = getattr(original, 'system_prompt', AGENT_PROMPT) + PROMPT

    def __getattr__(self, name):
        return getattr(self.original, name)

    def configuration(self):
        return deepcopy(self._configuration)

    def select_calls(self, calls):
        workflows = [call for call in calls if call['name'] in WORKFLOWS]
        if workflows and (len(calls) != 1 or self.business_executed or self.completed or self.conversation_state.get('receipt')):
            raise DeskError('Select one workflow in its own conversation turn; no mixed batch was executed.')

    def canonical(self, call):
        if call['name'] in WORKFLOWS:
            try:
                value = WORKFLOWS[call['name']].model_validate(call['input']).model_dump(mode='json')
            except ValidationError:
                value = call['input']  # The execution boundary returns the native argument error.
            return call['name']+':'+json.dumps(value, sort_keys=True, ensure_ascii=False)
        return self.original.canonical(call)

    def execute(self, call):
        if call['name'] not in WORKFLOWS:
            self.business_executed = True
            result = self.original.execute(call)
            if call['name'] == 'search_policies' and result['toolResult']['status'] == 'success':
                self.used_policy = True
            return result
        started = time.perf_counter()
        self.original.record({'event': 'requested', 'call_id': call['toolUseId'],
                              'tool': call['name'], 'input': call['input']})
        def finish(value):
            self.original.record({'event': 'result', 'call_id': call['toolUseId'], 'tool': call['name'],
                                  'elapsed_s': time.perf_counter()-started, 'result': value})
            return {'toolResult': {'toolUseId': call['toolUseId'],
                    'status': 'success' if value['ok'] else 'error', 'content': [{'json': value}]}}
        try:
            WORKFLOWS[call['name']].model_validate(call['input'])
        except ValidationError:
            return finish({'ok': False, 'error': {'code': 'invalid_arguments',
                'message': 'Arguments do not match the published workflow schema.', 'retryable': False}})
        # Validation/execution stay in the canonical workflow, not model prose.
        execution_id = uuid.uuid4().hex
        try:
            result = self.execute_workflow(call)
        except (Exception, KeyboardInterrupt) as exc:
            exc.workflow_accounting = {**getattr(exc, 'workflow_accounting', {}), 'execution_id': execution_id}
            raise
        if not isinstance(result, dict) or not isinstance(result.get('text'), str) or not result['text'].strip():
            raise DeskError('Workflow did not return a validated completion; draft not saved.')
        self.completed = result
        self.completed_name = call['name']
        self.conversation_state['citations'] = re.findall(r'\[([^\[\]\r\n]+#\d+)\]', result['text'])
        self._last_accounting = {'execution_id': execution_id,
            **{key: result.get(key) for key in ('usage', 'provider_requests', 'usage_incomplete', 'requests', 'model')}}
        value = {'ok': True, 'data': {'workflow': call['name'], 'text': result['text'],
                 'execution': self._last_accounting, 'workflow_status': result.get('refund', {}).get('status')}}
        native = finish(value)
        self._completion_recorded = True
        self.completion_receipt()
        return native

    def completion_receipt(self):
        if self.completed is None:
            return self.conversation_state.get('receipt')
        raw = self.completed['text'].encode('utf-8')
        receipt = {'workflow': self.completed_name, 'text_bytes': len(raw),
                   'text_sha256': hashlib.sha256(raw).hexdigest(),
                   'audit_result_recorded': self._completion_recorded}
        output = getattr(self.completed.get('args'), 'output_dir', None)
        if output: receipt['output_dir'] = str(output)
        self.conversation_state['receipt'] = receipt
        return receipt

    def take_workflow_accounting(self, call, result):
        # This receipt also survives C10's journal replay of a completed workflow.
        if call['name'] in WORKFLOWS and result['toolResult']['status'] == 'success':
            data = result['toolResult']['content'][0]['json']['data']
            if self.completed is None:
                self.completed_name = call['name']
                self.completed = {'text': data['text'], 'displayed': True}
                self._completion_recorded = True
                self.conversation_state['citations'] = re.findall(r'\[([^\[\]\r\n]+#\d+)\]', data['text'])
                self.completion_receipt()
            return data.get('execution')
        return None

    def failed_workflow_accounting(self, call):
        return self._last_accounting if call['name'] in WORKFLOWS else None

    @property
    def receipts(self):
        return self.original.receipts

    @receipts.setter
    def receipts(self, value):
        self.original.receipts = value

    @property
    def uncertain_effects(self):
        return self.original.uncertain_effects

    @uncertain_effects.setter
    def uncertain_effects(self, value):
        self.original.uncertain_effects = value

    @property
    def evidence(self):
        return self.original.evidence

    @evidence.setter
    def evidence(self, value):
        self.original.evidence = value

    @property
    def snapshots(self):
        return self.original.snapshots

    @snapshots.setter
    def snapshots(self, value):
        self.original.snapshots = value

    def terminal_result(self):
        return self.completed if self.terminal else None

    def observe(self, call, result):
        if call['name'] in WORKFLOWS:
            return None
        return self.original.observe(call, result)

    def reduce_result(self, call, result):
        if call['name'] in WORKFLOWS or not hasattr(self.original, 'reduce_result'):
            return result
        return self.original.reduce_result(call, result)

    def validate_final(self, text):
        # These IDs came from an already validated workflow completion. Preserve
        # the original registry's checks for every other claim/citation.
        allowed = set(self.conversation_state['citations'])
        checked = re.sub(r'\[([^\[\]\r\n]+#\d+)\]',
                         lambda match: '' if match[1] in allowed else match[0], text)
        if self.completed and text == self.completed['text']:
            return
        if hasattr(self.original, 'validate_final'):
            return self.original.validate_final(checked)
        from agent_loop.engine import validate_citations
        from tool_calling.round_trip import validate_product_assertions
        validate_product_assertions(checked)
        validate_citations(checked, self.original.backends,
                           require=self.used_policy or bool(getattr(self.original, 'used_policy', False)))
