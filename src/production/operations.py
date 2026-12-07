"""Tenant-scoped metrics, priced reports and explicitly unreviewed eval input."""
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import html
from model import DeskError


def interval(start=None,end=None):
    try:
        end=datetime.fromisoformat(end) if end else datetime.now(timezone.utc)
        start=datetime.fromisoformat(start) if start else end-timedelta(days=1)
    except (ValueError,TypeError):raise DeskError('Use ISO8601 timestamps with explicit UTC offsets.') from None
    if start.tzinfo is None or end.tzinfo is None or not start<end or end-start>timedelta(days=31):
        raise DeskError('Use an increasing timezone-aware report interval of at most31days.')
    return start.astimezone(timezone.utc),end.astimezone(timezone.utc)


def metrics(store,p,start,end):
    p.require('metrics:read')
    with store.tx(p) as c:
        jobs=c.execute("""SELECT count(*) AS submitted,
            count(*) FILTER(WHERE status='complete') AS completed,
            count(*) FILTER(WHERE status='failed') AS failed,
            count(*) FILTER(WHERE status='cancelled') AS cancelled,
            count(*) FILTER(WHERE status='queued') AS queued,
            count(*) FILTER(WHERE status='running') AS running,
            count(*) FILTER(WHERE status='waiting_approval') AS waiting_approval,
            percentile_cont(.5) WITHIN GROUP(ORDER BY extract(epoch FROM updated_at-created_at)) FILTER(WHERE status IN ('complete','failed','cancelled')) AS p50_task_s,
            percentile_cont(.95) WITHIN GROUP(ORDER BY extract(epoch FROM updated_at-created_at)) FILTER(WHERE status IN ('complete','failed','cancelled')) AS p95_task_s,
            max(extract(epoch FROM now()-created_at)) FILTER(WHERE status='queued') AS oldest_queued_s
            FROM sugan_jobs WHERE created_at>=%s AND created_at<%s""",(start,end)).fetchone()
        first=c.execute("""SELECT percentile_cont(.5) WITHIN GROUP(ORDER BY elapsed) AS p50_first_delta_s,
            percentile_cont(.95) WITHIN GROUP(ORDER BY elapsed) AS p95_first_delta_s FROM (
                SELECT extract(epoch FROM min(e.created_at)-j.created_at) AS elapsed FROM sugan_jobs j
                JOIN sugan_events e ON e.job_id=j.id AND e.tenant_id=j.tenant_id AND e.event='delta'
                WHERE j.created_at>=%s AND j.created_at<%s GROUP BY j.id,j.created_at) q""",(start,end)).fetchone()
        tools=c.execute("""SELECT count(*) FILTER(WHERE data->'record'->>'event' IN ('result','context_result')) AS results,
            count(*) FILTER(WHERE data->'record'->>'event' IN ('result','context_result') AND data->'record'->>'status'='error') AS errors
            FROM sugan_events WHERE created_at>=%s AND created_at<%s AND event='progress'""",(start,end)).fetchone()
        usage=c.execute("""SELECT COALESCE(sum(cost),0) AS reported_usd,
            COALESCE(sum(CASE WHEN state IN ('reserved','unknown') THEN reserved ELSE 0 END),0) AS held_usd,
            count(*) FILTER(WHERE state='unknown') AS unknown_requests,
            count(*) FILTER(WHERE state='settled_overrun') AS reservation_overruns
            FROM sugan_usage WHERE created_at>=%s AND created_at<%s""",(start,end)).fetchone()
        tasks=c.execute("""SELECT j.kind,count(DISTINCT j.id) AS tasks,COALESCE(sum(u.cost),0) AS reported_usd
            FROM sugan_jobs j LEFT JOIN sugan_usage u ON u.tenant_id=j.tenant_id AND u.user_id=j.user_id
                AND u.request_key LIKE 'job:'||j.id::text||':%%'
            WHERE j.created_at>=%s AND j.created_at<%s GROUP BY j.kind ORDER BY j.kind""",(start,end)).fetchall()
    terminal=jobs['completed']+jobs['failed']+jobs['cancelled']
    success=jobs['completed']/terminal if terminal else None
    tool_rate=tools['errors']/tools['results'] if tools['results'] else None
    alerts=[]
    if usage['unknown_requests']:alerts.append({'code':'unknown_provider_usage','severity':'critical','count':usage['unknown_requests']})
    if usage['reservation_overruns']:alerts.append({'code':'reservation_overrun','severity':'critical','count':usage['reservation_overruns']})
    if terminal and success<.99:alerts.append({'code':'task_success_below_target','severity':'warning','target':.99,'observed':success})
    if (jobs['oldest_queued_s'] or 0)>90:alerts.append({'code':'queue_wait_exceeds90s','severity':'warning'})
    if tool_rate is not None and tool_rate>.01:alerts.append({'code':'tool_error_rate_high','severity':'warning','observed':tool_rate})
    for row in tasks:row['reported_cost_per_task_usd']=row['reported_usd']/row['tasks'] if row['tasks'] else None
    return {'tenant':p.tenant,'start_utc':start.isoformat(),'end_utc':end.isoformat(),
        'jobs':jobs,'latency':first,'success_rate':success,'tool_error_rate':tool_rate,'tools':tools,
        'usage':usage,'cost_per_task':tasks,'alerts':alerts,
        'measurement':'actual admitted job/event times; first delta can be scripted or actual provider according to its release/job mode; not provider-only latency'}


