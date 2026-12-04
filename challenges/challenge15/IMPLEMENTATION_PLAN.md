# Challenge 15 implementation plan — Desk in production

Created before C15 application/infrastructure edits. Branch `ch15` now contains the published C14 implementation `7bf63817ccc9df5791b380771d08168dcc05fc3e`, its successful remote CI, and documentation checkpoint `55d51b2`. The user explicitly requested C15 implementation after C14 completion. [Azure deployment plan](../../.azure/deployment-plan.md), [checklist/demos](challenge15.md), [failure/learning notebook](NOTES.md), [progress](../../PROGRESS_LOG.md).

## Current execution boundary

2026-12-03: user selected a modest Azure VM with no fixed infrastructure cap, then requested plan/requirements first and said "dont implement any". Further application/infrastructure implementation is stopped. Existing foundation remains unchanged. See [VM deployment plan](../../.azure/deployment-plan.md) and [VM requirements](AZURE_VM_REQUIREMENTS.md). Resume only on a new user instruction.

## Approved model-provider order

Foundry Kimi is the primary provider; the existing AWS Bedrock Kimi route is fallback. Proposed in-group account/project/deployments: sugan-desk-foundry, sugan-desk-project, sugan-desk-kimi-strong and an optional evaluated sugan-desk-kimi-cheap. Strong Foundry candidate FW-Kimi-K3.1-Pro remains conditional on actual subscription access/version/price/quota/API validation. Every Azure resource and service-generated dependency stays in suganeshwaran-hack26 with the sugan naming rule and only approved Azure-mandated identifier exceptions. This user decision changes documentation only; implementation remains stopped.

Both provider adapters, credentials, cost snapshots and ordered routes must be versioned. The gateway defaults to Foundry, uses bounded Bedrock fallback only for safely classified failures, and never silently replays an ambiguous stream or effect. Verify the VM's scoped Foundry inference access and renewable Bedrock credentials; local access is not cloud readiness. Final chaos evidence must show actual Foundry failure, actual Bedrock recovery and safe return to the primary. The cumulative USD100 Kimi validation ledger covers both providers; Azure infrastructure cost is separate.

## Fixed decisions

- Azure project resources stay exclusively in subscription `c13edc96-9b36-40ad-b0f3-6111336ca4bd`, group `suganeshwaran-hack26`, verified empty in East US. All names we control begin `sugan`; only Azure-mandated GUID/fixed identifiers have the user's explicit naming exception. No other resource group, including auto-created managed infrastructure groups, is permitted.
- Preserve Python Desk, the eight slash commands, Kimi-only inference, C14 host capabilities/privacy and C11 durable approvals/idempotency. Reuse existing modules; do not rebuild completed challenges or unpause the C3 verifier.
- Implement a stateless Starlette SSE/API service, independently restartable workers, a protected model gateway, tenant-scoped MCP and durable PostgreSQL state. Redis provides cache/rate/fanout acceleration; PostgreSQL remains authority for jobs, ownership, reservations and effects. Local Docker PostgreSQL/Redis tests precede any cloud provisioning.
- Shared identity/provider/config/telemetry modules remain at src root. Service code lives in src/production. Use exact NUMERIC/Decimal monetary contracts and closed schemas. Existing LangGraph workflows remain code-owned and persist through a production state adapter; models do not receive write tools.
- Azure hosting now uses a modest Linux VM with isolated Compose services in the exact group. Proposed D4as_v5 has 4 vCPU / 16 GiB, with D4s_v5 fallback; regional/family quota is sufficient. Base retail estimate about USD159.13/month before extras/model usage. User clarified no fixed Azure cap. Physical capacity/image, identity, credentials and load remain readiness gates; current instruction is planning only.

## Build sequence and reviewable deliverables

