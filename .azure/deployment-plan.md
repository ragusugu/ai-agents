# Desk — Challenge 15 Azure VM deployment plan

Status: Plan and requirements only. Not implemented, validated or deployed.
Updated: 2026-12-03. Branch: ch15.

The user selected a modest Azure VM with no fixed infrastructure spending cap, then explicitly instructed: create the deployment plan and requirements first; do not implement anything. This supersedes the earlier instruction to continue C15 coding. Existing C15 foundation files remain unchanged. This task generates documentation only, with no infrastructure/application code or Azure resources.

## Fixed scope

- Subscription: agentic ai apps demo 2, c13edc96-9b36-40ad-b0f3-6111336ca4bd; tenant 2b127c7d-1a0b-4e98-8e9e-d333a2c78ba7.
- Only resource group suganeshwaran-hack26; East US. Previously verified empty; refresh only that group's inventory before eventual execution. No other resource group may be inspected or changed during deployment, including automatically created infrastructure groups.
- All controlled resource, container, volume, deployment and release names begin sugan. Only Azure-mandated GUID/fixed child identifiers have the user's approved exception. The group boundary has no exception.
- Preserve Python Desk, eight chat slash commands, C11 durable approvals and C14 enforced security. Do not repeat completed C11–14 work or unpause the C3 verifier.
- Proposed host: one Ubuntu 24.04 LTS x86-64 VM with Docker Engine/Compose and separate service containers. This replaces the earlier App Service/Container Apps preference. No Kubernetes or managed database/cache is required initially.
- Kimi only, remotely hosted; no GPU needed. Existing cumulative USD100 Kimi testing authorization remains separate from Azure infrastructure. No fixed infrastructure cap, but use modest pay-as-you-go resources, bounded logs/storage/concurrency, no reserved commitment or automatic large scale-out.

## Approved provider direction — planning decision

User decision, 2026-12-03: **Foundry Kimi is primary; AWS Bedrock Kimi is fallback**. This authorizes a planning update only, not application/infrastructure changes or model deployment. All remaining C15 Build, Done When and Stretch gates stay in scope.

| Profile / route | Planned selection | Readiness |
|---|---|---|
| Primary strong route | Foundry-hosted Kimi; candidate FW-Kimi-K3.1-Pro via pay-per-token deployment sugan-desk-kimi-strong | Catalog listing checked; subscription entitlement, deployment access, exact version, price, quota and adapter compatibility still require validation |
| Fallback strong route | Existing configured AWS Bedrock Kimi route, candidate us.moonshotai.kimi-k3.1 | Existing local route evidence does not establish renewable VM credentials or future quota |
| Cheaper classify/extract profile | Foundry Kimi candidate, selected only after price/quality/API checks; matching approved Bedrock Kimi fallback | No cheap-model quality/access claim. Direct Kimi-K2.5 is a Preview candidate; retired FW variants are excluded |

The future gateway defaults to Foundry for eligible calls. Bedrock is an explicit fallback, not the default primary. Persist the ordered route list, model/deployment versions, prompt/config hashes and per-provider prices in the immutable release manifest. Never infer independent-provider failover from two deployments on Foundry alone.

### Foundry resource and access requirements

Plan an AIServices account sugan-desk-foundry, project sugan-desk-project and model deployment sugan-desk-kimi-strong in suganeshwaran-hack26. An optional evaluated cheap deployment uses sugan-desk-kimi-cheap. Retain the sugan prefix on every controlled child/resource name and only the previously approved Azure-mandated identifier exceptions. Check all what-if IDs, including any service-generated project dependencies, against the exact allowed group. Do not use a starter template that creates another group. No Foundry hosted agent, GPU VM, managed GPU endpoint or extra infrastructure group is required for the chosen VM-plus-model-endpoint approach.

