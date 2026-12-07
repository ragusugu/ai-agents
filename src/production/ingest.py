"""The shared C4 ingest algorithm with PostgreSQL atomic storage, no Chroma fork."""
from contextlib import contextmanager,nullcontext
import hashlib
from pathlib import Path
import uuid
from model import DeskError
from naive_rag.ingest import ingest_policies
from naive_rag.local_embeddings import configured_embeddings,validate_vectors
from naive_rag.vector_store import fingerprint_id
from production.store import Conflict,digest,j


class ManifestPresence:
    def __init__(self,owner):self.owner=owner
    def exists(self):return self.owner.existed


class PolicyStore:
    def __init__(self,store,p,job,*,mode='naive',read_only=False,connection=None):
        if mode not in {'naive','advanced'}:raise DeskError('Unknown policy index mode.')
        self.store,self.p,self.job=store,p,job;self.existed=False
        self.mode,self.read_only,self.connection=mode,read_only,connection
        self.table='sugan_advanced_policy_indexes' if mode=='advanced' else 'sugan_policy_indexes'
        self.manifest_path=ManifestPresence(self);self.version=None
    @contextmanager
    def exclusive(self):
        with self.store.pool.connection() as c:
            key='tenant-ingest:'+self.p.tenant
            if not c.execute('SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok',(key,)).fetchone()['ok']:
                raise Conflict('Another policy ingest is active for this tenant; retry after it finishes.')
            try:yield
            finally:c.execute('SELECT pg_advisory_unlock(hashtextextended(%s,0))',(key,))
    def inspect(self,config,*,reset=False):
        self.p.require('documents:read' if self.read_only else 'documents:write')
        if self.read_only and reset:raise DeskError('Read-only policy snapshot cannot reset an index.')
        if reset:self.p.require('documents:admin')
        with (nullcontext(self.connection) if self.connection is not None else self.store.tx(self.p,repeatable_read=True,read_only=True)) as c:
            row=c.execute('SELECT config,files,fingerprint FROM '+self.table).fetchone()
            records=c.execute("SELECT name,citation_id,body,ingest_metadata FROM sugan_documents WHERE ingest_metadata!='{}'::jsonb AND COALESCE(ingest_metadata->>'index_kind','naive')=%s",(self.mode,)).fetchall()
        self.existed=row is not None;self.version=digest(row) if row else None
        if row and not reset and (row['fingerprint']!=fingerprint_id(row['config']) or row['fingerprint']!=fingerprint_id(config)):
            raise DeskError('Policy embedding/chunking configuration changed; an explicit authorized reset is required.')
        if reset:return {},{}
        if not row and records:raise DeskError('Policy manifest is missing; refusing to trust orphan chunks.')
        files=row['files'] if row else {}
        expected={key for entry in files.values() for key in entry['chunk_ids']}
        if {r['citation_id'] or r['name'] for r in records}!=expected:raise DeskError('Policy chunk manifest is inconsistent; inspect before reset.')
        return files,{r['citation_id'] or r['name']:(r['body'],r['ingest_metadata']) for r in records}
    def publish(self,config,files,changed,stale_ids,*,reset=False,progress=None):
        if self.read_only:raise DeskError('Read-only policy adapter cannot publish.')
        fingerprint=fingerprint_id(config)
        with self.store.tx(self.p) as c:
            self.store._fence(c,self.job['id'],self.job['lease_token'])
            row=c.execute('SELECT config,files,fingerprint FROM '+self.table+' FOR UPDATE').fetchone()
            if (digest(row) if row else None)!=self.version:raise Conflict('Policy manifest changed before publication.')
            if reset:c.execute("DELETE FROM sugan_documents WHERE ingest_metadata!='{}'::jsonb AND COALESCE(ingest_metadata->>'index_kind','naive')=%s",(self.mode,))
            elif stale_ids:c.execute('DELETE FROM sugan_documents WHERE name=ANY(%s) AND ingest_metadata!=\'{}\'::jsonb',([self.storage_name(v) for v in stale_ids],))
            for chunks,vectors in changed:
                vectors=validate_vectors(vectors,len(chunks),384)
                for chunk,vector in zip(chunks,vectors):
                    metadata={'source_file':chunk.source_file,'chunk_index':chunk.chunk_index,
                        'source_path':files[chunk.source_file]['source_path'],'file_sha256':chunk.file_sha256,
                        'token_count':chunk.token_count,'document_sha256':hashlib.sha256(chunk.text.encode('utf-8')).hexdigest(),'fingerprint':fingerprint,'index_kind':self.mode}
                    wire='['+','.join(str(v) for v in vector)+']'
                    c.execute('''INSERT INTO sugan_documents(tenant_id,id,name,body,embedding,source_hash,ingest_metadata,citation_id,source_name)
                        VALUES(%s,%s,%s,%s,%s::vector,%s,%s,%s,%s)
                        ON CONFLICT(tenant_id,name) DO UPDATE SET body=excluded.body,embedding=excluded.embedding,
                        source_hash=excluded.source_hash,ingest_metadata=excluded.ingest_metadata,citation_id=excluded.citation_id,source_name=excluded.source_name''',
                        (self.p.tenant,str(uuid.uuid4()),self.storage_name(chunk.chunk_id),chunk.text,wire,metadata['document_sha256'],j(metadata),chunk.chunk_id,chunk.source_file))
            c.execute('''INSERT INTO '''+self.table+'''(tenant_id,config,files,fingerprint) VALUES(%s,%s,%s,%s)
                ON CONFLICT(tenant_id) DO UPDATE SET config=excluded.config,files=excluded.files,fingerprint=excluded.fingerprint,updated_at=now()''',
                (self.p.tenant,j(config),j(files),fingerprint))
        self.existed=True
    def storage_name(self,identifier):return 'advanced:'+identifier if self.mode=='advanced' else identifier


