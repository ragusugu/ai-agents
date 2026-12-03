# Desk — Challenge 15 Azure deployment plan

Status: Planning — not approved for infrastructure execution.

## Non-negotiable scope

Use only resource group **suganeshwaran-hack26**. Do not inspect, create, modify, move or delete resources in other resource groups. Do not make subscription/tenant-wide changes or register providers automatically. All templates must use resource-group scope and deployment commands must pass this exact group. Validate every resource ID and proposed change against this boundary before execution. Existing resources in this group also require explicit ownership checks before changes.

Planning only, retained on `ch14` at the user's explicit request. Migrate the plan to the C15 implementation branch after C14 publication, before any C15 application or infrastructure edits. No C15 infrastructure or application code has been generated.

## Requirements and source

Read the supplied challenge PDF, page 18. Deliver streaming SSE chat, durable background jobs and approvals, workers/queue, Postgres/Redis state, scaled MCP, identity/tenant isolation, an AI gateway, measured model routing, gated releases/rollback, production observability, 50-session load and provider/worker chaos, architecture and on-call docs. Preserve C14 security and eight Desk slash commands. Kimi only; existing USD100 authorization covers bounded Kimi testing, not an assumed Azure infrastructure budget.

## Azure context

Signed-in subscription reported Enabled: agentic ai apps demo 2 (`c13edc96-9b36-40ad-b0f3-6111336ca4bd`). Scoped CLI verification found the exact target group in East US, provisioning state Succeeded, with no existing resources. No infrastructure mutation performed.

## Architecture

Pending evidence-based selection within the allowed group. Evaluate Azure Container Apps API/workers/MCP/gateway, durable queue, Azure Database for PostgreSQL, Redis-compatible state, managed identity/Key Vault and scoped monitoring. Review the Durable Functions/Durable Task Scheduler alternative before deciding. AWS Bedrock Kimi credentials/federation and provider failover must be explicit, without modifying external identity infrastructure or pretending one alias is an independent provider.

## Acceptance and operational targets

Pending complete requirement matrix, predeclared load targets, identity/storage boundaries, cost estimates, Kimi routing/failure scope, rollout/rollback and resource-group guard design.

## Work sequence

1. Read skill references and verify only the allowed group's metadata/resources.
2. Complete architecture, service mapping, cost/identity/network decisions and acceptance matrix.
3. Present this concrete plan for approval; finish/publish C14 independently.
4. After C14 is tested/published and this Azure plan is approved: implement in ch15, validate with azure-validate, then deploy only via azure-deploy within the fixed group.

## Validation / rollback / risks

Pending detailed design. No destructive migration, existing-resource replacement, public exposure or cloud deployment is authorized by this planning checkpoint. The one-command deploy must reject a different resource group and a failing eval gate. Document any unavailable provider/credential or regional prerequisite rather than inventing successful deployment.

## Required resource names

Every Desk resource created or used must have a name beginning **sugan**; the exact resource group remains **suganeshwaran-hack26**. Examples: `sugan-desk-api`, `sugan-desk-worker`, `sugan-desk-gateway`, `sugan-desk-mcp`, `sugandeskregistry`, `sugan-desk-postgres`, `sugan-desk-vault`, `sugan-desk-monitor`. Adapt punctuation/length to each Azure service while preserving the lowercase prefix. Existing resources without that prefix are excluded from reuse and remain untouched. The user explicitly approved exceptions only for Azure-mandated GUID and fixed child identifiers. All user-controlled service/resource names must still start with sugan. This is not an exception to the resource-group boundary; no additional or platform-managed project resource group may be used. Check managed infrastructure/resource-group behavior before service selection; no service may cause project resources in another resource group.

## Full Challenge 15 coverage matrix

