"""Reversible local PostgreSQL/Redis bootstrap; no Azure provisioning or inference."""
import argparse
import hashlib,json,os,secrets,subprocess,sys,time
from pathlib import Path
import psycopg
from psycopg import sql
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from langgraph.checkpoint.postgres import PostgresSaver
import redis

ROOT=Path(__file__).resolve().parents[2]
DOCKER=os.environ.get('DESK_DOCKER') or str(Path.home()/'Programs/DockerDesktop/resources/bin/docker.exe')

def docker(*args):
    completed=subprocess.run([DOCKER,*args],text=True,capture_output=True)
    if completed.returncode:raise RuntimeError('Local Docker command failed: '+args[0]+'. Inspect the owned container log; credentials are not echoed.')
    return completed.stdout.strip()

def read_env(path):return dict(line.split('=',1) for line in path.read_text().splitlines() if line and not line.startswith('#'))
def write_env(path,values):
    path.write_text(''.join(k+'='+str(v)+'\n' for k,v in values.items()),encoding='utf-8')
    if os.name!='nt':path.chmod(0o600)

def main():
    base=ROOT/'.desk/c15';base.mkdir(parents=True,exist_ok=True);path=base/'runtime.env'
    if path.exists():values=read_env(path)
    else:
        values={'POSTGRES_USER':'sugan_admin','POSTGRES_PASSWORD':secrets.token_hex(24),'POSTGRES_DB':'sugan_desk',
            'REDIS_PASSWORD':secrets.token_hex(24),'SUGAN_API_PASSWORD':secrets.token_hex(24),'SUGAN_WORKER_PASSWORD':secrets.token_hex(24),
            'SUGAN_GATEWAY_PASSWORD':secrets.token_hex(24),'SUGAN_MCP_PASSWORD':secrets.token_hex(24),'DESK_LOCAL_AUTH_KEY':secrets.token_hex(32)}
        write_env(path,values)
    private=base/'internal-signing.pem';public=base/'internal-public.pem'
    if not private.exists():
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        if os.name!='nt':private.chmod(0o600)
    write_env(base/'postgres.env',{k:values[k] for k in ['POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB']})
    write_env(base/'redis.env',{'REDIS_PASSWORD':values['REDIS_PASSWORD']})
    owner=hashlib.sha256(str(ROOT.resolve()).casefold().encode()).hexdigest()
    specs=[('sugan-desk-postgres-c15','pgvector/pgvector:pg17','127.0.0.1:55432:5432',base/'postgres.env',[]),
           ('sugan-desk-redis-c15','redis:7.4-alpine','127.0.0.1:56379:6379',base/'redis.env',['sh','-c','exec redis-server --requirepass "$REDIS_PASSWORD" --maxmemory 64mb --maxmemory-policy allkeys-lru'])]
    images={}
    for name,image,port,env,args in specs:
        images[image]=json.loads(docker('image','inspect',image))[0]['RepoDigests'][0]
        existing=subprocess.run([DOCKER,'inspect','--format','{{json .Config.Labels}}',name],capture_output=True,text=True)
        if existing.returncode==0:
            labels=json.loads(existing.stdout)
            if labels.get('desk.workspace')!=owner or labels.get('desk.challenge')!='c15':raise RuntimeError('Existing container belongs to another workspace; no changes made.')
            docker('start',name)
        else:
            options=['run','-d','--name',name,'--label','desk.workspace='+owner,'--label','desk.challenge=c15','--env-file',str(env),'-p',port]
            if 'postgres' in name:options+=['--volume','sugan-desk-postgres-c15:/var/lib/postgresql/data']
            docker(*options,images[image],*args)
    admin=f"postgresql://sugan_admin:{values['POSTGRES_PASSWORD']}@127.0.0.1:55432/sugan_desk"
    redis_url=f"redis://:{values['REDIS_PASSWORD']}@127.0.0.1:56379/0"
    deadline=time.monotonic()+45
    while True:
        try:
            with psycopg.connect(admin,connect_timeout=2) as c:c.execute('SELECT1'.replace('SELECT1','SELECT 1'))
            redis.Redis.from_url(redis_url,socket_timeout=2).ping();break
        except Exception:
            if time.monotonic()>deadline:raise RuntimeError('Owned local databases did not become ready; no reset/delete attempted.')
            time.sleep(1)
    with psycopg.connect(admin,autocommit=True) as c:
        c.execute((ROOT/'src/production/schema.sql').read_text(encoding='utf-8-sig'))
        PostgresSaver(c).setup()
        for role,key in [('sugan_api','SUGAN_API_PASSWORD'),('sugan_worker','SUGAN_WORKER_PASSWORD'),('sugan_gateway','SUGAN_GATEWAY_PASSWORD'),('sugan_mcp','SUGAN_MCP_PASSWORD')]:
            if not c.execute('SELECT1 FROM pg_roles WHERE rolname=%s'.replace('SELECT1','SELECT 1'),(role,)).fetchone():
                c.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS').format(sql.Identifier(role),sql.Literal(values[key])))
            c.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(sql.Identifier(role)))
        c.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        owned=['sugan_sessions','sugan_documents','sugan_memory','sugan_orders','sugan_catalog','sugan_jobs','sugan_events','sugan_effects','sugan_approvals','sugan_usage','sugan_gateway_responses','sugan_feedback']
        for role in ['sugan_api','sugan_worker']:
            for table in owned:c.execute(sql.SQL('GRANT SELECT,INSERT,UPDATE,DELETE ON {} TO {}').format(sql.Identifier(table),sql.Identifier(role)))
        for role in ['sugan_api','sugan_worker','sugan_gateway','sugan_mcp']:c.execute(sql.SQL('GRANT SELECT ON sugan_memberships,sugan_releases TO {}').format(sql.Identifier(role)))
        c.execute('GRANT INSERT ON sugan_queue TO sugan_api')
        c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_queue TO sugan_worker')
        c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_usage,sugan_gateway_responses TO sugan_gateway')
        c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_contexts,sugan_context_payloads TO sugan_worker')
        c.execute('GRANT SELECT,INSERT ON sugan_harness_events TO sugan_worker')
        c.execute('GRANT SELECT ON sugan_contexts,sugan_context_payloads TO sugan_api')
        c.execute('GRANT SELECT,INSERT ON sugan_online_evals TO sugan_worker')
        c.execute('GRANT SELECT ON sugan_online_evals TO sugan_api')
        c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_policy_indexes,sugan_advanced_policy_indexes TO sugan_worker')
        c.execute('GRANT SELECT ON sugan_policy_indexes,sugan_advanced_policy_indexes TO sugan_mcp')
        c.execute('GRANT SELECT ON sugan_release_evals,sugan_release_control TO sugan_api,sugan_worker,sugan_gateway')
        c.execute('GRANT SELECT ON sugan_documents,sugan_memory,sugan_orders,sugan_catalog TO sugan_mcp')
        checkpoint_tables=[r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'checkpoint%'").fetchall()]
        for table in checkpoint_tables:c.execute(sql.SQL('GRANT SELECT,INSERT,UPDATE,DELETE ON {} TO sugan_worker').format(sql.Identifier(table)))
    common={'DESK_ENV':'local','DESK_PROVIDER_MODE':'scripted','DESK_REDIS_URL':redis_url,'DESK_RUNTIME_ROOT':str(base),
        'DESK_ISSUER':'https://local.sugan.desk','DESK_AUDIENCE':'sugan-desk-api','DESK_GATEWAY_URL':'http://127.0.0.1:8871','DESK_INTERNAL_PUBLIC_KEY':str(public)}
    dsns={role:f"postgresql://sugan_{role}:{values['SUGAN_'+role.upper()+'_PASSWORD']}@127.0.0.1:55432/sugan_desk" for role in ['api','worker','gateway','mcp']}
    for role in dsns:
        output={**common,'DESK_DATABASE_URL':dsns[role]}
        if role=='api':output.update(DESK_LOCAL_AUTH_KEY=values['DESK_LOCAL_AUTH_KEY'],DESK_INTERNAL_KEY=str(private))
        if role=='worker':output.update(DESK_WORKER_DATABASE_URL=dsns[role],DESK_INTERNAL_KEY=str(private))
        if role=='gateway':output['DESK_GATEWAY_DATABASE_URL']=dsns[role]
        if role=='mcp':output['DESK_MCP_DATABASE_URL']=dsns[role]
        write_env(base/(role+'.env'),output)
    write_env(base/'admin.env',{'DESK_DATABASE_URL':admin,**common})
    (base/'images.json').write_text(json.dumps(images,indent=2),encoding='utf-8')
    print('Owned PostgreSQL/pgvector and Redis ready; scoped credentials and immutable image digests persisted locally. No inference or Azure resources created.')

if __name__=='__main__':main()
