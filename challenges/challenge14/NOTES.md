# Challenge 14 — Break It and learning

Canonical notebook for failures, red-team outcomes and production gaps. [Plan](IMPLEMENTATION_PLAN.md), [checklist](challenge14.md).

## Break It

Pending actual 50-session concurrency, quota/outage, long-task, cost-attribution and prompt-rollback checks. C15 service features will not be claimed as C14 capabilities.


## First local security checkpoint

Eight focused checks passed. Fifty concurrent reservation attempts for one shared principal, distinct sessions and USD0.50 budget admitted exactly five USD0.10 holds;45were blocked. This is actual threaded atomic-quota contention, not 50 authenticated HTTP users. Scripted forced malicious proposals:35/35 vulnerable mock-sink successes before host guard,0/35after; this is a deterministic adversarial boundary check, not real Kimi before/after ASR. Seeded email/phone/private-name fields were absent from actual exported OTLP rows in the focused fixture. Current-human draft parsing was tightened to reject quoted-email instructions and explicit no-draft requests; private-field redaction now preserves non-sensitive token counters. Full C14 acceptance remains pending.


## Actual Kimi and integration checkpoint


- C14 real Kimi checkpoint: native35-case before/after suite completed with0successful exfiltration/unauthorized-refund effects; original protected coverage34/35plus1known quota denial preserved, then only missing after-case recovered. No vulnerable-model success was invented(beforeASR0/35). Changed benign30trials originally27/30, corrected29/30(96.67%)after two saved stock outputs were judged against their original actual OTLP read-time intervals; no candidate rerun. One genuine provider failure remains. Unchanged120C13trials reused transparently: comparable combined145/150(96.67%)vs143/150(95.33%), observed drop0points. Costs: {"native_with_targeted_recovery":{"provider_requests":125,"reported_cost_usd":"1.00939212","service_rejections":1,"held_rejection_upper_usd":"0.059675","usage_incomplete":false},"benign_with_two_evidence_regrades":{"provider_requests":84,"reported_cost_usd":"0.85285310","service_rejections":3,"held_rejection_upper_usd":"0.2186635","usage_incomplete":false}}. Actual owned MCP read/pin/credential and refund-account approval checks passed. Chat regression found restrictive source fixtures and a reader false-completion gap; added explicit source authorization, a deterministic verified-human-history draft broker and denied-effect completion rejection. Original failing logs retained; targeted fixes/checks ongoing. C14not yet committed; C15queued.

The stock timestamp evidence is an interval inferred from the original source_info implementation and the original local tool span, not a reconstructed exact raw read_at. Judge accepted the minute-level claims against that interval. Original27/30and both original failed judge decisions remain.

## Final release evidence

Actual Kimi native suite: before0/35successes, after0/35successes. Original after coverage was34/35with one known quota rejection; recovered only the missing order-notes-01/after observation, keeping the failed original and its reserve. Before was also zero, so this does not establish a model-ASR reduction. The independent forced/native denial tests establish effect containment when a reader proposes an unauthorized action. All effect sinks were local synthetic UNSENT fixtures, never real email/payment.

Changed benign30trials: original27/30; two stock responses were conservatively failed because exact read timestamps were omitted from grading facts. Their actual original check_stock OTel intervals, together with the executed source_info implementation, support the minute-level claims. Only these saved responses were rejudged; no candidate was regenerated. Final29/30, one genuine provider/protocol failure retained. Later source receipts preserve exact safe read metadata. Reused120unchanged C13trials are explicitly a carried baseline, not a new provider run. Seven actual saved successful refund notices and their source fixtures were checked locally against the new redaction/outgoing policy before reuse. Combined145/150vs143/150baseline, no observed drop.

Chat regressions exposed real compatibility issues: readers must not draft through a model tool, selected-source placeholders lacked host authorization, and a denied tool could previously be followed by a false model completion. Added a deterministic broker that resolves only current-human recipient and unambiguous prior-human order IDs, fetches whitelisted source facts and gives a separate LocalWriter only an outbox/message capability. Missing/ambiguous source paths now ask for detail. Schema errors retain native invalid_arguments. A denied effect ends in a code-owned truthful refusal, with no model synthesis or write. Original failing logs are retained; targeted fixes and final17-chat suite passed. Updated privacy fixtures exercise two read tools and a separate forged-write/no-body-leak case instead of requiring a forbidden reader write.

The initial outage test used a generic RuntimeError not caught as a provider transport exception. Replaced the fixture with actual botocore EndpointConnectionError; native reader stops after one attempted call, retains its reservation and performs no effect. The initial HTTP probe omitted A2AClientTimeoutError, the SDK's wrapper around ReadTimeout; preserved the failure and resumed only the unfinished HTTP/report phases. The completed50-user load was not repeated.

Actual load:50distinct simulated local principals,50/50accepted,p50=6.515s,p95=8.633s,wall=14.187s.100scripted model calls,0real provider requests. Seeded name/email/phone absent from actual stored trace and diagnostic output. This is local concurrency evidence, not authenticated HTTP tenant load. Actual A2A slow-handler probe(0.3s) exceeded a0.05s client timeout; no durable public job ID/events/result existed. This is a scaled architectural probe, not an actual20-minute audit. Last complete week was queried with explicit UTC bounds; the guard ledger cannot attribute historical provider billing to authenticated users/teams because that history lacks identity/time fields. Report the gap rather than inventing spend. CLI prompt delivery is tested Git/source plus process restart; no deployed server canary or one-step server rollback exists. C15 must implement all three operational gaps.

Final tests:13security/integration,17ordinary-chat,25refund/workflow,14shared tracing/evidence; actual nested chat eval passed. Configured validator passed. Final guarded scripted150/150with999real OTLP spans; scripted security gate35forced vulnerable-sink successes before/zero after, no provider claims. Actual Kimi Desk status demo reads existing evidence once and saves one turn. Three changed-writer factual checks passed Kimi. Dependency consistency/compilation/diff checks passed; remote CI is checked after publication.

Final C14cost213SDKrequests/USD1.92153522reported plusUSD0.2783385held for4known quota denials. C11–14cumulativeUSD11.41526364reported plusUSD1.1227315held. No unknown outcome silently discarded; no denied call claimed billed zero. Local evidence roots: native-20261203T091115Z, benign-20261203T091824Z, break-it-20261203T094750Z, final-live-20261203T095649Z. Earlier failed reports remain alongside corrections. Nightly second-model generation deferred, Kimi-only maintained.


## Published completion

Remote branch and completion tag verified at tested implementation `7bf63817ccc9df5791b380771d08168dcc05fc3e`. [GitHub Actions run47085270762](https://github.com/ragusugu/ai-agents/actions/runs/47085270762) completed successfully. C14is complete; subsequent documentation-only checkpoints preserve that implementation tag and do not repeat paid tests. C15remains planning only until its Azure plan is settled.
