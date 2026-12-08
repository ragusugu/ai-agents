"""Continuous hosted Desk terminal; the established eight slash commands stay."""
import json
import os
from pathlib import Path
import re
import shlex
import sys
import time
from urllib.parse import urlsplit
import uuid
from chat_commands import CHAT_COMMANDS,ChatCommand,chat_reader,print_command_menu
from context_engineering.artifacts import atomic_write
from model import DeskError
from production.client_store import endpoint

ROOT=Path(__file__).resolve().parents[2]
DEFAULT_STATE=ROOT/'.desk/client'


def directory(args):return Path(getattr(args,'client_state',None) or DEFAULT_STATE)


def configured_endpoint(args):
    if getattr(args,'direct',False):return None
    value=getattr(args,'endpoint',None) or os.environ.get('DESK_API_URL')
    if value:return endpoint(value)
    path=directory(args)/'current-origin.json'
    if path.is_symlink() or path.is_junction():raise DeskError('Endpoint configuration cannot be a link.')
    if path.exists():
        try:return endpoint(json.loads(path.read_text(encoding='utf-8'))['endpoint'])
        except (ValueError,KeyError,OSError) as exc:raise DeskError('Saved service endpoint is invalid; configure it explicitly.') from exc
    return None


def remember_endpoint(origin,folder):
    folder=Path(folder)
    if folder.is_symlink() or folder.is_junction():raise DeskError('Client configuration cannot be a link.')
    folder.mkdir(parents=True,exist_ok=True)
    atomic_write(folder/'current-origin.json',json.dumps({'endpoint':endpoint(origin)}).encode())


def client(args):
    from production.client import Client
    origin=configured_endpoint(args)
    if not origin:raise DeskError('Configure the service with desk service login --endpoint <HTTPS-origin>.')
    return Client(origin,directory=directory(args))


def print_usage(result,*,elapsed=None):
    metrics=result.get('metrics') or {}
    if not metrics:
        # Older Azure releases already include the accepted turn's native usage.
        usage=(result.get('state') or {}).get('usage') or result.get('usage') or {}
        if not all(type(usage.get(key)) is int and usage[key]>=0 for key in ('inputTokens','outputTokens')):
            print('\nUsage · unavailable',flush=True)
            return
        cached_read=usage.get('cacheReadInputTokens',0)
        cached_write=usage.get('cacheWriteInputTokens',0)
        parts=[f"Input {usage['inputTokens']+cached_read+cached_write:,} tokens",
            f"Output {usage['outputTokens']:,} tokens"]
        if cached_read or cached_write:parts.append(f'Cache read {cached_read:,} / write {cached_write:,}')
        if elapsed is not None:parts.append(f'Terminal latency {elapsed:.2f}s')
        parts.append('Estimated cost unavailable')
        print('\nUsage · '+' | '.join(parts),flush=True)
        return
    def counters(usage):
        cached_read=usage['cache_read_tokens']
        cached_write=usage['cache_write_tokens']
        parts=[f"Input {usage['input_tokens']+cached_read+cached_write:,} tokens",
            f"Output {usage['output_tokens']:,} tokens"]
        if cached_read or cached_write:parts.append(f'Cache read {cached_read:,} / write {cached_write:,}')
        if usage['reported_requests']:
            from decimal import Decimal
            cost=Decimal(usage['cost'])
            amount=format(cost,'.10f').rstrip('0').rstrip('.') if cost else '0.00'
            parts.append(f'Estimated model cost USD {amount}')
        if usage['pending_requests']:parts.append('Provider usage incomplete; known totals shown')
        elif not usage['reported_requests']:parts.append('No provider usage recorded')
        return parts
    parts=counters(metrics['usage'])
    parts.append(f"Service latency {metrics['elapsed_seconds']:.2f}s")
    print('\nUsage · '+' | '.join(parts),flush=True)
    if 'session_usage' in metrics:
        print('Session total · '+' | '.join(counters(metrics['session_usage'])),flush=True)


def print_event(event,value,*,elapsed=None):
    if event=='delta':print(value.get('text',''),end='',flush=True)
    elif event=='approval_required':
        print('\nApproval required · request '+value['request_id']+' · '+str(value.get('currency',''))+' '+str(value.get('amount','')))
    elif event=='progress':
        record=value.get('record',{})
        if record.get('event') in {'requested','tool_requested','context_requested'}:
            print('\nTool · '+str(record.get('tool','read'))+' · Running',flush=True)
        elif record.get('event') in {'result','context_result'}:
            print('\nTool · '+str(record.get('tool','read'))+' · '+('Completed' if record.get('status')=='success' else 'Rejected'),flush=True)
        elif value.get('phase') and value.get('event') in {'started','completed','local_effect_committed'}:
            print('\n'+str(value['phase']).capitalize()+' · '+str(value.get('node',value['event']))+' · '+value['event'],flush=True)
    elif event=='final':
        result=value.get('result') or {}
        if value.get('status')!='complete' or result.get('accepted') is False:
            print('\n[Draft rejected or task stopped; no successful conversation turn recorded.]',flush=True)
        print_usage(result,elapsed=elapsed)


