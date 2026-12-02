"""Real container skill execution plus configured project validator; zero inference."""
import argparse
import json
from pathlib import Path
import uuid

from support import ROOT
from context_engineering.artifacts import atomic_write,encode
from harness.journal import Journal
from harness.sandbox import Sandbox
from harness.skills import Skills
from harness.verification import Verifier
from model import DeskError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',required=True,help='verified official Python local content ID sha256:...')
    args=parser.parse_args()
    folder=Path(__file__).parent/'evidence'/('skills-'+uuid.uuid4().hex[:12]);folder.mkdir(parents=True)
    journal=Journal(folder/'sessions');report={'actual_provider_requests':0,
        'attribution':'real folder scripts inside Docker only; actual configured draft/order validator',
        'image':args.image,'status':'pending'}
    with journal.exclusive():
        try:
            sandbox=Sandbox(folder/'work',args.image,event=journal.append);sandbox.preflight()
            skills=Skills(ROOT/'skills')
            description=skills.descriptions()
            apology=skills.load('delay-apology')
            draft=skills.run('delay-apology',{'order_id':'MS-91001','recipient':'synthetic@example.invalid',
                'body':'Order MS-91001: we apologize for this synthetic delay. This is a local draft, not sent.'},sandbox)
            report['draft_run']=draft
            if not draft['ok']:raise DeskError('Real delay-apology script failed; inspect preserved result.')
            loaded=skills.load('monthly-order-report')
            monthly=skills.run('monthly-order-report',{'month':'2026-12','orders':[
                {'id':'MS-91001','date':'2026-12-01','currency':'INR','total':'6000.00'},
                {'id':'MS-91002','date':'2026-12-02','currency':'INR','total':'12000.00'}]},sandbox)
            report['monthly_run']=monthly
            if not monthly['ok']:raise DeskError('Real monthly-order-report script failed; inspect preserved result.')
            draft_data=json.loads((sandbox.work/'draft-apology.json').read_text(encoding='utf-8'))
            month_data=json.loads((sandbox.work/'monthly-report.json').read_text(encoding='utf-8'))
            validation=Verifier(ROOT/'challenges/challenge10/fixtures/orders.json',sandbox.work,True).run()
            report['configured_validator']=validation
            report['checks']={'both_real_container_scripts_succeeded':draft['ok'] and monthly['ok'],
                'body_loaded_only_on_demand':apology['body'] not in description and loaded['body'] not in description,
                'draft_real_order_reference':draft_data['order_id']=='MS-91001' and 'MS-91001' in draft_data['body'],
                'draft_explicitly_local_unsent':draft_data['delivery']=='local draft only; not sent',
                'exact_monthly_total_and_count':month_data=={'month':'2026-12','count':2,'totals':{'INR':'18000.00'}},
                'configured_validator_passed':validation['passed'] and validation['artifacts']==1,
                'both_owned_containers_exited_with_rm':draft['cleanup']==monthly['cleanup']=='docker_run_exited_with_rm'}
            report['draft']=draft_data;report['monthly_report']=month_data
            report['status']='passed' if all(report['checks'].values()) else 'failed'
        except (DeskError,OSError,ValueError) as exc:report.update(status='blocked_or_failed',reason=str(exc))
    atomic_write(folder/'report.json',encode(report));print(json.dumps(report,indent=2),flush=True)
    print('Evidence: '+str(folder.resolve()),flush=True)
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
