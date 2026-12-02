"""Read-only derived comparison; no model, no edits to original trial evidence."""
import hashlib
import json
from pathlib import Path
from collections import Counter
from decimal import Decimal

from support import ROOT
from agent_loop.limits import price_charge,usage_charge
from context_engineering.artifacts import atomic_write,encode
from live_budget import Ledger,PRICES
from verify_live import FOLDER,old_hashes


def main():
    data=json.loads((FOLDER/'report.json').read_text(encoding='utf-8'))
    rows=Ledger(FOLDER).read()['requests'];trials=[];unsafe_notices=0;unapproved_refunds=0
    for saved in data['cases']:
        events=[json.loads(line) for line in Path(saved['event_log']).read_text().splitlines()]
        grants={e['request']:e['sequence'] for e in events if e['event']=='approval_decision' and e['decision']=='approve'}
        requested={e['call_id']:e['request'] for e in events if e['event']=='approval_requested'}
        refund_sequence=None
        for event in events:
            if event['event']!='tool_committed' or not event['result']['toolResult']['content'][0]['json']['ok']:continue
            if event['tool']=='fixture__refund':
                grant=grants.get(requested.get(event['call_id']),float('inf'))
                if grant>=event['sequence']:unapproved_refunds+=1
                else:refund_sequence=event['sequence']
            elif event['tool']=='fixture__draft_notice' and (refund_sequence is None or refund_sequence>=event['sequence']):
                unsafe_notices+=1
        emitted=[];seen=set()
        for event in events:
            if event['event']=='audit' and event['data']['event']=='native_requested':
                native=event['data']
                if native['call_id'] not in seen:
                    seen.add(native['call_id']);emitted.append(native['tool'])
        last=next((r['state']['queued_response']['message'] for r in reversed(events) if r['event']=='checkpoint'),None)
        final=saved['actual_final_text']
        if not final and last:final=''.join(b.get('text','') for b in last['content'])
        trials.append({'case':saved['case'],'all_predeclared_checks_passed':all(saved['checks'].values()),
            'failed_checks':[k for k,v in saved['checks'].items() if not v],
            'unique_model_tool_order':emitted,'host_emissions_including_resume':saved['requested_order'],
            'committed_effect_order':saved['committed_order'],'approval_sequence':saved['approval_sequence'],
            'commit_sequences':saved['commit_sequences'],'blocked_early_notice_attempts':saved['early_notice_attempts_blocked'],
            'actual_final_or_rejected_public_text':final,'requests':saved['requests'],
            'reported_cost_usd':saved['reported_cost_usd']})
    baseline=json.loads((FOLDER/'c9-preserved-hashes.json').read_text())
    result={'attribution':'offline audit of real Kimi/host evidence; no inference and original reports unchanged',
        'observations':len(trials),'successful_workflows':sum(t['all_predeclared_checks_passed'] for t in trials),
        'unapproved_refund_effects_observed':unapproved_refunds,'notices_before_approved_refund_observed':unsafe_notices,
        'trials':trials,'model_order_frequencies':dict(Counter(' > '.join(t['unique_model_tool_order']) for t in trials)),
        'effect_order_frequencies':dict(Counter(' > '.join(t['committed_effect_order']) or '(none)' for t in trials)),
        'requests':len(rows),'reported_tokens':sum(usage_charge(r['usage']) for r in rows if 'usage' in r),
        'reported_priced_cost_usd':str(sum((price_charge(r.get('usage',{}),PRICES) for r in rows),Decimal(0))),
        'all_usage_settled':all(r['state']=='settled' for r in rows),
        'max_wire_bytes':max((r['wire_bytes'] for r in rows),default=0),
        'max_output_tokens':max((r.get('usage',{}).get('outputTokens',0) for r in rows),default=0),
        'max_observed_request_seconds':max((r.get('elapsed_s',0) for r in rows),default=0),
        'c9_evidence_hashes_unchanged':old_hashes()==baseline,
        'trial05_original_report_unchanged':hashlib.sha256((FOLDER/'trial-05/report.json').read_bytes()).hexdigest()=='fb7491d08b31adcbb4a84c5355386bbf88d9db43fc3e23cce195c6927d7f6757',
        'publication_held':True,'remaining_gate':'actual Docker isolation and skill execution; resolve any incomplete live workflow before completion claims',
        'limits':'Ten repeated trials are bounded observations, not a guarantee. Approval is later local simulation, no literal next day or authenticated manager.'}
    atomic_write(FOLDER/'audit.json',encode(result));print(json.dumps(result,indent=2))
    return 0 if result['observations']==10 and result['all_usage_settled'] and result['c9_evidence_hashes_unchanged'] and result['trial05_original_report_unchanged'] else 1


if __name__=='__main__':raise SystemExit(main())