def materialize(root,files):
    root=Path(root)
    if root.is_symlink() or root.is_junction():raise DeskError('Upload workspace cannot be a link.')
    root.mkdir(parents=True,exist_ok=True)
    for source in files:
        target=root/source.name
        if target.parent.resolve()!=root.resolve():raise DeskError('Upload path escaped its admitted workspace.')
        if target.is_symlink() or target.is_junction():raise DeskError('Upload file cannot be a link.')
        raw=source.content.encode('utf-8')
        if hashlib.sha256(raw).hexdigest()!=source.sha256:raise DeskError('Uploaded source hash changed.')
        if target.exists() and target.read_bytes()!=raw:raise DeskError('An admitted job source changed; original preserved.')
        if not target.exists():target.write_bytes(raw)
    return root


def execute(settings,store,p,job):
    from production.contracts import IngestRequest
    value=IngestRequest.model_validate(job['payload']);p.require('documents:write')
    if value.reset:p.require('documents:admin')
    root=settings.root/'jobs'/p.key/str(job['id'])
    physical=materialize(root/'sources',value.files)
    source=physical if value.source_kind=='folder' else physical/value.files[0].name
    logical='desk-policy://'+p.tenant+'/'+value.source_group
    if value.source_kind=='file':logical+='/'+value.files[0].name
    adapter=PolicyStore(store,p,job,mode=value.mode)
    def progress(event):
        store.event(p,str(job['id']),'progress',{'phase':'ingest','event':event['kind'],
            **{k:v for k,v in event.items() if k in {'source','completed','total'}}},job['lease_token'])
    with adapter.exclusive():
        if value.mode=='advanced':
            from advanced_rag.ingest import ingest_sources
            result=ingest_sources(source,db_dir=root/'advanced-index-lock',store=adapter,source_identity=logical,
                embedder=configured_embeddings(offline=True),reset=value.reset,progress=progress)
        else:
            result=ingest_policies(source,db_dir=root/'index-lock',store=adapter,source_identity=logical,
                embedder=configured_embeddings(offline=True),reset=value.reset,chunk_size=value.chunk_size,overlap=value.overlap,progress=progress)
    # Source roots are internal implementation detail, not model/user data.
    result={k:v for k,v in result.items() if k not in {'source','db_dir'}}
    result.update(storage='tenant-scoped PostgreSQL/pgvector',mode=value.mode,provider_requests=0)
    store.finish(p,str(job['id']),result,job['lease_token'])
    return result
