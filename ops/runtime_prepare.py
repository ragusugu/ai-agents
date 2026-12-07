"""Operator-only preparation of deployment-specific runtime artifacts.

Runs on the owned VM. Never prints secret values. Key Vault sync is an explicit
host operation; application containers cannot acquire vault tokens.
"""
import argparse,json,os,secrets,urllib.request,urllib.parse
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

ROOT=Path('/srv/sugan-desk');STATE=ROOT/'state';PRIVATE=STATE/'secrets'
HOST='sugan-desk-c15.eastus.cloudapp.azure.com'
TENANT='2b127c7d-1a0b-4e98-8e9e-d333a2c78ba7'
API='21c39c57-37ce-4f93-98f7-d020a5a02744';CLI='4e43ef0b-b450-456b-a8ff-a84419670650'
def write(path,value,uid=0,mode=0o400):
    if path.is_symlink():raise ValueError('Linked secret destination')
    raw=value if isinstance(value,bytes) else value.encode()
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('Existing deployment artifact differs; no implicit rotation')
    else:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode)
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    os.chown(path,uid,uid);os.chmod(path,mode)
def env(values):return ''.join(k+'='+str(v)+'\n' for k,v in values.items())
def vault_bootstrap(client_id):
    if not client_id:raise ValueError('The scoped host bootstrap identity is required')
    url='http://169.254.169.254/metadata/identity/oauth2/token?'+urllib.parse.urlencode({'api-version':'2018-02-01','resource':'https://vault.azure.net','client_id':client_id})
    with urllib.request.urlopen(urllib.request.Request(url,headers={'Metadata':'true'}),timeout=10) as r:token=json.load(r)['access_token']
    req=urllib.request.Request('https://sugan-desk-kv-d35d78a9.vault.azure.net/secrets/runtime-bootstrap?api-version=7.4',headers={'Authorization':'Bearer '+token})
    with urllib.request.urlopen(req,timeout=20) as r:return json.loads(json.load(r)['value'])
def main():
    p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--sandbox-image',required=True);p.add_argument('--caddy-image',required=True);a=p.parse_args()
    PRIVATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    generation=PRIVATE/'bootstrap.json'
    value=vault_bootstrap(os.environ.get('DESK_BOOTSTRAP_CLIENT_ID'))
    write(generation,json.dumps(value))
    # Parent traversal is allowed; each secret file is separately owner-restricted.
    PRIVATE.chmod(0o711)
    write(PRIVATE/'postgres-password',value['postgres'],mode=0o444)
    write(PRIVATE/'redis.conf','bind 127.0.0.1\nprotected-mode yes\nrequirepass '+value['redis']+'\nappendonly yes\nmaxmemory 256mb\nmaxmemory-policy allkeys-lru\n',mode=0o444)
    write(PRIVATE/'internal-signing.pem',value['private'],10001)
    write(PRIVATE/'internal-public.pem',value['public'],mode=0o444)
    def dsn(role):return 'postgresql://sugan_'+role+':'+value[role]+'@127.0.0.1:5432/sugan_desk'
    write(PRIVATE/'admin.env',env({'DESK_DATABASE_URL':'postgresql://sugan_admin:'+value['postgres']+'@127.0.0.1:5432/sugan_desk'}))
    write(PRIVATE/'database-roles.json',json.dumps({k:value[k] for k in ('api','worker','gateway','mcp')}))
    for role in ('api','worker1','worker2','gateway','mcp'):
        kind='worker' if role.startswith('worker') else role
        data={'DESK_ENV':'production','DESK_PROVIDER_MODE':'foundry','DESK_DATABASE_URL':dsn(kind),
          'DESK_REDIS_URL':'redis://:'+value['redis']+'@127.0.0.1:6379/0','DESK_ISSUER':'https://login.microsoftonline.com/'+TENANT+'/v2.0',
          'DESK_AUDIENCE':API,'DESK_JWKS_URL':'https://login.microsoftonline.com/'+TENANT+'/discovery/v2.0/keys',
          'DESK_GATEWAY_URL':'https://'+HOST+'/internal/gateway','DESK_MCP_URL':'https://'+HOST+'/mcp',
          'DESK_RUNTIME_ROOT':str(STATE/role) if kind=='worker' else '/var/lib/desk','DESK_INTERNAL_PUBLIC_KEY':'/run/secrets/internal-public.pem',
          'DESK_FOUNDRY_ENDPOINT':'https://sugan-desk-ai.services.ai.azure.com/openai/v1','DESK_FOUNDRY_DEPLOYMENT':'sugan-kimi-k31'}
        if kind in ('api','worker'):data['DESK_INTERNAL_KEY']='/run/secrets/internal-signing.pem'
        if kind=='api':data.update(DESK_PUBLIC_CLIENT_ID=CLI,DESK_API_SCOPE='api://'+API+'/Desk.Access')
        if kind=='worker':data.update(DESK_WORKER_DATABASE_URL=dsn(kind),DESK_SANDBOX_IMAGE=a.sandbox_image,DESK_DOCKER='/usr/bin/docker',DESK_MCP_REVIEW='/run/secrets/mcp-review.json')
        if kind=='gateway':data['DESK_GATEWAY_DATABASE_URL']=dsn(kind)
        if kind=='mcp':data['DESK_MCP_DATABASE_URL']=dsn(kind)
        write(PRIVATE/(role+'.env'),env(data),10002 if kind=='gateway' else 10001)
    images={'postgres_image':'pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd',
        'redis_image':'redis@sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe'}
    cfg={'subscription':'c13edc96-9b36-40ad-b0f3-6111336ca4bd','resource_group':'suganeshwaran-hack26','location':'eastus','public_host':HOST,
        'image':a.image,'caddy_image':a.caddy_image,**images,'state_root':str(STATE),'secrets_root':str(PRIVATE),
        'foundry_endpoint':'https://sugan-desk-ai.services.ai.azure.com/openai/v1','foundry_deployment':'sugan-kimi-k31'}
    write(ROOT/'deployment.json',json.dumps(cfg,indent=2),mode=0o644)
    print('Deployment-specific artifacts prepared; no secret values emitted. Key Vault sync/read verification remains a separate required step.')
if __name__=='__main__':main()