Prefer VM managed-identity authentication with the least-privilege documented inference role scoped to the Foundry account/project after verifying that the selected Kimi offering supports it. If that offering requires a key, keep it in Key Vault and deliver it only to the gateway. Reader/MCP/session containers receive no provider credentials. Verify Microsoft.CognitiveServices registration and relevant Foundry/partner entitlement or terms before execution; no automatic registration/Marketplace acceptance. East US is the planned account region, subject to supported model deployment availability. A Global Standard model can process outside the account region; review processing geography, privacy and residency before selecting that SKU.

Bedrock fallback reuses the existing approved account/region and needs renewable, least-privilege VM credentials available only to the gateway. This plan creates no AWS IAM role/trust/resource; any external identity changes require separate authorization. Azure project resources remain exclusively in the allowed group.

### Routing, resilience and accounting contract

- One gateway endpoint normalizes Foundry and Bedrock messages, tool calls/results, streaming deltas, finish reasons, usage and errors. Version and test both adapters; identical business authorization applies on both routes.
- Allow bounded fallback only for verified safe pre-output failures or documented service rejection. Initial proposed cap: at most two actual provider dispatches per logical request, one Foundry primary and one Bedrock fallback, with SDK retries disabled/explicitly accounted. Rate admission, deadlines and provider-specific reservations apply before each dispatch.
- Once content has streamed, or the provider outcome/usage is ambiguous, mark the interrupted draft and hold the reservation; do not silently restart generation or replay a tool effect. Preserve stable request/job/effect keys across route changes.
- Add a circuit breaker and health probe so a known unavailable Foundry route does not delay every request. Bound and record probes, recovery and fallback events; route changes cannot bypass tenant/user budgets or guardrails.
- Attribute every attempt by tenant, user, request/job, serving provider, deployment/model and release. Distinguish settled token-cost estimates, held/unknown reservations, quota rejections and cache hits. Foundry model usage is additional to VM infrastructure charges; combined live Kimi validation uses the standing cumulative USD100 test ledger across both providers. Verify each provider's current prices/cache counters rather than applying Bedrock prices to Foundry.
- Tenant/user/policy/prompt/model/release must be part of cache identity; provider-specific usage cannot be reused as newly billed tokens on cache replay. Bounded retry/fallback does not authorize duplicate refund/notice effects.

## VM sizing, quota and cost

Primary proposal: Standard_D4as_v5,4 vCPU / 16 GiB RAM. Fallback: Standard_D4s_v5, same CPU/memory. Neither has a local temporary disk. Persist data on managed disks. Published specifications checked in Microsoft Learn on 2026-12-03. This size is a starting hypothesis;50-session performance must be measured before acceptance.

Read-only East US CLI quota evidence:

| Quota | Current / limit | Available | Needed |
|---|---|---|---|
| Regional vCPUs | 2 / 50 | 48 | 4 |
| standardDASv5Family | 0 / 50 | 50 | 4 for D4as_v5 |
| standardDSv5Family | 0 / 50 | 50 | 4 for D4s_v5 |

Both candidate quotas are sufficient. The completed East US SKU query returned both exact sizes with4 vCPUs / 16 GiB and empty restrictions arrays. Quota and an unrestricted SKU do not reserve physical capacity. Recheck size/image/zone/capacity and provider registration immediately before execution. Never automatically register providers, increase quota or switch region/group.

Microsoft Retail Prices API checked 2026-12-03, East US, USD, Linux non-Spot consumption. Excluded Windows, Cloud Services, Spot/Low Priority and shared-disk mount meters. Compute/IP month assumes 730 hours.

| Component | Choice | Retail rate | Monthly estimate |
|---|---|---|---|
| VM | D4as_v5 | USD0.172/hour | USD125.56 |
| OS disk | Premium SSD P6 LRS64GiB | USD10.207/month | USD10.21 |
| Data disk | Premium SSD P10 LRS128GiB | USD19.71/month | USD19.71 |
| Public IPv4 | Standard static | USD0.005/hour | USD3.65 |
| Base total | Compute, disks and IP | Unrounded USD159.127 | About USD159.13 |
| Fallback | D4s_v5 at USD0.192/hour | USD140.16 compute/month | About USD173.73 base |