| Requirement | Planned implementation and evidence |
|---|---|
| SSE chat | Authenticated streaming endpoint; actual provider deltas, cancellation/backpressure, draft/final validation; measure admission and first-model-token latency separately |
| Background jobs | Submit returns durable job ID; owner-scoped events/result APIs; idempotent enqueue, resumable checkpoints, leases and bounded retry; no long work bound to an HTTP connection |
| Approval webhooks | Verify authenticated approver, tenant/run/request binding and replay protection; persist C11 decision before resume; receipt before notice |
| Stateless API, workers and queue | Independently scaled API/worker/gateway/MCP services; durable queue plus Postgres authority and Redis-compatible cache/events; session sandbox with CPU/time/network/storage limits |
| Postgres/Redis state | Tenant-keyed durable jobs/history/effects/usage in Postgres; Redis for bounded cache/rates/fanout, never the sole authority for billing or irreversible effects; backup/migration/recovery checks |
| MCP load balancer/horizontal scale | Multiple pinned read-scoped MCP instances behind a stable balanced endpoint; explicit caller identity/deadline propagation, separate writer capability, cross-instance idempotency |
| Users/tenants and permissions | Validate issuer/audience/signature/expiry; derive principal server-side; tenant ownership and permission checks at API, workers, tools and MCP; no trusted tenant ID from model arguments |
| Tenant vectors and memory | Separate tenant namespaces/storage permissions and mandatory owner predicates; adversarial A-to-B document, vector, memory, job, trace and approval tests |
| Gateway across model providers | One protected endpoint with explicit Kimi-only route allowlist, bounded retries/fallback, streaming/unknown-outcome handling, rate/admission control, per-user/tenant budgets, attributed usage, scoped cache and central redacted logging/guardrails |
| Cheap/strong model routing | Evaluate smaller/cheaper Kimi for classification/extraction and stronger Kimi for planning; verify available model IDs/prices/access first. Kimi-only is mandatory; same-vendor routes are never called independent-provider resilience |
| Provider failover | Use genuinely distinct approved Kimi-serving routes if available. Kill primary route before first token and verify fallback with no user-visible error; never restart an ambiguous mid-stream effect or claim independent-vendor coverage without an independent provider |
| Versioned releases | Immutable image/prompt/config versions, CI benign/security gates, canary or shadow traffic, recorded release pointer and one-command rollback; prompt rollback cannot weaken host authorization |
| Production dashboards/alerts | p50/p95 admission/model-token/job latency, cost/task/user/tenant, success/tool/provider error rate, queue depth/age, unknown-usage holds and budget alerts; metadata-only/redacted traces |
| Online eval and feedback | Tenant-authorized sampling and retention, explicit feedback endpoint, versioned reviewed dataset promotion; no automatic reuse of private production data in prompts |
| 50-session load | Predeclare traffic mix, environment, endpoint/token/job-latency and error targets before running; real authenticated HTTP/SSE sessions; provider-backed measurements distinct from local scripted load |
| Provider and worker chaos | Kill one provider route and one worker; prove bounded failover, lease recovery, checkpoint resume, no duplicate mock effect/notice and no user-visible provider failure in the tested scope |
| Architecture/runbook | Service/data/trust-boundary diagram; deploy, rollback, auth, budgets, queue backlog, approval, provider outage, worker restart, backups, incident and cleanup procedures |
| Done: load meets targets | Publish actual p50/p95/error/throughput/cost against the predeclared workload and thresholds; retain failures and targeted recovery |
| Done: long job survives restart | Submit durable long job, kill worker after checkpoint, replace worker, observe completion with same job/effect IDs |
| Done: per-tenant cost report | Query actual dated ledger for explicit UTC interval; separate settled billed-token estimates, held reservations, errors and cache hits; no invented historical attribution |
| Done: isolation proof | Automated and actual API negative tests establish tenant A cannot retrieve tenant B documents or memories, including vector filters and background jobs |
| Done: one-command deploy and blocked bad release | Resource-group-scoped deployment command validates sugan naming/group, builds immutable artifacts, runs eval/preflight, deploys only after approval and refuses a bad release; azure-validate then azure-deploy |
| Stretch: custom gateway | Optional thin implementation only if it measurably meets the same routing/fallback/budget/ledger/streaming contracts; no unnecessary second competing gateway |
| Stretch: admin UI | Optional authenticated approvals/traces/budgets interface, with scoped data and no secrets; not required for initial acceptance |

## Sequence and open decisions

1. Complete only scoped Azure metadata discovery in `suganeshwaran-hack26`, read the relevant Azure references and select services/region/SKUs that meet both strict group and name constraints.
2. Specify identity, Kimi route/credential availability, tenant storage/network boundaries, load thresholds and a concrete Azure cost estimate. USD100 is the existing Kimi test allowance; do not assume a cloud infrastructure budget.
3. Present the completed architecture/cost plan for approval. Do not generate C15 infrastructure/application code during this plan-only request.
4. After C14 publication and plan approval, migrate this plan to ch15; implement/test in dependency order: identity/storage contracts, gateway, jobs/approvals, API/MCP/sandboxes, telemetry/releases, isolation/load/chaos.
5. Validate locally and with azure-validate. Deploy only through azure-deploy, only to the exact allowed group, after verifying the proposed resource set and names. Capture real cloud evidence before declaring C15 complete.

Azure service selection, concrete SKU prices, regional availability and deploy approval remain open planning gates. This matrix covers every supplied Build, Done When and optional Stretch item without claiming implementation or deployment.


## Confirmed planning decisions

- C14 tested implementation/tag7bf63817ccc9df5791b380771d08168dcc05fc3e is published and remote CI47085270762passed. C15 remains plan-only on ch14.
- Scoped Azure CLI verified subscription c13edc96-9b36-40ad-b0f3-6111336ca4bd, exact group suganeshwaran-hack26, East US, Succeeded, empty inventory. No other group is a deployment target.
- The user explicitly allowed only Azure-mandated naming exceptions for GUID/fixed identifiers. Controlled names retain the sugan prefix; all resources stay in the exact group.
- Monthly Azure infrastructure budget is awaiting the user's answer, separate from the USD100 Kimi test allowance. No SKU spending or provisioning is approved by this plan-only stage.
