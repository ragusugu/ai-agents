"""Continuous hosted Desk terminal; the established eight slash commands stay."""
import json
import os
from pathlib import Path
import re
import shlex
import sys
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


def print_event(event,value):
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


def answer(connection,text,*,reconnect=False):
    shown=[]
    def event(kind,value):
        if kind=='delta':shown.append(value.get('text',''))
        print_event(kind,value)
    result=connection.ask(text,on_event=event,reconnect=reconnect)
    if result['event']=='final':
        final=result['data'].get('result') or {}
        # A host-owned immediate handoff may have no model text deltas.
        if final.get('accepted') and final.get('text') and not shown:print(final['text'],end='',flush=True)
    print()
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
                            if command=='chat':print('Continue with your next message.');continue
                            raise DeskError('/ask needs a question.')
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