Backup storage, Key Vault operations, monitoring, outbound traffic and any optional registry cost extra. A provisional USD20–45/month allowance gives roughly USD180–205/month before Kimi, tax and discounts; this is an assumption, not a quoted price or spending cap. Finalize extra meters/retention before deployment. No free credits assumed. The secondary scaling-test VM is excluded from this single-host subtotal. Using the same D4as_v5 adds USD0.172/hour compute while allocated, plus its own OS disk and any network charges; two concurrent hosts need 8 vCPUs, within the observed regional/family quota. Its exact runtime and total cost must be reported separately. No shared-disk mount charge assumed. Deallocation stops compute charges; disks, stored backups and allocated IP can still be billed.

## Resource requirements

Resource-group-scoped Bicep is the planned recipe. Every resource ID must remain under the exact subscription/group above. All future commands explicitly pass that group; no subscription-scope deployment/grant. Check ownership before reusing any resource.

| Resource | Proposed name | Requirement |
|---|---|---|
| VM | sugan-desk-vm | Ubuntu, SSH key only; Trusted Launch where supported |
| OS/data disks | sugan-desk-os / sugan-desk-data | 64/128GiB Premium LRS; encrypted, persistent |
| VNet/subnet | sugan-desk-vnet / sugan-desk-app | Private service network; no address overlap |
| NSG | sugan-desk-nsg | HTTPS; restricted SSH; no public DB/cache ports |
| NIC/public IP | sugan-desk-nic / sugan-desk-ip | Standard static IP and sugan DNS label |
| Managed identity | sugan-desk-identity | Scoped secret-reader and backup-container roles |
| Key Vault | sugandeskvault<unique-suffix> | Separate per-service secrets; rotation/soft delete |
| Foundry account / project | sugan-desk-foundry / sugan-desk-project | Kimi primary endpoint; dependencies remain in this same group |
| Foundry model deployments | sugan-desk-kimi-strong / optional sugan-desk-kimi-cheap | Versioned evaluated Kimi routes; no GPU hosting on Desk VM |
| Backup account | sugandeskbackup<unique-suffix> | Private authenticated blobs, retention/lifecycle |
| Log workspace | sugan-desk-monitor | Redacted metadata; capped ingestion/retention |
| Alerts/action group | sugan-desk-<purpose> | Operator destination required |
| Optional private registry | sugandeskregistry<unique-suffix> | Only if approved GHCR artifacts cannot suffice |
| Scaling-proof VM / NIC / OS disk | sugan-desk-scale-vm / sugan-desk-scale-nic / sugan-desk-scale-os | Private second host for required cross-host application scale-out test |
| Role assignments | Azure-required GUID | Resource/container-scoped, never subscription-wide |

Unique-name/image/provider/permission/network/disk checks remain preflight requirements; suffixes may vary but retain sugan. No Azure resources have been created.

## Service architecture

```mermaid
flowchart TB
  U[Authenticated Desk clients] --> TLS[HTTPS reverse proxy]
  subgraph VM[sugan-desk-vm - single host]
    TLS --> API[Stateless API replicas - SSE and jobs]
    API --> PG[(Postgres17 + pgvector - authority and queue)]
    API --> R[(Redis - bounded cache and fanout)]
    PG --> W[Independent worker replicas]
    W --> S[Isolated session sandbox]
    API --> G[Kimi gateway - budgets and ledger]
    W --> G
    W --> LB[Internal MCP load balancer]
    LB --> M1[Read-only MCP1]
    LB --> M2[Read-only MCP2]
    M1 --> PG
    M2 --> PG
    PG --> D[Persistent managed data disk]
  end
  G --> F[Primary - Azure Foundry Kimi]
  G -. bounded safe fallback .-> B[Fallback - AWS Bedrock Kimi]
  VM --> O[Redacted metrics and logs]
  D --> BK[Encrypted backups and WAL in Blob Storage]
```

Initial proposal: TLS proxy, two API replicas, two workers, one gateway, two balanced read-only MCP replicas, PostgreSQL/pgvector and Redis. Health/readiness/restart policies and CPU/memory/connection limits are mandatory; preserve at least 2 GiB host headroom. Tune replica/provider concurrency using measured memory and load.

