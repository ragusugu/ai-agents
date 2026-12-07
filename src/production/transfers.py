"""Explicit local source selection -> authenticated durable server workflow."""
import hashlib
import json
import os
from pathlib import Path
import shlex
from model import DeskError
from naive_rag.rag_chunker import load_policies

ROOT=Path(__file__).resolve().parents[2]


def arguments(command,text):
    if not text.strip():raise DeskError('Provide the exact source path for /'+command+'.')
    from desk import build_parser
    words=[w[1:-1] if len(w)>1 and w[0]==w[-1] and w[0] in '\"\'' else w for w in shlex.split(text,posix=False)]
    try:return build_parser().parse_args([command,*words])
    except SystemExit as exc:raise DeskError('Check the source path/options for /'+command+'.') from exc


def execute(connection,command,text,*,on_event=None):
    args=arguments(command,text)
    return execute_args(connection,command,args,on_event=on_event)


def execute_args(connection,command,args,*,on_event=None):
    if getattr(args,'direct',False):raise DeskError('Use a standalone --direct command for an explicitly local workflow.')
    if command!='ingest':
        from production.extraction_transfer import execute as extract
        return extract(connection,args,on_event=on_event)
    source=getattr(args,'source_option',None) or getattr(args,'source',None)
    if not source:raise DeskError('An explicit Markdown source is required.')
    if getattr(args,'db_dir',None):raise DeskError('Hosted policy storage is tenant-scoped on the server; use --direct for an explicitly local --db-dir.')
    if any(getattr(args,key,None) is not None for key in ('embed_model','cache_dir','threads','batch_size')):
        raise DeskError('Hosted embedding configuration is operator-managed; use --direct for local embedding overrides.')
    if getattr(args,'source_option',None) and getattr(args,'source',None):raise DeskError('Provide one source path, either positional or with --source.')
    path=Path(source).expanduser()
    if not path.is_absolute():path=ROOT/path
    path=path.resolve();policies=load_policies(path)
    # Existing shared loader enforces flat UTF-8 .md sources. Original byte
    # hashes, text and filename#index citation identity survive cloud transfer.
    group=path if path.is_dir() else path.parent
    value={'source_group':hashlib.sha256(os.path.normcase(str(group)).encode()).hexdigest(),
        'source_kind':'folder' if path.is_dir() else 'file','files':[{'name':p.name,'content':p.text,'sha256':p.sha256} for p in policies],
        'reset':bool(getattr(args,'reset',False)),'mode':getattr(args,'rag_mode','naive'),'chunk_size':getattr(args,'chunk_size',500),'overlap':getattr(args,'overlap',50)}
    result=connection.submit_job('ingest',value)
    job=result['job_id'];print('Policy ingest job · '+job)
    connection.events(job,on_event=on_event)
    final=connection.job(job)
    if final['status']!='complete':raise DeskError('Policy ingest did not complete; inspect its saved job events.')
    print(json.dumps(final['result'],ensure_ascii=False,indent=2))
    return final
