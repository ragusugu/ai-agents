"""Desk service commands; identity always comes from verified sign-in."""
import json
from pathlib import Path
import time
from urllib.parse import urlsplit
from model import DeskError
ROOT=Path(__file__).resolve().parents[2]


def local_login(connection,profile,profiles_file,api_env):
    import jwt
    from service_configuration import Settings
    if urlsplit(connection.origin).hostname not in {'127.0.0.1','localhost','::1'}:raise DeskError('Local fixture sign-in is restricted to explicit loopback services.')
    settings=Settings.load(api_env)
    config=connection.public_config()
    if settings.environment!='local' or settings.provider_mode!='scripted' or config.get('environment')!='local' or config.get('provider_mode')!='scripted':
        raise DeskError('Local sign-in cannot authenticate to a production or paid-provider service.')
    if config.get('issuer')!=settings.issuer or config.get('audience')!=settings.audience:raise DeskError('Local fixture issuer/audience mismatch.')
    try:profiles=json.loads(Path(profiles_file).read_text(encoding='utf-8'))
    except (ValueError,OSError) as exc:raise DeskError('Operator-created local fixture profiles are missing; run the local bootstrap command first.') from exc
    if profiles.get('endpoint')!=connection.origin:raise DeskError('Local fixture belongs to a different endpoint.')
    subject=profiles.get('profiles',{}).get(profile)
    if not isinstance(subject,str) or not subject or len(subject)>200:raise DeskError('Unknown operator-created local fixture profile.')
    now=int(time.time())
    token=jwt.encode({'iss':settings.issuer,'aud':settings.audience,'sub':subject,'iat':now,'exp':now+900},settings.local_auth_key,algorithm='HS256')
    return connection.set_local_token(token,now+900)


def add_parser(sub):
    parser=sub.add_parser('service',help='sign in and use the hosted Desk terminal/API')
    commands=parser.add_subparsers(dest='service_command',required=True)
    for name in ('login','logout','status','tenants','tenant','job','approve','reconnect'):
        command=commands.add_parser(name)
        command.add_argument('--endpoint',help='Desk HTTPS service origin; loopback allowed for local review')
        command.add_argument('--client-state',help='private local client-state directory')
        command.set_defaults(func=dispatch)
        if name=='login':
            command.add_argument('--local-profile',help='explicit operator-created synthetic loopback profile')
            command.add_argument('--profiles',default=str(ROOT/'.desk/c15/local-identities.json'))
            command.add_argument('--api-env',default=str(ROOT/'.desk/c15/api.env'))
        elif name=='tenant':command.add_argument('tenant_id')
        elif name=='job':
            command.add_argument('job_id');command.add_argument('--follow',action='store_true')
            command.add_argument('--after',type=int,default=0)
        elif name=='approve':
            command.add_argument('job_id');command.add_argument('--request',required=True)
            command.add_argument('--action',choices=('approve','reject','edit'),required=True)
            command.add_argument('--amount')
    return parser


def dispatch(args):
    from production import terminal
    if args.service_command=='logout':
        from production.client_store import PrivateState
        origin=terminal.configured_endpoint(args)
        if not origin:raise DeskError('Specify the service endpoint to sign out.')
        PrivateState(origin,terminal.directory(args)).logout()
        print('Signed out locally; saved service conversations remain in the backend.')
        return {'exit_code':0,'mode':'hosted-service'}
    connection=terminal.client(args)
    try:
        name=args.service_command
        if name=='login':
            # Endpoint selection is public configuration, not successful auth.
            # A failed login must not send subsequent plain chat to direct AWS.
            terminal.remember_endpoint(connection.origin,terminal.directory(args))
            me=local_login(connection,args.local_profile,args.profiles,args.api_env) if args.local_profile else connection.login()
            print('Signed in'+(' to an isolated synthetic local fixture.' if args.local_profile else '.'))
            for member in me['memberships']:print(member['id']+' · '+member['name'])
            if not connection.state.get('tenant'):print('Choose an allowed tenant with desk service tenant <UUID>.')
        elif name=='logout':connection.logout();print('Signed out locally; saved service conversations remain in the backend.')
        elif name=='status':
            print(json.dumps(connection.request('GET','/health',authenticated=False),ensure_ascii=False))
            print('Signed in' if connection.me()['memberships'] else 'No active Desk membership')
        elif name=='tenants':
            for member in connection.me()['memberships']:print(member['id']+' · '+member['name'])
        elif name=='tenant':print('Selected tenant · '+connection.choose_tenant(args.tenant_id)['name'])
        elif name=='job':
            if args.follow:
                print('Current status · '+connection.job(args.job_id)['status']+' · replaying saved events after '+str(args.after))
                connection.events(args.job_id,after=args.after,on_event=terminal.print_event)
            print(json.dumps(connection.job(args.job_id),ensure_ascii=False,indent=2))
        elif name=='approve':
            result=connection.approve(args.job_id,args.request,args.action,args.amount)
            print('Authenticated decision recorded · '+str(result['decision']['action'])+'. Resume is queued; no real payment or email sent.')
        elif name=='reconnect':
            if connection.state.get('pending'):terminal.answer(connection,'',reconnect=True)
            elif connection.state.get('pending_upload'):
                result=connection.recover_upload();print('Recovered admitted job · '+result['job_id']+' · '+result['status'])
                connection.events(result['job_id'],on_event=terminal.print_event)
            else:raise DeskError('There is no interrupted request in this endpoint/account state.')
        return {'exit_code':0,'mode':'hosted-service'}
    finally:connection.close()