Postgres owns users/membership, tenant documents/vectors/memory, jobs/queue/checkpoints/approvals/effects, exact NUMERIC spend and release state. Redis is acceleration, never job/billing authority. Put persistent database/WAL/artifacts on the managed data mount; verify mount UUID before startup and fail closed if missing. Never silently initialize a replacement database.

One VM has no host/zone failover. Process replication and provider/worker restart tests do not prove VM high availability. C15 horizontal-scaling acceptance also requires a second private VM, sugan-desk-scale-vm, with sugan-prefixed NIC/OS disk/identity in the same group. Run additional stateless API, worker and MCP replicas there behind the primary proxy, sharing Postgres/Redis over a restricted private network with authenticated encrypted connections. Keep the primary database/cache service single-host for this first release; this proves application scale-out, not database or host high availability. Verify cross-host queue claims, caller identity, load distribution, worker replacement and once-only effects. Same-host Compose counts alone cannot pass this gate. The secondary host is a planned test/scaling profile, not an automatically provisioned permanent fleet; no cleanup/deletion is performed by this plan.

## Network, identity and guardrails

- Publish only the TLS reverse proxy. Private Compose networks isolate database, Redis, MCP, gateway and metrics. Validate Docker port publishing against NSG/host firewall. No Docker socket access in API/model/MCP/session containers.
- Use a sugan-prefixed Azure public-IP DNS label and validated HTTPS hostname; custom domain optional. Verify ACME issuance/renewal and expiry alerts. HTTP80 serves only ACME/redirect;443 serves authenticated traffic. Do not modify a DNS zone outside the allowed group. Disable SSE buffering, set backpressure/idle limits and distinguish admission from actual provider deltas.
- SSH requires a dedicated public key and an operator IP/CIDR allowlist; no password or world-open SSH. Configure updates, host firewall and audit metadata. Agent tools cannot run arbitrary host commands.
- Use an existing Entra application: verified tenant issuer/JWKS, API audience and client flow. Production rejects local shared-key fixtures. Server-owned membership/scopes determine permissions, propagated through API, workers, tools, gateway and MCP. No tenant-wide registration/consent is automatic.
- Separate non-superuser API/worker/gateway/MCP database roles, no BYPASSRLS, FORCE RLS, transaction-local tenant context and user-owned sessions. Verify pooled connection reset and adversarial cross-tenant access.
- Reader models get no writer credentials. Preserve C14 provenance/delimiters, injection/PII checks, recipient/domain allowlists, code-validated order/refund account and C11 durable human approval. Payment/email effects remain mock receipts/drafts unless separately authorized.
- Per-session sandbox: separate workspace/principal; CPU/memory/time/step/token/spend/storage/network limits; read-only code and dropped capabilities; no host paths or secrets. A narrow trusted supervisor may create sandboxes; never accept model-supplied Docker options or expose its socket.
- Secrets in Key Vault, with resource-scoped managed identity and per-component restricted runtime files/references. Never put secrets in cloud-init, command lines, images, prompts, traces or committed env files. Signing keys are absent from reader, gateway and MCP containers.
- Renewable AWS Bedrock credentials on Azure remain an explicit prerequisite. Azure managed identity alone cannot invoke Bedrock. Use an approved short-lived trust/broker flow; do not copy the developer's .aws directory. Any new AWS role/trust or tenant-wide identity change requires separate authorization outside this group-scoped plan.
- Independent-provider failover requires both the primary Foundry Kimi route and fallback AWS Bedrock Kimi route, with verified model/API compatibility, separate credentials, prices and quotas. Aliases/regions of the same provider do not establish independent-provider resilience. This is a mandatory completion gate: if unavailable, report C15 as incomplete rather than passing a fixture/alias test. Never substitute a non-Kimi model.
- Pin and review MCP server/dependency/image versions and descriptions. Redact central logs/traces and scan persisted output for synthetic PII before release.

## Backup, monitoring and on-call requirements

