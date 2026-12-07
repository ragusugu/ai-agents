"""Read-only deployment configuration gate; never provisions or copies secrets."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit,parse_qs
import uuid

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))

SUBSCRIPTION='c13edc96-9b36-40ad-b0f3-6111336ca4bd'
GROUP='suganeshwaran-hack26'
TENANT='2b127c7d-1a0b-4e98-8e9e-d333a2c78ba7'


def public_config(value):
    required={'subscription','resource_group','location','public_host','image','postgres_image','redis_image','caddy_image','state_root','secrets_root','foundry_endpoint','foundry_deployment'}
    if set(value) not in (required,required|{'data_profile'}):raise ValueError('Deployment configuration keys differ from the closed contract.')
    if 'data_profile' in value and value['data_profile']!='managed-sample':raise ValueError('Unreviewed data profile.')
    if (value['subscription'],value['resource_group'],value['location'])!=(SUBSCRIPTION,GROUP,'eastus'):
        raise ValueError('Deployment target differs from the human-approved planning target.')
    if not re.fullmatch(r'sugan[a-z0-9-]{0,57}\.eastus\.cloudapp\.azure\.com',value['public_host']):raise ValueError('A reviewed sugan East US DNS label is required.')
    for key in ('image','postgres_image','redis_image','caddy_image'):
        if not re.fullmatch(r'(?:[a-z0-9][a-z0-9./:_-]*@)?sha256:[0-9a-f]{64}',value[key]):raise ValueError('Every image must be an immutable content/registry digest.')
    if value['foundry_endpoint']!='https://sugan-desk-ai.services.ai.azure.com/openai/v1' or value['foundry_deployment']!='sugan-kimi-k31':raise ValueError('Only the approved Foundry Kimi endpoint/deployment is accepted.')
    for key,prefix in (('state_root','/srv/sugan-desk/'),('secrets_root',('/run/sugan-desk/','/srv/sugan-desk/state/secrets'))):
        path=value[key]
        if not isinstance(path,str) or not path.startswith(prefix) or '..' in Path(path).parts or any(c in path for c in '\n\r$`'):
            raise ValueError('Deployment paths must stay within their explicit sugan roots.')
    return value


def inspect(value,*,secret_root=None):
    from service_configuration import Settings
    value=public_config(value);blockers=[];checks=[]
    secrets=Path(secret_root or value['secrets_root'])
    origin='https://'+value['public_host']
    for role in ('api','worker1','worker2','gateway','mcp'):
        file=secrets/(role+'.env')
        try:
            if file.is_symlink() or file.is_junction():raise ValueError('Linked runtime configuration is forbidden.')
            component='worker' if role.startswith('worker') else role
            cfg=Settings.load(file,component=component)
            if cfg.environment!='production' or cfg.provider_mode!='foundry':raise ValueError('Production must use the approved Foundry route.')
            if cfg.foundry_endpoint!=value['foundry_endpoint'] or cfg.foundry_deployment!=value['foundry_deployment']:raise ValueError('Foundry endpoint/deployment mismatch.')
            if cfg.local_auth_key:raise ValueError('Do not deliver a local fixture signing key to production.')
            if cfg.issuer!='https://login.microsoftonline.com/'+TENANT+'/v2.0':raise ValueError('Wrong Entra issuer.')
            uuid.UUID(cfg.audience)
            if cfg.jwks_url!='https://login.microsoftonline.com/'+TENANT+'/discovery/v2.0/keys':raise ValueError('Wrong production JWKS URL.')
            if cfg.gateway_url!=origin+'/internal/gateway' or cfg.mcp_url!=origin+'/mcp':raise ValueError('Internal HTTPS destinations differ from the pinned origin.')
            if role=='api':
                uuid.UUID(cfg.public_client_id)
                if cfg.api_scope!='api://'+cfg.audience+'/Desk.Access':raise ValueError('Terminal delegated scope differs from API audience.')
            if component=='worker':
                if not re.fullmatch(r'sha256:[0-9a-f]{64}',cfg.sandbox_image):raise ValueError('An approved local sandbox image content ID is required.')
                if cfg.root.as_posix()!=value['state_root']+'/'+role:raise ValueError('Worker host/container work paths must be identical for safe Docker bind mounts.')
                if cfg.mcp_review!='/run/secrets/mcp-review.json':raise ValueError('A deployment-reviewed MCP manifest is mandatory.')
            dsn=urlsplit(cfg.database_url)
            expected='sugan_worker' if component=='worker' else 'sugan_'+component
            managed=value.get('data_profile')=='managed-sample'
            host='sugan-desk-pg-sample-d35d78a9.postgres.database.azure.com' if managed else '127.0.0.1'
            if dsn.scheme not in {'postgresql','postgres'} or dsn.hostname!=host or dsn.username!=expected or not dsn.password or dsn.path!='/sugan_desk':
                raise ValueError('Use the reviewed scoped PostgreSQL role, never the administrator credential.')
            if managed:
                query=parse_qs(dsn.query)
                cache=urlsplit(cfg.redis_url);cq=parse_qs(cache.query)
                if query.get('sslmode')!=['verify-full'] or query.get('sslrootcert')!=['/etc/ssl/certs/ca-certificates.crt']:raise ValueError('Managed database TLS verification required.')
                if cache.scheme!='rediss' or cache.hostname!='sugan-desk-redis-sample-d35d78a9.eastus2.redis.azure.net' or cache.port!=10000 or cache.path!='/0' or not cache.password or cq.get('ssl_cert_reqs')!=['required'] or cq.get('ssl_check_hostname')!=['true']:raise ValueError('Reviewed managed Redis TLS destination required.')
                if cfg.database_pool_size>2 or cfg.worker_database_pool_size>1 or cfg.worker_concurrency>1:raise ValueError('Managed sample connection/concurrency budget exceeded.')
            checks.append(role+': closed production identity/routing/storage settings')
        except Exception as exc:blockers.append(role+': '+type(exc).__name__+'; configuration missing or fails the closed production contract')
    required_secrets=('internal-signing.pem','internal-public.pem','mcp-review.json','admin.env','database-roles.json')
    if value.get('data_profile')!='managed-sample':required_secrets+=('postgres-password','redis.conf')
    for name in required_secrets:
        path=secrets/name
        if not path.is_file() or path.is_symlink() or path.is_junction():blockers.append('Missing/untrusted runtime secret artifact: '+name)
    for name in ('aws-config','workload.crt','workload.key','credentials'):
        if (secrets/name).exists():blockers.append('Unapproved legacy provider credential present: '+name)
    checks.append('Foundry: managed identity only; no AWS credentials or fallback')
    return {'configuration_valid':not blockers,'blockers':blockers,'checks':checks,
        'external_gates':['Real Entra app ownership/consent and signed-user membership acceptance',
            'Foundry VM managed identity role and live route verification',
            'Actual Azure RBAC/policy/template validation and what-if with real parameters',
            'Paid Kimi quality and constrained multi-provider/cheap-model requirement decision'],
        'azure_deployed':False,'basis':'local read-only configuration validation; not proof external prerequisites passed'}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',required=True);parser.add_argument('--secret-root');parser.add_argument('--public-only',action='store_true')
    args=parser.parse_args(argv)
    try:
        value=json.loads(Path(args.config).read_text())
        if args.public_only:
            public_config(value);report={'configuration_valid':True,'basis':'public parameters only; runtime secrets and external gates are not validated','azure_deployed':False}
        else:report=inspect(value,secret_root=args.secret_root)
    except (OSError,ValueError,TypeError):report={'configuration_valid':False,'blockers':['Provide a valid closed public deployment configuration. No credential values are printed.'],'azure_deployed':False}
    print(json.dumps(report,indent=2));return 0 if report['configuration_valid'] else 2


if __name__=='__main__':raise SystemExit(main())