def dashboard(value):
    cells=[]
    for label,item in [('Job p50 seconds',value['jobs']['p50_task_s']),('Job p95 seconds',value['jobs']['p95_task_s']),
        ('First delta p95 seconds',value['latency']['p95_first_delta_s']),('Success rate',value['success_rate']),
        ('Tool error rate',value['tool_error_rate']),('Reported USD',value['usage']['reported_usd']),
        ('Held estimate USD',value['usage']['held_usd']),('Queued jobs',value['jobs']['queued'])]:
        shown='No observations' if item is None else str(item)
        cells.append('<tr><th>'+html.escape(label)+'</th><td>'+html.escape(shown)+'</td></tr>')
    alerts=''.join('<li>'+html.escape(r['severity']+': '+r['code'])+'</li>' for r in value['alerts']) or '<li>No configured alerts firing</li>'
    return '<!doctype html><html lang="en"><meta charset="utf-8"><title>Desk operations</title><style>body{background:#111318;color:#e5e7eb;font:16px system-ui;max-width:850px;margin:3rem auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.7rem;border-bottom:1px solid #343840}p{color:#aeb5c2}</style><h1>Desk operations</h1><p>Tenant '+html.escape(value['tenant'])+'</p><table>'+''.join(cells)+'</table><h2>Alerts</h2><ul>'+alerts+'</ul><p>'+html.escape(value['measurement'])+'</p></html>'


def eval_candidates(store,p,start,end):
    p.require('eval:review')
    with store.tx(p) as c:
        feedback=c.execute('SELECT id,job_id,passed,reason,reviewed,created_at FROM sugan_feedback WHERE created_at>=%s AND created_at<%s ORDER BY created_at,id LIMIT 100',(start,end)).fetchall()
        sampled=c.execute('SELECT job_id,assessment,created_at FROM sugan_online_evals WHERE created_at>=%s AND created_at<%s ORDER BY created_at,job_id LIMIT 100',(start,end)).fetchall()
    cases=[{'id':str(r['id']),'source':'user_feedback','job_ref':str(r['job_id']),'feedback':{'passed':r['passed'],'reason':r['reason']},
            'expected':None,'label_status':'needs_review','reviewed':r['reviewed']} for r in feedback]
    cases.extend({'id':'sample-'+str(r['job_id']),'source':'sampled_execution_contract','job_ref':str(r['job_id']),
        'assessment':r['assessment'],'expected':None,'label_status':'needs_semantic_review','reviewed':False} for r in sampled)
    return {'dataset':'desk-review-candidates-v1','cases':cases,
        'limits':'At most100 feedback and100 sampled observations per request; narrow the explicit interval for more. These are staging inputs, not human-verified golden labels.'}