Archive PostgreSQL WAL and encrypted base backups to authenticated Blob Storage in the allowed group. Proposed RPO<=15min and RTO<=60min must be demonstrated by a timed restore to a separate test database/container. Retain7daily and4weekly recovery points, subject to measured size/cost. Preserve encryption-key recovery references separately; never place plaintext recovery keys in the export. Configure storage to allow the chosen subnet/service endpoint and managed identity, with no anonymous access; verify service support rather than opening unrestricted access silently.

Dashboards: p50/p95 API admission, first actual model token and job latency separately; cost/task/user/tenant, success/tool/provider error rates, queue age/depth, held usage, disk, backup and certificate age. Configure bounded redacted logs/retention and alerts to an authorized destination. Suggested initial alerts: error rate>1% over5min, oldest runnable job>60s, disk>80%, missing backup>24h, certificate<14days and any unresolved usage hold. Tune against actual traffic before promotion. No external alert is sent during planning.

Runbook covers provider outage/rate limit, stale worker lease, approval pause, Redis loss, Postgres restart, full disk, expired credentials/certificate, tenant denial, cost anomaly, backup restore and release rollback. Document single-VM recovery separately from process restart.

## Future implementation and deployment sequence

Every step below is planned, not executed. Stop after delivering this plan and requirements until the user authorizes implementation.

1. Resolve the requirements checklist: exact group inventory/ownership, SKU restrictions/capacity and image; registered providers and scoped rights; SSH key/IP, Entra identity, renewable Kimi credentials/independent fallback; immutable artifacts, HTTPS and priced retention. No automatic subscription registration or external identity mutation.
2. Resume the existing ch15 foundation only on a new instruction. Complete gateway, durable workflow adapter, authenticated SSE/jobs/approval APIs and tenant MCP using C11/C14 components. Preserve existing tests/evidence and do not replay completed paid evaluations.
3. Prepare future artifacts: infra/vm/main.bicep plus group parameters, digest-pinned images, Compose topology and host bootstrap, migrations, immutable prompt/config manifest, gated deploy/rollback commands, architecture and runbook. These files do not exist merely because the plan names them.
4. Validate locally with real Postgres/Redis, scoped authentication, tenant isolation, concurrent exact budgets, stream cancellation/cache/idempotency, approval replay, worker fencing and MCP least privilege. Run affected regressions and configured validator. Live Kimi work uses finite request/token/time/cost bounds and the existing USD100 global ledger.
5. CI requires fresh dependencies, benign/security evals, trace PII scan, valid release/config and pinned artifacts. A deliberately bad prompt/config must fail. Bind evidence to exact release SHA. Private user feedback enters a reviewed dataset only with scoped retention/consent.
6. Run azure-validate on completed artifacts and a resource-group-scoped what-if. Reject different-group IDs, unprefixed controlled names, unexpected deletion/replacement, subscription-wide grants and unapproved public ports. Only actual successful checks establish readiness.
7. Use azure-deploy for provisioning and release. The future one-command deploy verifies required CI success and immutable release SHA before any cloud effect. Create approved network/disk/identity/VM resources, verify data mount, supply secret references, migrate compatibly, start services and verify HTTPS. Never format an existing data disk or reinitialize Postgres on redeploy.
8. Canary using a separate release container set or identified small traffic sample, then promote a versioned pointer only after latency/error/safety/quality/isolation gates. Evaluate cheap/strong Kimi routing rather than assuming quality.
9. One-command rollback restores the previous known-good image/prompt/config manifest and proxy route. Use backward-compatible migrations; irreversible schema changes need a separate recovery procedure. Prompt rollback cannot weaken host authorization. Worker cutover retains checkpoint/effect keys and lease fencing.
10. Record actual demos/results in challenge15.md, NOTES.md and PROGRESS_LOG.md. Only after acceptance commit/push tested ch15 code/tag and verify remote CI. Planning does not complete any Build/Done item.

## Acceptance targets and evidence

