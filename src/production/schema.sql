CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS sugan_memberships (
 tenant_id uuid NOT NULL, user_id text NOT NULL, scopes text[] NOT NULL,
 customer text, refund_account text, recipients text[] NOT NULL DEFAULT '{}', domains text[] NOT NULL DEFAULT '{}', active boolean NOT NULL DEFAULT true,
 PRIMARY KEY(tenant_id,user_id));
CREATE TABLE IF NOT EXISTS sugan_sessions (
 tenant_id uuid NOT NULL, id uuid NOT NULL, user_id text NOT NULL, messages jsonb NOT NULL DEFAULT '[]', state jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,id));
CREATE TABLE IF NOT EXISTS sugan_documents (
 tenant_id uuid NOT NULL, id uuid NOT NULL, name text NOT NULL, body text NOT NULL, embedding vector(384), source_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,id), UNIQUE(tenant_id,name));
CREATE TABLE IF NOT EXISTS sugan_memory (
 tenant_id uuid NOT NULL, user_id text NOT NULL, key text NOT NULL, value jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,user_id,key));
CREATE TABLE IF NOT EXISTS sugan_orders (
 tenant_id uuid NOT NULL, id text NOT NULL, data jsonb NOT NULL, PRIMARY KEY(tenant_id,id));
CREATE TABLE IF NOT EXISTS sugan_catalog (
 tenant_id uuid NOT NULL, sku text NOT NULL, data jsonb NOT NULL, PRIMARY KEY(tenant_id,sku));
CREATE TABLE IF NOT EXISTS sugan_jobs (
 tenant_id uuid NOT NULL, id uuid NOT NULL, user_id text NOT NULL, kind text NOT NULL, request_key text NOT NULL, request_hash text NOT NULL,
 payload jsonb NOT NULL, status text NOT NULL DEFAULT 'queued', checkpoint jsonb NOT NULL DEFAULT '{}', result jsonb,
 attempts integer NOT NULL DEFAULT 0, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,id), UNIQUE(tenant_id,user_id,request_key));
CREATE TABLE IF NOT EXISTS sugan_queue (
 tenant_id uuid NOT NULL, job_id uuid PRIMARY KEY, user_id text NOT NULL, available_at timestamptz NOT NULL DEFAULT now(),
 lease_owner text, lease_token uuid, lease_until timestamptz, published boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS sugan_events (
 tenant_id uuid NOT NULL, job_id uuid NOT NULL, seq bigint NOT NULL, event text NOT NULL, data jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,job_id,seq));
CREATE TABLE IF NOT EXISTS sugan_effects (
 tenant_id uuid NOT NULL, job_id uuid NOT NULL, key text NOT NULL, kind text NOT NULL, payload_hash text NOT NULL, receipt jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,job_id,key));
CREATE TABLE IF NOT EXISTS sugan_approvals (
 tenant_id uuid NOT NULL, job_id uuid NOT NULL, request_id text NOT NULL, decision jsonb, actor text,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,job_id,request_id));
CREATE TABLE IF NOT EXISTS sugan_usage (
 tenant_id uuid NOT NULL, id uuid NOT NULL, user_id text NOT NULL, request_key text NOT NULL, provider text NOT NULL, model text NOT NULL,
 task text NOT NULL, state text NOT NULL DEFAULT 'reserved', reserved numeric(20,10) NOT NULL, cost numeric(20,10) NOT NULL DEFAULT 0,
 input_tokens bigint NOT NULL DEFAULT 0, output_tokens bigint NOT NULL DEFAULT 0, cache_read_tokens bigint NOT NULL DEFAULT 0,
 cache_write_tokens bigint NOT NULL DEFAULT 0, metadata jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,id), UNIQUE(tenant_id,user_id,request_key,provider));
CREATE TABLE IF NOT EXISTS sugan_gateway_responses (
 tenant_id uuid NOT NULL, user_id text NOT NULL, request_key text NOT NULL, payload_hash text NOT NULL, response jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,user_id,request_key));
CREATE TABLE IF NOT EXISTS sugan_feedback (
 tenant_id uuid NOT NULL, id uuid NOT NULL, user_id text NOT NULL, job_id uuid NOT NULL, passed boolean NOT NULL, reason text NOT NULL,
 reviewed boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,id));
CREATE TABLE IF NOT EXISTS sugan_releases (
 name text PRIMARY KEY, config jsonb NOT NULL, state text NOT NULL DEFAULT 'candidate', created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS sugan_queue_due ON sugan_queue(available_at,lease_until);
CREATE INDEX IF NOT EXISTS sugan_usage_window ON sugan_usage(tenant_id,user_id,created_at);
CREATE INDEX IF NOT EXISTS sugan_documents_tenant ON sugan_documents(tenant_id);
DO $$
DECLARE tab text;
BEGIN
 FOREACH tab IN ARRAY ARRAY['sugan_sessions','sugan_documents','sugan_memory','sugan_orders','sugan_catalog','sugan_jobs','sugan_events','sugan_effects','sugan_approvals','sugan_usage','sugan_gateway_responses','sugan_feedback'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',tab);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',tab);
  IF NOT EXISTS(SELECT 1 FROM pg_policies WHERE tablename=tab AND policyname='sugan_tenant_boundary') THEN
   EXECUTE format('CREATE POLICY sugan_tenant_boundary ON %I USING (tenant_id = nullif(current_setting(''sugan.tenant_id'',true),'''')::uuid) WITH CHECK (tenant_id = nullif(current_setting(''sugan.tenant_id'',true),'''')::uuid)',tab);
  END IF;
 END LOOP;
END $$;
ALTER TABLE sugan_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE sugan_memberships FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_policies WHERE tablename='sugan_memberships' AND policyname='sugan_identity_boundary') THEN
  CREATE POLICY sugan_identity_boundary ON sugan_memberships USING (user_id=current_setting('sugan.user_id',true));
 END IF;
END $$;
