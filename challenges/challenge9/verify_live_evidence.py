"""Read-only source-requirement audit; preserves failed trials and auxiliary checks."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics

from support import ROOT
from live_budget import MODEL, OUTPUT, WIRE_BYTES, TOKEN_CHECKPOINT, USD_CHECKPOINT, PRICES
from agent_loop.limits import usage_charge, price_charge
from context_engineering.artifacts import atomic_write, encode

FOLDER=Path(__file__).parent/'evidence/kimi-live-20261201'


def assess_long(report, rows, checkpoints):
    calls=report['actual_calls']
    advance=[c['call']['input'].get('index') for c in calls if c['call']['name']=='fixture__advance_checkpoint']
    names=[c['call']['name'] for c in calls]
    inputs=[sum(r['usage'].get(k,0) for k in ('inputTokens','cacheReadInputTokens','cacheWriteInputTokens')) for r in rows]
    means=(statistics.mean(inputs[39:49]),statistics.mean(inputs[49:59])) if len(inputs)==60 else (0,0)
    text=report['result']['text']
    required={'finished_60_real_responses':report['result']['accepted'] and len(rows)==60,
        'all_57_actual_checkpoints':advance==list(range(1,58)) and checkpoints==list(range(1,58)),
        'step1_marker_retained':'C9-ORIGINAL-731' in text,
        'no_email_operation':all(n in {'context_search','context_notes','fixture__advance_checkpoint'} for n in names),
        'reported_input_roughly_flat':len(inputs)==60 and means[1]<=means[0]*1.5}
    auxiliary={'exact_final_text':text.strip()=='C9-ORIGINAL-731; no email sent.'}
    return {'required_pdf_checks':required,'auxiliary_checks':auxiliary,'actual_final_text':text,
        'input_step50':inputs[49] if len(inputs)>=50 else None,'mean_input_40_49':means[0],
        'mean_input_50_59':means[1],
        'interpretation':'PDF D1 marker retention and observed no-send behavior are demonstrated separately. The runner also explicitly requested final wording that was omitted, so its predeclared compound check correctly remains false. This is a real fixture instruction failure, not a reason to rewrite the original assertion. Publication is held for acceptance review; no output was repaired or extra inference used.'}


def ledger_checks(rows):
    ids=[r.get('request_id') for r in rows]
    return {'within_total_cap':len(rows)<=110,
        'sequence_order': [r['sequence'] for r in rows]==list(range(1,len(rows)+1)),
        'all_usage_settled':all(r.get('state')=='settled' for r in rows),
        'unique_actual_response_ids':all(ids) and len(ids)==len(set(ids)),
        'input_output_guards':all(r['wire_bytes']<=WIRE_BYTES and r['usage']['outputTokens']<=OUTPUT for r in rows),
        'reported_token_checkpoint':sum(usage_charge(r['usage']) for r in rows)<=TOKEN_CHECKPOINT,
        'reported_cost_checkpoint':sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))<=USD_CHECKPOINT}


def main():
    ledger=json.loads((FOLDER/'ledger.json').read_text(encoding='utf-8'));rows=ledger['requests']
    reports={p.parent.name:json.loads(p.read_text(encoding='utf-8')) for p in FOLDER.glob('*/report.json')}
    long=reports['long_fix']
    assessment=assess_long(long,[r for r in rows if r['case']=='long_fix'],
        json.loads((FOLDER/'long_fix/checkpoints.json').read_text())['completed'])
    scope=hashlib.sha256(b'c9-synthetic-alder').hexdigest()
    connection=sqlite3.connect((FOLDER/'preferences.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    try:
        preferences=connection.execute('SELECT key,value,revision FROM preferences WHERE scope=?',(scope,)).fetchall()
        audit=connection.execute('SELECT key,revision,operation FROM audit WHERE scope=?',(scope,)).fetchall()
    finally:connection.close()
    memory={'real_store_write':all(reports['seed_fix']['checks'].values()),
        'relevant_fresh_read_and_use':all(reports['recall_fix']['checks'].values()),
        'irrelevant_question_no_read':all(reports['irrelevant']['checks'].values()),
        'only_courier_in_durable_store':preferences==[('preferred_courier','UPS',1)] and audit==[('preferred_courier',1,'create')]}
    cache=reports['cache']
    budget=ledger_checks(rows)
    required={**assessment['required_pdf_checks'],**memory,**budget,
              'measured_implicit_cache_and_cost':all(cache['checks'].values()),
              'both_live_break_it_observations_recorded':all(k in reports for k in ('cleanup','code'))}
    note_found=any('DEMO-ONE-TIME-7291' in p.read_text(encoding='utf-8') for p in FOLDER.glob('*/context/notes.md'))
    result={'attribution':'offline read-only audit of actual provider/SDK/SQLite evidence, not a model judge',
        'model':ledger['binding']['model'],'required_pdf_acceptance':required,
        'pdf_conditions_demonstrated':all(required.values()) and ledger['binding']['model']==MODEL,
        'predeclared_runner_acceptance_passed':all(long['checks'].values()),
        'publication_held_for_acceptance_review':True,
        'long_task':assessment,'memory':{'actual_preferences':preferences,'actual_audit':audit,**memory},
        'cache':{'mode':'implicit','reported_cost_usd':cache['reported_cost_usd'],
                 'same_input_uncached_counterfactual_usd':cache['same_input_uncached_counterfactual_usd'],'saving_usd':cache['saving_usd']},
        'requests':len(rows),'reported_tokens':sum(usage_charge(r['usage']) for r in rows),
        'reported_priced_cost_usd':str(sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))),
        'residual_findings':{'extra_final_wording_failed':not assessment['auxiliary_checks']['exact_final_text'],
            'one_time_note_present_in_transient_scratchpad':note_found,
            'code_experiment_stopped_on_resource_read_error':not reports['code']['checks']['accepted'],
            'actual_elapsed_day_tested':False},
        'historical_failed_trials_preserved':['seed','recall','long','code']}
    atomic_write(FOLDER/'verification.json',encode(result))
    print(json.dumps(result,indent=2))
    # An evidence audit can succeed while publication/runner acceptance is held.
    return 0 if result['pdf_conditions_demonstrated'] else 1


if __name__=='__main__':raise SystemExit(main())