- Preserve existing predeclared targets:50 authenticated concurrent local HTTP sessions, admission/event p95<=2s and>=99% successful scripted completions. Actual Kimi 50-session run:>=98% final success and first actual model token p95<=120s. Report queue delay separately; admission/heartbeat events are not tokens. Measure CPU, peak memory, OOMs, DB connections and backlog to validate the VM size.
- Disable the actual primary Foundry Kimi route before first token; prove bounded recovery through the actual AWS Bedrock Kimi fallback with no user-visible errors. Verify route/usage evidence, circuit-breaker behavior and safe return to Foundry after recovery. Mark ambiguous mid-stream outcomes and hold unknown spend; no blind effect replay.
- Submit a long job and disconnect HTTP. Kill worker after checkpoint, replace it and complete the same job within 90s recovery with one receipt per effect. Include an actual 20-minute audit/job demonstration; shorter fixture checks are labelled.
- Actual HTTP/MCP negative tests: tenantA cannot retrieveB documents/vectors/memory/sessions/jobs/approvals/events/traces/cache. Test guessed IDs, pool reuse, webhook replay and revoked membership.
- Produce exact dated per-tenant/user/provider/model cost reports; distinguish settled token-cost estimates, holds, cache hits and known rejections. No invented last-week attribution.
- Prove C14 guardrails and PII-free stored traces, online eval sampling and reviewed feedback promotion. Demonstrate rejected bad release, successful canary, one-command deployment and one-command rollback.
- Restore a backup against RPO/RTO targets; restart the VM with data intact; verify TLS renewal and authorized alert delivery. Document remaining single-host availability limits.

## Open requirements and current status

Detailed checklist: [AZURE_VM_REQUIREMENTS.md](../challenges/challenge15/AZURE_VM_REQUIREMENTS.md). Physical capacity/image/zone readiness, identity/app details, SSH key/IP, Foundry Kimi deployment/entitlement/quota and scoped inference access, renewable Bedrock fallback credentials, scoped secret/RBAC rights, artifact access, TLS and measured backup/monitoring costs remain future execution gates. No code or Azure resources are generated by this documentation task. Existing local C15 foundation is incomplete and preserved; C14 remains complete/published.

## Full Challenge 15 coverage matrix


| Requirement | Planned implementation and evidence |
|---|---|
| SSE chat | Authenticated streaming endpoint; actual provider deltas, cancellation/backpressure, draft/final validation; measure admission and first-model-token latency separately |
| Background jobs | Submit returns durable job ID; owner-scoped events/result APIs; idempotent enqueue, resumable checkpoints, leases and bounded retry; no long work bound to an HTTP connection |
| Approval webhooks | Verify authenticated approver, tenant/run/request binding and replay protection; persist C11 decision before resume; receipt before notice |
| Stateless API, workers and queue | Independently scaled API/worker/gateway/MCP services; durable queue plus Postgres authority and Redis-compatible cache/events; session sandbox with CPU/time/network/storage limits |
| Postgres/Redis state | Tenant-keyed durable jobs/history/effects/usage in Postgres; Redis for bounded cache/rates/fanout, never the sole authority for billing or irreversible effects; backup/migration/recovery checks |
| MCP load balancer/horizontal scale | Multiple pinned read-scoped MCP instances behind a stable balanced endpoint; required two-host API/worker/MCP scale-out proof, shared private state, propagated identity/deadlines, separate writer capability and cross-instance idempotency |
| Users/tenants and permissions | Validate issuer/audience/signature/expiry; derive principal server-side; tenant ownership and permission checks at API, workers, tools and MCP; no trusted tenant ID from model arguments |
| Tenant vectors and memory | Separate tenant namespaces/storage permissions and mandatory owner predicates; adversarial A-to-B document, vector, memory, job, trace and approval tests |
| Gateway across model providers | One protected endpoint defaulting to Foundry Kimi with AWS Bedrock Kimi fallback, an explicit Kimi-only route allowlist, bounded retries/fallback, streaming/unknown-outcome handling, rate/admission control, per-user/tenant budgets, attributed usage, scoped cache and central redacted logging/guardrails |
| Cheap/strong model routing | Evaluate smaller/cheaper Kimi for classification/extraction and stronger Kimi for planning; verify available model IDs/prices/access first. Kimi-only is mandatory; same-vendor routes are never called independent-provider resilience |
| Provider failover | Require verified Foundry Kimi primary and independently served AWS Bedrock Kimi fallback. Validate credentials, adapters, prices and quotas; disable Foundry before first token and verify real Bedrock recovery with no user-visible error. Missing independent access blocks full C15 completion; never replay ambiguous effects |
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
| Stretch: custom gateway | Chosen gateway approach: complete the existing thin-gateway foundation with routing, bounded fallback/retry, per-user/tenant budgets and exact usage ledger; satisfy all core streaming/cache/logging/guardrail contracts and publish contract/eval evidence |
| Stretch: admin UI | Planned after core acceptance: authenticated admin page for scoped approvals, redacted traces and budgets; decisions use the same C11 approval API and authorization/audit trail; no raw secrets or wider tenant access |