1. Identity/state contracts: validated issuer/audience/expiry, server-side user-to-tenant membership, permission scopes; tenant-owned sessions/documents/vectors/memory/jobs/approvals/events/usage. PostgreSQL migrations, explicit RLS/ownership protections, connection-pool tenant reset and immutable effect keys. Redis keys/cache include tenant/user/policy/version.
2. Gateway: one internal endpoint, Foundry Kimi primary with AWS Bedrock Kimi fallback, approved Kimi route/model allowlist, small/strong task profiles, bounded admission/retry/fallback, cancellation/stream state, exact usage ledger, per-user/tenant budgets and rate limits, safe tenant-scoped cache, central guardrails. Independent-provider resilience is claimed only if distinct approved Kimi-serving providers are actually available; two aliases of one endpoint are not independent providers.
3. Durable jobs/workers: submit/job ID/events/result, transactional outbox or equivalent queue handoff, leases/heartbeats, at-least-once delivery, restart/reclaim, stable idempotency keys and bounded retries. Long work continues after HTTP disconnect. Approval webhook verifies actor/tenant/run/request and persists a C11 decision before resume.
4. API and MCP: authenticated chat SSE, persisted event IDs and reconnection, truthful draft/final states, jobs/status/events/results/approvals, tenant isolation through every tool/MCP call. Multiple read-scoped MCP instances behind a balanced endpoint. Session workspace sandbox and explicit egress/resource limits; no untrusted reader gets writer credentials or arbitrary execution.
5. Release/observability: versioned prompts/config/images, required offline and bounded Kimi evals, canary/shadow, one-step safe rollback, p50/p95 admission/model-token/job latency, success/tool/provider errors, cost/task/user/tenant, queue age and unknown usage alerts. Controlled online sampling and feedback-to-reviewed-dataset workflow.
6. Acceptance: real PostgreSQL/Redis, actual API/SSE and two tenants; load50sessions, kill one route/provider and one worker, recover a durable job without duplicate effects, prove tenant A cannot fetch B documents/vectors/memory/jobs/traces/approvals. Run actual Kimi endpoint tests separately from scripted load and preserve failures/recover only unfinished cases.
7. Azure packaging: immutable containers, exact resource-group/name guards, resource-group-scoped infrastructure, known identity/secret prerequisites, one-command gated deploy, architecture/runbook and rollback. Run azure-validate before azure-deploy. Verify the concrete VM costs and remaining identity/capacity prerequisites before any cloud provisioning; the latest instruction is planning only.
8. Reconcile actual evidence in challenge15.md/NOTES, configured validator, affected regressions, dependency/compile/diff/secret checks; commit/push tested ch15 branch/tag and verify remote CI. Do not declare cloud production acceptance from local-only tests.

## Predeclared acceptance targets

-50 authenticated simultaneous local HTTP sessions: API admission/event p95 <=2s, no cross-tenant leakage, >=99% successful completed scripted requests. Report first actual provider token latency separately; do not count admission/heartbeat events as model tokens.
- Provider-backed50-session run: gateway admission p95 <=2s, successful final response >=98%, first provider token p95 <=120s under the documented Kimi quota/admission profile. Report queue delay, tokens/cost and any provider rejections; these are test targets, not a production SLA.
- Foundry primary route disabled before first token: all tested requests recover through actual Bedrock Kimi within bounded dispatch/retry limits with no user-visible failure; demonstrate recovery to Foundry and attributed usage. Mid-stream uncertainty is explicitly marked; no silent replay of effects or false successful turn.
- Worker killed after durable checkpoint: same job resumes within 90s, reaches final state, and effect/notice IDs remain once-only. Controlled long-job duration is stated; no fictional20-minute run.
- Tenant A denied access to all B-owned data, including after pooled connection reuse, cache hits, vector retrieval and webhook replay.
- Bad prompt/release rejected before deploy; prior known-good prompt/config restored in one command without weakening immutable host authorization.
- All generated project resource IDs match the allowed group and names match sugan or an explicit Azure-mandated identifier exception. No subscription-wide mutation/provider registration or other-group deployment is automatic.

## Budget/evidence discipline

Known C11–14 reported test spend USD11.41526364 plus USD1.1227315 held for known quota denials. Keep the existing global provider ledger; do not reset it with a new checkout. Kimi-only live cases receive explicit finite request/token/cost/time caps within the standing USD100 total. Offline/local tests are labelled. Azure infrastructure has no fixed cap per the user clarification and is separate from Kimi testing. Current VM estimates/open requirements are in the canonical plan; no deployment success is inferred.

The chosen thin gateway also satisfies the custom-gateway Stretch; the scoped approvals/traces/budgets admin UI follows core acceptance. Required C15 gates include actual two-host application scale-out and independently operated Kimi-provider failover; see the coverage audit in the Azure plan. The full requirement-to-evidence matrix remains in the linked Azure plan; this plan defines code/test order without duplicating transcripts.
