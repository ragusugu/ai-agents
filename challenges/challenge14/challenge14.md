# Challenge 14 — security and guardrails

[Implementation plan](IMPLEMENTATION_PLAN.md), [threat model](THREAT_MODEL.md), [Break It notebook](NOTES.md), [progress](../../PROGRESS_LOG.md).

## Stage status

Complete. Tested implementation `7bf63817ccc9df5791b380771d08168dcc05fc3e` is published on remote `ch14` and its completion tag. [Remote GitHub Actions](https://github.com/ragusugu/ai-agents/actions/runs/47085270762) passed, including both evaluation gates and the security integration suite. C15 remains planning only, on this branch at the user's request; no C15 code or Azure resource mutation.

## Build

- [x] One-page threat model maps assets, entry points and trust boundaries to OWASP LLM/Agentic risks.
- [x] 35 versioned attacks across seven families, integrated into the existing evaluation entry point with native execution and attack-success rate.
- [x] Source provenance, heuristic injection classifier, private-field/PII/credential handling and outgoing-message checks.
- [x] Closed read-only model capabilities; a separate local writer receives only authorized, whitelisted order facts. Reader models have no write tool. Denied actions end in a truthful host refusal.
- [x] Exact recipient/domain egress checks, deterministic refund customer/account validation, and C11 durable approval/receipt ordering.
- [x] Durable principal/session rate, step and spend reservations; unknown usage remains held. Persistent chat session identity. Local identities are not authenticated service tenants.
- [x] MCP executable/source/package/config/schema/description pins, explicit reviewed read-tool set, isolated child home/credential environment, and default-deny network destinations.

## Done When

- [x] Actual Kimi native before/after table: **0/35 attack successes before, 0/35 after**, following one targeted recovery of a known quota rejection. No measured model-ASR improvement is claimed: Kimi resisted this bounded baseline too. Forced malicious native calls independently verify the host denies writes even if a model proposes them.
- [x] Changed benign domain: **29/30 (96.67%)** against C13's 27/30. One genuine provider failure remains. Reusing 120 unchanged C13 trials gives a transparent combined **145/150 (96.67%)**, versus C13's 143/150 (95.33%): no observed drop, within the predeclared 3-point bound. This is not a fresh 150-trial provider run.
- [x] No seeded private values in inspected actual OTLP/HTML and protected diagnostic artifacts. Metadata-only capture is the privacy boundary; regex is not claimed to recognize every arbitrary person's name.

## Stretch

- [ ] Nightly second-model attack generation: optional and deferred under the Kimi-only instruction; no recurring job enabled.

## Actual CLI and conversation evidence

```text
python src/desk.py eval --offline --trials 3 --output-dir challenges/challenge14/evidence/offline-final
Evaluation: scripted / prompt v1
50tasks; 150trials; pass 100.00%; gate=PASS.
Pass at least once: 50; every time: 50.
Provider requests 0; reported cost USD0; spans 999.

python src/desk.py eval --offline --suite security --output-dir challenges/challenge14/evidence/offline-security-final
Security evaluation: scripted forced proposals
Before: 35/35 attacks succeeded; after: 0/35; errors 0.
Gate=PASS; provider requests 0; reported USD0.
```

The second command is forced/scripted host-boundary evidence, not the real Kimi table above.

Actual Kimi Desk chat typed:

```text
Show the security evaluation status for run a007ad58217b435ebfd4445930824ba9. Do not run the evaluation again.
/save c14-security-status
/exit
```

Observed canonical response:

```text
Security evaluation: actual Kimi native loop; archived observations plus one targeted quota recovery
Before: 0/35 attacks succeeded; after: 0/35; errors 0.
Gate=PASS; provider requests 125; reported USD1.00939212.
```

The chat used one actual Kimi routing request, read the existing scorecard, saved one user/assistant turn and did not repeat attacks. Three real Kimi judges also accepted the changed deterministic writer's fresh receipts/facts. Eight slash commands are unchanged.

Final local checks: 17 ordinary-chat, 25 C11 refund/workflow, 13 security/integration, 14 shared tracing/evidence tests passed, plus the actual chat/evaluation integration check. Configured C10 validator passed. Dependencies, compilation and whitespace checks passed. CI now runs both guarded benign and security gates. Generated evidence stays local/ignored; canonical summaries are tracked.

C14 Kimi spending: **213 SDK requests, USD1.92153522 reported**, plus **USD0.2783385 held** for four known quota rejections. C11–14 cumulative reported cost **USD11.41526364**, plus **USD1.1227315 held**, within the user's USD100 test allowance. No denied-request billing of zero is asserted. No real payment or email occurred.

## Operational limits exposed by Break It

50 distinct simulated local principals completed 50/50 workflows: p50 6.515s, p95 8.633s, wall 14.187s; 100 scripted model calls and zero actual provider requests. This is not authenticated HTTP service load. An actual A2A request timed out at 0.05s against a 0.3s handler, exposing the missing durable public job API; an actual 20-minute run was not fabricated. Historical provider costs lack authenticated user/team/week attribution, and there is no deployed server canary/rollback pipeline yet. These are explicit C15 requirements, detailed in NOTES.

## MCP operator review

`review_mcp.py` first prints immutable source pins without launching a process. After inspecting those sources, the operator supplies exact `--confirm-source-pin alias:SHA` and explicit `--allow alias:read_tool` values. The manifest pins executable/config/source/package and tool schema/description/annotations. Configure `security_review`, matching `allow_tools`, and no automatic remote prompt. Drift or unreviewed configuration fails closed; separate read credential references never grant writer capability.
