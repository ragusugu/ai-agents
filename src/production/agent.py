"""Compose the existing bounded loop with reviewed read MCP and shared context."""
from contextlib import contextmanager
from pathlib import Path
from agent_loop.engine import run
from agent_loop.limits import Limits
from context_engineering.policy import ContextRegistry
from guardrails.mcp import verify_launch
from guardrails.registry import ReaderRegistry
from mcp_client.config import MCPConfig,ServerConfig
from mcp_client.connections import Connections
from mcp_client.registry import MCPRegistry
from production.context import PostgresArtifacts
from production.mcp_auth import DelegatedMCPAuth
from production.store import j


@contextmanager
def registry(settings,store,p,job):
    # A trusted operator's reviewed deployment manifest is mandatory. Runtime
    # discovery cannot grant itself authority or silently update schema pins.
    config=MCPConfig(version=1,timeout_seconds=20.0,security_review=settings.mcp_review or None,
        servers={'tenant':ServerConfig(transport='streamable-http',url=settings.mcp_url,trusted=True)})
    from guardrails.mcp import read_review
    review=read_review(config)
    config.servers['tenant'].allow_tools=sorted(review['servers'].get('tenant',{}).get('tools',{}))
    verify_launch(config)
    auth=DelegatedMCPAuth(p,settings.internal_key,settings.mcp_url)
    with Connections(config,http_auth={'tenant':auth}) as conn:
        def record(value):
            store.event(p,str(job['id']),'progress',{'kind':'agent_audit','record':value},job['lease_token'])
        remote=MCPRegistry(conn,log_path=Path('postgres-events')/str(job['id']),event_sink=record)
        from agent_loop.engine import PROMPT
        instructions=(Path(__file__).resolve().parents[2]/'AGENTS.md').read_text(encoding='utf-8')
        if len(instructions.encode())>32768:raise __import__('model').DeskError('Project startup instructions exceed their budget.')
        remote.system_prompt=PROMPT+'\nProject instructions (operator-configured):\n'+instructions+'\n'+settings.prompt_suffix
        reader=ReaderRegistry(remote,question=job['payload']['message'],principal=p,
            session=job['payload']['session_id'],budget_in_gateway=True)
        from production.workflows import Workflows
        hosted=Workflows(reader,settings=settings,store=store,p=p,job=job)
        # Scratchpad/artifacts survive this job's restart, but a rejected turn's
        # notes must not become the next conversational turn's memory.
        with store.tx(p) as c:
            store._fence(c,job['id'],job['lease_token'])
            c.execute('INSERT INTO sugan_sessions(tenant_id,id,user_id,state,authority_scope) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                      (p.tenant,job['id'],p.user,j({'kind':'chat-job-artifacts'}),p.authority_key))
        yield ContextRegistry(hosted,threshold=settings.context_threshold,artifacts=PostgresArtifacts(store,p,str(job['id'])))


def chat(settings,store,p,job,client,history,emit):
    with registry(settings,store,p,job) as tools:
        from production.sandbox import wrap
        tools,state=wrap(tools,settings,store,p,job,history)
        if state:client.counter=state['steps']
        result=run(job['payload']['message'],client=client,model='us.moonshotai.kimi-k3.1',history=history,
            limits=Limits(max_steps=8,seconds=120,token_budget=24000,output_tokens=settings.output_tokens),registry=tools,on_text=emit,resume_state=state)
        if hasattr(tools,'hosted_journal'):
            current=store.job(p,str(job['id']))['checkpoint']
            if result.get('status')=='waiting_approval':
                request=result['approval_request']
                row=next(r for r in reversed(tools.journal.read()) if r['event']=='approval_requested' and r['request']==request)
                store.suspend(p,str(job['id']),request,{'kind':'sandbox_operation','tool':row['tool'],'arguments_sha256':row['arguments_sha256'],
                    'notice':'Local sandbox write only; approval grants no network, refund or email permission.'},current,job['lease_token'])
            if current.get('sandbox_files'):result.update(sandbox_files=current['sandbox_files'],sandbox_job=str(job['id']))
        return result
