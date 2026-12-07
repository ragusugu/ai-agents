"""Terminal source preflight and verified export for the shared hosted C3 flow."""
import hashlib
import json
from pathlib import Path

from challenge3_structured_output.batch import _review
from challenge3_structured_output.extraction import append_result
from challenge3_structured_output.structured_output import run_workflow
from model import DeskError
from production.extraction import MODEL
from provider_context import bind_provider


class Target:
    def __init__(self,origin):self.origin=origin
    def provider_target(self,model):return {'provider':'authenticated Desk API','model':model,'region':'us-east-1','endpoint':self.origin}


def execute(connection,args,*,on_event=None):
    if args.model and args.model!=MODEL:raise DeskError('Hosted extraction uses the server Kimi route; no model substitution.')
    maximum=args.max_tokens or 2048
    if not 1<=maximum<=2048:raise DeskError('Hosted extraction supports1..2048output tokens per response.')
    with bind_provider(Target(connection.origin)):
        prepared=run_workflow(args.source,MODEL,output_dir=args.output_dir,max_tokens=maximum,labels_path=args.labels,
            plan_only=True,retry_review=args.retry_review,expected_count=args.expected_count,require_reviewed=args.require_reviewed)
    plan=prepared['plan'];output=Path(plan['output_dir']);print(prepared['label_note'])
    print('Selected '+str(plan['source_count'])+' emails · reusable '+str(plan['reused_count'])+' · at most '+str(plan['max_response_requests'])+' responses')
    if args.plan_only:return prepared
    selected={Path(r['source']['path']).name:r['source'] for r in plan['sources']}
    files=[]
    for row in plan['sources']:
        source=row['source']
        if row['action']=='reuse':continue
        if source['input_error']:
            _review(source,MODEL,plan['fingerprint'],'input_error',code='InvalidInput',output=output);continue
        path=Path(source['path']);raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise DeskError('Selected email changed after preflight; no upload started.')
        files.append({'name':path.name,'content':raw.decode('utf-8'),'sha256':source['sha256']})
    job=None;final=None
    if files:
        admitted=connection.submit_job('extract',{'files':files,'max_tokens':maximum,'retry_review':False})
        job=admitted['job_id'];print('Email extraction job · '+job)
        connection.events(job,on_event=on_event)
        final=connection.job(job)
        complete=final['status']=='complete'
        refs=final['result']['records'] if complete else connection.request('GET','/v1/jobs/'+job+'/artifacts')['records']
        if (complete and set(refs)!={r['name'] for r in files}) or set(refs)-{r['name'] for r in files}:raise DeskError('Server result source set differs from the upload.')
        for name,ref in refs.items():
            record=connection.artifact(job,ref);source=selected[name]
            if record.get('model')!=MODEL or record.get('source',{}).get('path')!=name or record['source']['sha256']!=source['sha256']:
                raise DeskError('Extraction result source/model differs from selected email.')
            if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest()!=source['sha256']:
                raise DeskError('Local email changed while the task ran; result preserved on server, no mismatched export.')
            record['source']['path']=source['path'];append_result(record,output_dir=output)
        if not complete:raise DeskError('Email workflow stopped; '+str(len(refs))+' completed source-associated results exported. Unprocessed sources remain pending; no full batch success claimed.')
    # Reuse/evaluation is the same source-associated C3 implementation. It is
    # deliberately plan-only here; no direct SDK or hidden second generation.
    with bind_provider(Target(connection.origin)):
        checked=run_workflow(args.source,MODEL,output_dir=output,max_tokens=maximum,plan_only=True,labels_path=args.labels,
            expected_count=args.expected_count,require_reviewed=args.require_reviewed)
    if args.labels:
        from challenge3_structured_output.accuracy import accuracy_report
        report_path,report=accuracy_report(args.labels,model=MODEL,output_dir=output,require_reviewed=args.require_reviewed)
        print('Local field report · '+str(report_path)+' · label provenance retained')
    from challenge3_structured_output.extraction import read_run_history
    _,history=read_run_history(output);shown=0
    for source in selected.values():
        record=next((r for r in reversed(history) if r['source']['path']==source['path'] and r['source']['sha256']==source['sha256']),None)
        if record and not args.summary_only and shown<args.sample_size:
            print(json.dumps({'email':Path(source['path']).name,'status':record['status'],'result':record.get('data')},ensure_ascii=False));shown+=1
    print('Every selected email processed or reused · '+str(len(selected))+' · output '+str(output))
    return {'job_id':job,'result':final,'plan':checked['plan']}
