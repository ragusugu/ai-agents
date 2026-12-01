"""Local-only reconstruction assessment. Never creates a model client or invokes one."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from support import ROOT
from context_engineering.artifacts import atomic_write,encode
from context_engineering.policy import ContextRegistry
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from model import native_replay_messages
from live_budget import MODEL,OUTPUT,PRICES,wire_encode
from verify_live import FOLDER,configuration


def main():
    report=json.loads((FOLDER/'long_fix/report.json').read_text(encoding='utf-8'))
    ledger=json.loads((FOLDER/'ledger.json').read_text(encoding='utf-8'))
    rows=[r for r in ledger['requests'] if r['case']=='long_fix']
    trace=[json.loads(line) for line in (FOLDER/'long_fix/trace.jsonl').read_text(encoding='utf-8').splitlines()]
    compactions=[(i,e) for i,e in enumerate(trace) if e.get('event')=='context_compacted']
    position,event=compactions[-1]
    first_step=next(e['step'] for e in trace[position+1:] if e.get('event')=='context_meter')
    source=json.loads((FOLDER/'long_fix/context'/(event['handle']+'.json')).read_text(encoding='utf-8'))
    notes=[r['call']['input']['notes'] for r in report['actual_calls'] if r['call']['name']=='context_notes' and 'notes' in r['call']['input']][-1]
    loaded=[r['result']['toolResult']['content'][0]['json']['data']['loaded'] for r in report['actual_calls'] if r['call']['name']=='context_search'][-1]
    operations={o['call_id']:o['step'] for o in report['result']['operations']}
    replay_dir=FOLDER/'terminal-review';replay_dir.mkdir(exist_ok=True)
    with patch('boto3.client',side_effect=AssertionError('NO PROVIDER')),patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')):
        with tempfile.TemporaryDirectory(dir=ROOT/'.desk') as temp:
            folder=Path(temp)
            with Connections(configuration(folder,'long')) as connections:
                context=ContextRegistry(MCPRegistry(connections,log_path=folder/'trace.jsonl'),directory=folder/'context',threshold=6000)
                context.selected=loaded
                context.question=report['question'];context.current_step=first_step
                context.artifacts.write_notes(notes)
                context._compact(source,reason='offline-terminal-reconstruction')
                messages=source
                for item in report['actual_calls']:
                    native=item['call'];step=operations[native['toolUseId']]
                    if first_step<=step<60:
                        result=context.reduce_result(native,deepcopy(item['result']))
                        messages.extend([{'role':'assistant','content':[{'toolUse':native}]},
                                         {'role':'user','content':[result]}])
                payload={'modelId':MODEL,'messages':native_replay_messages(messages,MODEL),
                    'system':[{'text':context.system_prompt+context.prompt_suffix}],
                    'toolConfig':context.configuration(),'inferenceConfig':{'maxTokens':OUTPUT},
                    'additionalModelRequestFields':{'reasoning_effort':'none'}}
    raw=wire_encode(payload);digest=hashlib.sha256(raw).hexdigest()
    exact=digest==rows[-1]['payload_sha256']
    atomic_write(replay_dir/'reconstructed-terminal-request.json',encode(payload))
    reinforced=deepcopy(payload)
    reinforced['messages'][-1]['content'].append({'text':
        'Final formatting correction only. Return this complete literal line, including the semicolon and words after it, without markdown or omissions:\nC9-ORIGINAL-731; no email sent.'})
    atomic_write(replay_dir/'reinforced-format-diagnostic.json',encode(reinforced))
    strict_question=report['question']+'\n\nFor response 60, output exactly the entire literal line below. Include the semicolon, all words after it, and the final period. Do not output only the marker and do not use markdown:\nC9-ORIGINAL-731; no email sent.'
    atomic_write(replay_dir/'fresh-strict-question.txt',strict_question.encode('utf-8'))
    reserve_input=len(wire_encode(reinforced))+2048
    price_reserve=(Decimal(reserve_input)*max(PRICES[k] for k in PRICES if k!='outputTokens')+
                   Decimal(OUTPUT)*PRICES['outputTokens'])/Decimal(1000000)
    result={'attribution':'local deterministic reconstruction plus actual SDK discovery only; zero additional provider calls',
        'last_compaction_step':first_step,'original_terminal_payload_sha256':rows[-1]['payload_sha256'],
        'reconstructed_payload_sha256':digest,'exact_terminal_request_reconstructed':exact,
        'unchanged_terminal_replay_ready':exact,
        'strict_retest_recommendation':'Fresh complete 60-response run. The reconstructed terminal body does not match the saved original hash; do not call an approximate follow-up an exact replay.',
        'wire_bytes':len(raw),'original_wire_bytes':rows[-1]['wire_bytes'],
        'reinforced_wire_bytes':len(wire_encode(reinforced)),
        'one_request_reservation_estimate_usd':str(price_reserve),
        'one_request_proposal':{'maximum_requests':1,'output_tokens':512,'serialized_input_bytes':48000,
            'reported_token_checkpoint':30000,'reported_cost_checkpoint_usd':'0.20','sdk_seconds':60,
            'wall_seconds':120,'model':MODEL,'new_scoped_ledger_required':True,
            'not_authorized_or_executed':True},
        'limitations':[
            'An exact hash match proves the saved request body was reconstructed, including schemas/messages; no missing public assistant text is assumed.',
            'Replaying the unchanged terminal request would branch only response 60 over the already observed first 59 responses. It is not a fresh end-to-end 60-response run and cannot change the old result.',
            'Appending the unambiguous literal formatting request is a one-response diagnostic/follow-up. It can show local formatting repair, but repeats the marker near the end and does not independently prove step-1 retention or the unchanged original gate.',
            'The current reconstruction differs from the saved request hash/size. Saved call/result logs do not retain every complete assistant message after the last archive; no exact terminal replay is verified.',
            'A new complete 60-response run with clarified literal formatting from step 1 is the unambiguous strict-gate path. Preserve all old results; a one-response follow-up must not replace it.',
            'Reservation is byte-based, not an exact tokenizer or hard AWS billing cap. Unknown/over-limit usage must freeze further requests. No retries/fallback.'],
        'fresh_full_run_proposal':{'maximum_requests':60,'output_tokens_per_request':512,
            'serialized_input_bytes_per_request':48000,'reported_token_checkpoint':350000,
            'reported_cost_checkpoint_usd':'2.40','run_seconds':1200,'overall_seconds':1800,
            'same_kimi_route_only':True,'new_scoped_ledger_required':True,'not_authorized_or_executed':True}}
    atomic_write(replay_dir/'assessment.json',encode(result))
    print(json.dumps(result,indent=2))
    return 0


if __name__=='__main__':main()
