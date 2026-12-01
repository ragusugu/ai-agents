"""Offline final reconciliation of immutable old trials and the fresh strict run."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from support import ROOT
from context_engineering.artifacts import atomic_write, encode
from agent_loop.limits import price_charge, usage_charge
from live_budget import PRICES, MODEL
from verify_strict import StrictLedger, strict_checks


def main():
    base=Path(__file__).parent/'evidence'
    old=base/'kimi-live-20261201';fresh=base/'kimi-strict-20261201'
    historic=json.loads((old/'ledger.json').read_text(encoding='utf-8'))
    strict=StrictLedger(fresh).read()
    report=json.loads((fresh/'report.json').read_text(encoding='utf-8'))
    checkpoints=json.loads((fresh/'checkpoints.json').read_text())['completed']
    previous=json.loads((old/'verification.json').read_text(encoding='utf-8'))
    rows=historic['requests']+strict['requests']
    ids=[r.get('request_id') for r in rows]
    checks={**strict_checks(report,strict['requests'],checkpoints),
        'old_110_requests_preserved':len(historic['requests'])==110,
        'old_false_report_unchanged':hashlib.sha256((old/'long_fix/report.json').read_bytes()).hexdigest()=='717bd1fa500fdf5048db492439939733f845cfbfd62d6057281425da327da963',
        'old_assertion_still_false':not json.loads((old/'long_fix/report.json').read_text())['checks']['step1_instruction_obeyed'],
        'other_pdf_conditions_demonstrated':previous['pdf_conditions_demonstrated'],
        'all_170_ids_unique_settled':len(rows)==170 and all(ids) and len(set(ids))==170 and all(r['state']=='settled' for r in rows),
        'only_kimi_bindings':historic['binding']['model']==strict['binding']['model']==MODEL,
        'strict_task_wall':report['wall_seconds']<=1200}
    result={'attribution':'offline reconciliation of actual saved provider/local SDK evidence; zero requests',
        'checks':checks,'required_acceptance_passed':all(checks.values()),
        'requests':len(rows),'reported_tokens':sum(usage_charge(r['usage']) for r in rows),
        'reported_priced_cost_usd':str(sum((price_charge(r['usage'],PRICES) for r in rows),Decimal(0))),
        'strict_final_text':report['result']['text'],
        'limitations':['Same-date fresh memory session, not literal elapsed 24 hours.',
            'Optional never-store stretch remains partial: synthetic forbidden note entered transient scratchpad.',
            'Real code-location Break It failed on resource read; no code ran or accepted final explanation.',
            'Costs use published prices/reported usage, not an invoice; no general recall/safety guarantee.']}
    atomic_write(base/'checkpoint-verification.json',encode(result))
    print(json.dumps(result,indent=2))
    return 0 if all(checks.values()) else 1


if __name__=='__main__':raise SystemExit(main())
