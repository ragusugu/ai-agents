"""Operator-only additive DB preparation; no role-password replacement or data reset."""
import argparse
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit,parse_qs

import psycopg
from psycopg import sql
from langgraph.checkpoint.postgres import PostgresSaver
ROOT=Path(__file__).resolve().parents[1]


def apply(connection,passwords):
    if set(passwords)!={'api','worker','gateway','mcp'} or any(not isinstance(v,str) or len(v)<24 for v in passwords.values()):
        raise ValueError('Four deployment-specific scoped role passwords are required.')
    c=connection
    c.execute((ROOT/'src/production/schema.sql').read_text(encoding='utf-8-sig'))
    PostgresSaver(c).setup()
    for name,password in passwords.items():
        role='sugan_'+name
        old=c.execute('SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=%s',(role,)).fetchone()
        if old and any(old):raise ValueError('Existing application role has unexpected elevated authority; no silent role rewrite.')
        if not old:c.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB').format(sql.Identifier(role),sql.Literal(password)))
        c.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(sql.Identifier(role)))
        c.execute(sql.SQL('GRANT SELECT ON sugan_memberships,sugan_releases TO {}').format(sql.Identifier(role)))
    c.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
    owned=['sugan_sessions','sugan_documents','sugan_memory','sugan_orders','sugan_catalog','sugan_jobs','sugan_events','sugan_effects','sugan_approvals','sugan_usage','sugan_gateway_responses','sugan_feedback']
    for role in ('sugan_api','sugan_worker'):
        for table in owned:c.execute(sql.SQL('GRANT SELECT,INSERT,UPDATE,DELETE ON {} TO {}').format(sql.Identifier(table),sql.Identifier(role)))
    c.execute('GRANT INSERT ON sugan_queue TO sugan_api')
    c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_queue,sugan_contexts,sugan_context_payloads,sugan_policy_indexes,sugan_advanced_policy_indexes TO sugan_worker')
    c.execute('GRANT SELECT ON sugan_contexts,sugan_context_payloads,sugan_online_evals TO sugan_api')
    c.execute('GRANT SELECT,INSERT ON sugan_online_evals,sugan_harness_events TO sugan_worker')
    c.execute('REVOKE UPDATE,DELETE ON sugan_harness_events FROM sugan_worker')
    c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON sugan_usage,sugan_gateway_responses TO sugan_gateway')
    c.execute('GRANT SELECT ON sugan_policy_indexes,sugan_advanced_policy_indexes,sugan_documents,sugan_memory,sugan_orders,sugan_catalog TO sugan_mcp')
    c.execute('GRANT SELECT ON sugan_release_evals,sugan_release_control TO sugan_api,sugan_worker,sugan_gateway')
    tables=[r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'checkpoint%'").fetchall()]
    for table in tables:c.execute(sql.SQL('GRANT SELECT,INSERT,UPDATE,DELETE ON {} TO sugan_worker').format(sql.Identifier(table)))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--admin-file',required=True);parser.add_argument('--roles-file',required=True)
    args=parser.parse_args()
    source=Path(args.admin_file);roles=Path(args.roles_file)
    if any(p.is_symlink() for p in (source,roles)):raise ValueError('Linked administrative files rejected.')
    values=dict(line.split('=',1) for line in source.read_text().splitlines() if line and not line.startswith('#'))
    dsn=values['DESK_DATABASE_URL'];target=urlsplit(dsn)
    managed=target.hostname=='sugan-desk-pg-sample-d35d78a9.postgres.database.azure.com'
    if (target.hostname!='127.0.0.1' and not managed) or target.path!='/sugan_desk' or target.username!='sugan_admin':raise ValueError('Unreviewed administrative database target.')
    if managed and (parse_qs(target.query).get('sslmode')!=['verify-full'] or parse_qs(target.query).get('sslrootcert')!=['/etc/ssl/certs/ca-certificates.crt']):raise ValueError('Managed PostgreSQL requires verified TLS.')
    passwords=json.loads(roles.read_text())
    for attempt in range(20):
        try:connection=psycopg.connect(dsn,autocommit=True,connect_timeout=2);break
        except psycopg.OperationalError:
            if attempt==19:raise
            time.sleep(1)
    with connection:apply(connection,passwords)
    print('Additive schema and scoped non-superuser roles prepared. No user/tenant membership, release approval, model inference or cloud resource was created.')
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:print('Database preparation blocked: '+type(exc).__name__+'. Administrative values are not echoed.');raise SystemExit(1)