## Coverage audit against the supplied C15 challenge — 2026-12-03

Every Build item, all six Done When conditions and both Stretch items have a concrete planned deliverable and evidence gate. None is marked implemented by this audit. Cross-host application scale-out and independently operated Kimi providers are mandatory gates, not deferred claims.

Gateway decision: complete the existing thin gateway as the custom-gateway Stretch implementation while satisfying the core gateway contract. Use one protected endpoint for both Kimi-serving providers, small/strong profiles, routing, bounded retries/fallback, rates, per-user/tenant budgets, exact ledger, tenant-scoped caching and redacted logging/guardrails. Kimi 2.5 for classification/extraction and Kimi 3.1 for planning are candidates, subject to verified route/model availability and compatibility. The selected direction is Foundry Kimi primary and AWS Bedrock Kimi fallback. Verify both routes independently; a catalog/model choice is not a deployment/access claim.

Routing quality gate: reuse the established C13/C14 task definitions and saved evidence where applicable. Test changed service/routing cases with the same labels and scoring; predeclare overall pass rate at least90%, degradation no greater than3 percentage points against the matched strong-model baseline, and zero critical privacy/unauthorized-effect failures. Report sample size, baseline, failures and actual model/route configuration. Run the second small/strong route comparison only where needed; do not repeat unchanged paid cases without a reason. No routing-quality result is asserted at planning time.

Release gate: the load/chaos checks must run against deployed HTTPS endpoints as well as focused local checks. Synthetic tenant/user tokens, request mix and per-route quota/concurrency are documented before testing. Final provider outage test disables the actual Foundry primary route and proves actual Bedrock fallback, while controlled fixtures remain separately labelled. An actual worker process is killed, not merely a function mocked to raise.

Admin UI Stretch: after core acceptance, add an authenticated page for pending approvals, redacted tenant-scoped traces and budget/usage views. Enforce operator scopes and replay-protected C11 decisions; record actor/tenant/job/request and audit every mutation. User feedback must reach a reviewed, versioned eval dataset without automatically copying private production content.

## Sources checked

- [Dasv5 specifications](https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/general-purpose/dasv5-series).
- [Dsv5 specifications](https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/general-purpose/dsv5-series).
- [VM/disks availability guidance](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-high-availability).
- [Microsoft Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices); public prices.azure.com queried for exact East US VM/disk/IP meters above.
- Read-only Azure CLI regional quota metadata on 2026-12-03. No other-group resource inventory was read during this planning update.

## Provider decision sources

- [Foundry Fireworks model catalog and lifecycle](https://learn.microsoft.com/en-us/azure/foundry/how-to/fireworks/fireworks-model-catalog): candidate FW-Kimi-K3.1-Pro listed GA; exact subscription availability remains a preflight check.
- [Foundry models sold by Azure](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure?pivots=azure-direct-others&view=foundry-classic): direct Kimi candidates and their capabilities/lifecycle differ from FW-prefixed offerings.
- 2026-12-03 read-only inventory of suganeshwaran-hack26 returned no CognitiveServices/MachineLearningServices resource; no existing Foundry deployment was assumed or created.
