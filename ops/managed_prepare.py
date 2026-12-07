"""Root-only managed sample preparation; reads the approved Key Vault secret."""
import argparse,json,os,urllib.parse,urllib.request
from pathlib import Path
from runtime_prepare import ROOT,STATE,HOST,TENANT,API,CLI,env,write

PG_HOST='sugan-desk-pg-sample-d35d78a9.postgres.database.azure.com'
REDIS_HOST='sugan-desk-redis-sample-d35d78a9.eastus2.redis.azure.net'
PRIVATE=STATE/'secrets-managed'

def database_url(role,password):
    if role not in {'api','worker','gateway','mcp','admin'} or not isinstance(password,str) or len(password)<24 or any(x in password for x in '\r\n'):
        raise ValueError('Scoped managed database credential rejected.')
    return 'postgresql://sugan_'+role+':'+urllib.parse.quote(password,safe='')+'@'+PG_HOST+'/sugan_desk?sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca-certificates.crt'

def cache_url(password):
    if not isinstance(password,str) or len(password)<24 or any(x in password for x in '\r\n'):raise ValueError('Managed cache credential rejected.')
    return 'rediss://:'+urllib.parse.quote(password,safe='')+'@'+REDIS_HOST+':10000/0?ssl_cert_reqs=required&ssl_check_hostname=true'

def vault_value(client_id):
    if not client_id:raise ValueError('Scoped bootstrap identity required.')
    query=urllib.parse.urlencode({'api-version':'2018-02-01','resource':'https://vault.azure.net','client_id':client_id})
    with urllib.request.urlopen(urllib.request.Request('http://169.254.169.254/metadata/identity/oauth2/token?'+query,headers={'Metadata':'true'}),timeout=10) as r:
        token=json.load(r)['access_token']
    request=urllib.request.Request('https://sugan-desk-kv-d35d78a9.vault.azure.net/secrets/managed-runtime-bootstrap?api-version=7.4',headers={'Authorization':'Bearer '+token})
    with urllib.request.urlopen(request,timeout=20) as r:value=json.loads(json.load(r)['value'])
    if value.get('data_profile')!='managed-sample' or value.get('postgres_host')!=PG_HOST or value.get('redis_host')!=REDIS_HOST:
        raise ValueError('Managed service destination differs from approved profile.')
    return value

def prepare(value,args):
    if value.get('data_profile')!='managed-sample' or value.get('postgres_host')!=PG_HOST or value.get('redis_host')!=REDIS_HOST:
        raise ValueError('Managed service destination differs from approved profile.')
    PRIVATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    write(PRIVATE/'bootstrap.json',json.dumps(value))
    PRIVATE.chmod(0o711)
    write(PRIVATE/'internal-signing.pem',value['private'],10001)
    write(PRIVATE/'internal-public.pem',value['public'],mode=0o444)
    write(PRIVATE/'admin.env',env({'DESK_DATABASE_URL':database_url('admin',value['postgres'])}))
    write(PRIVATE/'database-roles.json',json.dumps({k:value[k] for k in ('api','worker','gateway','mcp')}))
    # Public image metadata and current schema pins are preserved from the reviewed local deployment.
    original=json.loads((ROOT/'deployment.json').read_text())
    for role in ('api','worker1','worker2','gateway','mcp'):
        kind='worker' if role.startswith('worker') else role
        data={'DESK_ENV':'production','DESK_PROVIDER_MODE':'foundry','DESK_DATABASE_URL':database_url(kind,value[kind]),
            'DESK_REDIS_URL':cache_url(value['redis']),'DESK_DATABASE_POOL_SIZE':'2','DESK_WORKER_DATABASE_POOL_SIZE':'1','DESK_WORKER_CONCURRENCY':'1',
            'DESK_ISSUER':'https://login.microsoftonline.com/'+TENANT+'/v2.0','DESK_AUDIENCE':API,
            'DESK_JWKS_URL':'https://login.microsoftonline.com/'+TENANT+'/discovery/v2.0/keys',
            'DESK_GATEWAY_URL':'https://'+HOST+'/internal/gateway','DESK_MCP_URL':'https://'+HOST+'/mcp',
            'DESK_RUNTIME_ROOT':str(STATE/role) if kind=='worker' else '/var/lib/desk',
            'DESK_INTERNAL_PUBLIC_KEY':'/run/secrets/internal-public.pem',
            'DESK_FOUNDRY_ENDPOINT':original['foundry_endpoint'],'DESK_FOUNDRY_DEPLOYMENT':original['foundry_deployment']}
        if kind in ('api','worker'):data['DESK_INTERNAL_KEY']='/run/secrets/internal-signing.pem'
        if kind=='api':data.update(DESK_PUBLIC_CLIENT_ID=CLI,DESK_API_SCOPE='api://'+API+'/Desk.Access')
        if kind=='worker':data.update(DESK_WORKER_DATABASE_URL=database_url(kind,value[kind]),DESK_SANDBOX_IMAGE=args.sandbox_image,DESK_DOCKER='/usr/bin/docker',DESK_MCP_REVIEW='/run/secrets/mcp-review.json')
        if kind=='gateway':data['DESK_GATEWAY_DATABASE_URL']=database_url(kind,value[kind])
        if kind=='mcp':data['DESK_MCP_DATABASE_URL']=database_url(kind,value[kind])
        write(PRIVATE/(role+'.env'),env(data),10002 if kind=='gateway' else 10001)
    old_pins=STATE/'secrets'/'mcp-review.json'
    if old_pins.exists():write(PRIVATE/'mcp-review.json',old_pins.read_bytes(),10001)
    cfg={**original,'data_profile':'managed-sample','image':args.image,'caddy_image':args.caddy_image,'secrets_root':str(PRIVATE)}
    write(ROOT/'deployment-managed.json',json.dumps(cfg,indent=2),mode=0o644)

def main():
    p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--sandbox-image',required=True);p.add_argument('--caddy-image',required=True);a=p.parse_args()
    prepare(vault_value(os.environ.get('DESK_BOOTSTRAP_CLIENT_ID')),a)
    print('Managed runtime prepared from Key Vault; verified TLS and small bounded pools configured. No credentials printed.')

if __name__=='__main__':main()