def answer(connection,text,*,reconnect=False):
    shown=False
    started=time.monotonic()
    def event(kind,value):
        nonlocal shown
        if kind=='delta' and value.get('text'):shown=True
        if kind=='final':
            final=value.get('result') or {}
            # A host-owned immediate handoff may have no model text deltas.
            if final.get('accepted') and final.get('text') and not shown:print(final['text'],end='',flush=True)
        print_event(kind,value,elapsed=None if reconnect else time.monotonic()-started)
    result=connection.ask(text,on_event=event,reconnect=reconnect)
    if result['event']!='final':print()
    if result.get('job_id'):print('Job · '+result['job_id'])
    return result


def snapshot_path(connection,name):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',name or ''):raise DeskError('Session name uses only letters, digits, underscore or hyphen.')
    folder=connection.private.directory/'sessions'/connection.private.path.stem
    if folder.is_symlink() or folder.is_junction():raise DeskError('Saved session directory cannot be a link.')
    folder.mkdir(parents=True,exist_ok=True)
    return folder/(name+'.json')


def save(connection,name):
    value=connection.session()
    data={'version':1,'endpoint':connection.origin,'tenant':connection.state['tenant'],'identity':connection.state['identity'],
        'session_id':value['session_id'],'messages':value['messages']}
    from session import _validate_session
    _validate_session(data)
    path=snapshot_path(connection,name)
    atomic_write(path,json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8'))
    return path


def load(connection,name):
    if connection.state.get('pending') or connection.state.get('pending_upload'):
        raise DeskError('Resolve the interrupted request before loading another session; its identity is preserved.')
    path=snapshot_path(connection,name)
    if path.is_symlink() or path.is_junction():raise DeskError('Saved session cannot be a link.')
    try:data=json.loads(path.read_text(encoding='utf-8'))
    except (ValueError,OSError) as exc:raise DeskError('Saved hosted session is missing or invalid.') from exc
    from session import _validate_session
    _validate_session(data)
    if data.get('endpoint')!=connection.origin or data.get('tenant')!=connection.state.get('tenant') or data.get('identity')!=connection.me()['identity']:
        raise DeskError('Saved session belongs to another endpoint, identity or tenant; current conversation preserved.')
    identifier=str(uuid.UUID(data['session_id']))
    actual=connection.request('GET','/v1/sessions/'+identifier)
    connection.state['session_id']=identifier;connection.state.pop('pending',None);connection.persist()
    return actual


REPORTS={'--metrics':'metrics','--costs':'costs','--eval-candidates':'eval-candidates'}
CHAT_JOB_HELP='Jobs: /chat --job JOB, --follow JOB, --reconnect, or --decision JOB REQUEST approve|reject|edit [AMOUNT].'
CHAT_REPORT_HELP='Reports: /chat --metrics, --costs, or --eval-candidates [START END]. Feedback: /chat --feedback JOB pass|fail REASON.'


def conversation_report(connection,operation,arguments):
    if len(arguments) not in {0,2}:
        raise DeskError('Provide both START and END as ISO 8601 timestamps with offsets, or use the last 24 hours.')
    params=dict(zip(('start','end'),arguments))
    report=connection.request('GET','/v1/'+REPORTS[operation],params=params)
    print(json.dumps(report,ensure_ascii=True,indent=2))


def conversation_job(connection,text):
    """Run explicit signed-in actions through the Desk API."""
    words=text.split()
    operation=words[0]
    if operation in REPORTS:
        return conversation_report(connection,operation,words[1:])
    try:
        if operation=='--feedback':
            fields=text.split(maxsplit=3)
            if len(fields)!=4 or fields[2] not in {'pass','fail'}:
                raise DeskError('Use /chat --feedback JOB pass|fail REASON.')
            job=str(uuid.UUID(fields[1]))
            result=connection.request('POST','/v1/jobs/'+job+'/feedback',
                json={'passed':fields[2]=='pass','reason':fields[3]})
            print('Feedback saved for evaluation review · '+result['id'])
            return
        if operation in {'--job','--follow'} and len(words)==2:
            job=str(uuid.UUID(words[1]))
            current=connection.job(job)
            print('Job · '+job+' · '+current['status'])
            if operation=='--follow':
                connection.events(job,on_event=print_event)
                current=connection.job(job)
            if current.get('result'):
                print(json.dumps(current['result'],ensure_ascii=False,indent=2))
            return
        if operation=='--decision' and len(words) in {4,5}:
            job=str(uuid.UUID(words[1]))
            request,action=words[2:4]
            amount=words[4] if len(words)==5 else None
            if action in {'approve','reject','edit'} and (action=='edit')==(amount is not None):
                result=connection.approve(job,request,action,amount)
                print('Authenticated decision recorded · '+str(result['decision']['action']))
                connection.events(job,on_event=print_event)
                current=connection.job(job)
                print('Job · '+job+' · '+current['status'])
                if current.get('result'):
                    print(json.dumps(current['result'],ensure_ascii=False,indent=2))
                return
        if operation=='--reconnect' and len(words)==1:
            if connection.state.get('pending'):
                answer(connection,'',reconnect=True)
                return
            if connection.state.get('pending_upload'):
                recovered=connection.recover_upload()
                print('Recovered job · '+recovered['job_id'])
                connection.events(recovered['job_id'],on_event=print_event)
                return
            raise DeskError('There is no interrupted request in this conversation.')
    except ValueError as exc:
        raise DeskError('Expected a server-issued job UUID.') from exc
    raise DeskError(CHAT_JOB_HELP+' '+CHAT_REPORT_HELP)


def ask(args):
    connection=client(args)
    try:
        result=answer(connection,' '.join(args.question))
        return {'exit_code':0 if result['data'].get('status')=='complete' else 1,'mode':'hosted-service','accepted':result['data'].get('result',{}).get('accepted',False)}
    finally:connection.close()


def chat(args):
    connection=client(args)
    try:
        me=connection.me()
        current=next((m for m in me['memberships'] if m['id']==connection.state.get('tenant')),None)
        if not current:raise DeskError('Choose an allowed tenant with desk service tenant <UUID>.')
        config=connection.public_config()
        print('Desk · '+current['name']+' · '+connection.origin)
        print('Backend · '+config['provider_mode']+(' (local fixture; no live model quality claim)' if config['provider_mode']=='scripted' else ''))
        commands={name:ChatCommand(name,description,usage) for name,(description,usage) in CHAT_COMMANDS.items()}
        read=chat_reader(lambda:commands)
        pending_source=None
        if connection.state.get('pending'):
            pending=connection.state['pending']
            current=connection.job(pending['job_id']) if pending.get('job_id') else None
            if current and current['status'] in {'complete','failed','cancelled'}:
                print('Recovered previous '+current['status']+' request from the service; no request was resent.')
                connection.events(pending['job_id'],pending=pending,on_event=print_event)
            else:print('A prior request needs desk service reconnect or job status before a new message.')
        while True:
            try:line=read('You › ').strip()
            except EOFError:print();break
            except KeyboardInterrupt:print('\nUse /exit to leave; durable jobs remain in the service.');continue
            if not line:continue
            try:
                if pending_source and not line.startswith('/'):
                    from production.transfers import execute
                    execute(connection,pending_source,line,on_event=print_event);pending_source=None;continue
                if line=='/':print_command_menu(commands);continue
                selected=re.match(r'^/([A-Za-z-]+)(?:\s+(.*))?$',line,re.S)
                if selected:
                    command,arg=selected[1].lower(),(selected[2] or '').strip()
                    if command not in CHAT_COMMANDS:raise DeskError('Unknown command; type / for the eight Desk commands.')
                    if command=='exit':break
                    if command=='reset':connection.new_session();print('Started a fresh conversation.');continue
                    if command in {'ask','chat'}:
                        if not arg:
                            if command=='chat':
                                print('Continue with your next message.')
                                print(CHAT_JOB_HELP)
                                print(CHAT_REPORT_HELP)
                                continue
                            raise DeskError('/ask needs a question.')
                        if command=='chat' and arg.startswith('--'):
                            conversation_job(connection,arg);continue
                        answer(connection,arg);continue
                    if command=='save':print('Saved hosted session · '+str(save(connection,arg)));continue
                    if command=='load':
                        restored=load(connection,arg);print('Loaded '+arg+' · '+str(len(restored['messages'])//2)+' accepted turns.');continue
                    if command in {'ingest','structured-output'}:
                        if not arg:
                            pending_source=command;print('Provide the exact '+('Markdown' if command=='ingest' else 'email')+' source file/folder path.');continue
                        from production.transfers import execute
                        execute(connection,command,arg,on_event=print_event);continue
                answer(connection,line)
            except KeyboardInterrupt:
                print('\n[Stream interrupted. Acceptance is unconfirmed; use the preserved job ID/status or reconnect.]')
            except DeskError as exc:print('Desk · '+str(exc),file=sys.stderr)
        return {'exit_code':0,'mode':'hosted-service'}
    finally:connection.close()
