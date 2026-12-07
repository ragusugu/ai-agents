"""Explicit operator bootstrap for one approved owner/tenant and reviewed MCP."""
import argparse,hashlib,json,os
from pathlib import Path
import psycopg
from production.bootstrap import read_env
from service_configuration import Settings
from production.store import Store
from identity import Principal

TENANT='3075858f-58fa-57d1-a671-4a66ee4f1ce5'
OWNER='26a869c4-b5ce-4d17-8898-2d4987d7c917'
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('owner','pins'));p.add_argument('--secrets',default='/run/secrets');a=p.parse_args()
    root=Path(a.secrets);settings=Settings.load(root/'worker1.env',component='worker')
    user=hashlib.sha256((settings.issuer+'|'+OWNER).encode()).hexdigest()
    if a.action=='owner':
        admin=read_env(root/'admin.env')['DESK_DATABASE_URL']
        scopes=['chat','jobs:create','orders:read','catalog:read','documents:read','documents:write','memory:read','memory:write','extraction:run','refunds:request','approvals:write','metrics:read','costs:read','eval:read']
        with psycopg.connect(admin,autocommit=True) as c:
            c.execute('INSERT INTO sugan_memberships(tenant_id,user_id,tenant_name,scopes,customer,refund_account,recipients,domains) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                (TENANT,user,'Desk review',scopes,'Synthetic review customer','LOCAL-MOCK-ACCOUNT',['customer@example.test'],['example.test']))
        print('Exact approved Entra owner membership provisioned in isolated review tenant; no model-selected membership or real effects.')
    else:
        from guardrails.mcp import create_review
        from mcp_client.config import MCPConfig,ServerConfig
        from mcp_client.connections import Connections
        from production.mcp_auth import DelegatedMCPAuth
        from production.mcp_service import DEFINITIONS
        store=Store(settings.database_url)
        try:
            member=store.membership(user,TENANT)
            principal=Principal(user=user,tenant=TENANT,customer=member['customer'],refund_account=member['refund_account'],recipients=tuple(member['recipients']),domains=tuple(member['domains']),scopes=frozenset(member['scopes']))
            cfg=MCPConfig(version=1,servers={'tenant':ServerConfig(transport='streamable-http',url=settings.mcp_url,trusted=True)})
            destination=root/'mcp-review.json'
            if destination.exists():raise ValueError('Existing MCP review preserved; explicit re-review required')
            with Connections(cfg,http_auth={'tenant':DelegatedMCPAuth(principal,settings.internal_key,settings.mcp_url)}) as conn:create_review(cfg,conn.discovery,{'tenant':list(DEFINITIONS)},destination)
            os.chown(destination,10001,10001);destination.chmod(0o400)
            print('Operator-reviewed exact MCP closed read schemas pinned; no inference invoked.')
        finally:store.close()
if __name__=='__main__':main()
