# Challenge 8 — MCP

Updated 1 December 2026 (Asia/Calcutta). Intermediate to advanced; source estimate 1–2 days. Requirements: supplied challenge and [source-extracted.txt, page 11](../../documents/references/source-extracted.txt). Framework choice: official Python MCP SDK 2.3.0, existing C7 loop and Bedrock adapter. This record covers C8 only.

## Current outcome

**Implementation and required Build/Done When acceptance are complete, including the manual IDE/desktop check reported by the user on 1 December 2026 (Asia/Calcutta).** The manual result is user-reported, not independently captured. The user authorized implementation, dependency installation, local tests and docs after selecting the SDK, and subsequently authorized the C8 commit and push. The ground-rule completion checkpoint uses an unused `ch08` tag; exact Git results are verified and reported at delivery. This implementation task performed no paid inference or sending; the method used for the user's manual test was not supplied. The [implementation plan](IMPLEMENTATION_PLAN.md) records ownership and boundaries; [NOTES.md](NOTES.md) records actual Break It observations.

| Stage | Observed state |
| --- | --- |
| SDK/protocol compatibility | Python 3.13.15, MCP 2.3.0; direct modern stdio/HTTP calls and SDK client passed |
| Server tools, policy resources and prompt | Implemented; actual transport tests passed |
| HTTP auth and independent scopes | Invalid credentials rejected; direct read-token draft denied without effect |
| Config-driven MCP client / native loop | Implemented; unfamiliar tools, duplicate remote names and scripted dependent workflow passed |
| Third-party reference fetch | Actual public raw-HTML GET passed, configuration-only integration |
| Inspector | Real CLI discovery and tool execution passed on supported Node 24.22.3 |
| Real IDE/desktop client | Complete — user-reported manual check on 1 December 2026; client details/output not supplied or independently captured |
| Annotations / structured output / round robin | Local tests passed; shared durable draft receipt across two instances |

## Build

- [x] B1: `meridian-ops` exposes orders/catalog/stock, policy retrieval/calculation/local drafting, ten policy resources and `delay-apology`.
- [x] B2: Same capability implementation over stdio and Streamable HTTP, revision `2026-07-28`, self-contained modern calls without initialize/session IDs.
- [x] B3: HTTP bearer verification and independent read/write scope enforcement, including direct write denial.
- [x] B4: C8 agent discovers tools from server configuration; generic names/schema/result routing and resource/prompt adapters.
- [x] B5: Real pinned `mcp-server-fetch==2026.11.27`, added through configuration only.
- [x] B6: Inspector passed with captured evidence; manual IDE/desktop testing confirmed by the user on 1 December 2026, without an independent capture.

## Done When

- [x] D1: C8 MCP engine/client have no business schemas, named-business-tool branches or backend imports/fallback. Historical C7 compatibility is isolated in `agent_loop/legacy.py`; C6 remains separate. Source inspection and unknown-tool routing/native-loop tests passed.
- [x] D2: Same server works from Desk and a real off-the-shelf IDE/desktop client. Desk has captured evidence; completion of the remaining manual client check is user-reported on 1 December 2026. The prepared config alone is not the acceptance evidence.
- [x] D3: Unauthenticated HTTP is rejected; read-scoped token cannot call a write tool and denial has no outbox effect.

## Stretch

- [x] S1: Read-only/destructive/idempotent annotations and structured outputs with output schemas.
- [x] S2: Two instances behind an actual local round-robin HTTP proxy, shared data/key/audience/outbox, no sticky sessions. Consecutive drafts hit different instances and return the same receipt; second is reused, `sent=false`. [Result](evidence/round-robin.json).

## Actual compatibility and test commands

```powershell
.\.venv\Scripts\python.exe challenges/challenge8/protocol_spike.py
.\.venv\Scripts\python.exe challenges/challenge8/verify_local.py
.\.venv\Scripts\python.exe challenges/challenge8/test_mcp.py
```

Actual compatibility response:

```json
{"passed":true,"sdk":"2.3.0","protocol":"2026-07-28","transports":["stdio","streamable-http"],"actual_provider_requests":0}
```

[Wire evidence](evidence/protocol-spike.json). The capture contains a direct `tools/call` as the first message, HTTP 200, no `Mcp-Session-Id`, and the actual SDK-client echo result.

Latest focused result: **16 C8 tests passed in 85.312 seconds**; [final release log](evidence/tests-release-final.txt). The affected **50 C7 +56 C6** tests also passed in the [combined regression run](evidence/tests-20261201T110513Z/summary.json): **122 distinct tests across the recorded runs**. A [targeted unfamiliar-server/schema-guard rerun](evidence/test-schema-final.txt) passed after the last client schema check; it is not counted as another distinct test. Both model-client factories are blocked in the regression runner; C8 subprocesses execute local data/retrieval operations only. Dependency consistency and whitespace checks passed.

## Actual HTTP authorization observations

Typed command: `python challenges/challenge8/test_mcp.py` using the project interpreter above. The harness creates a random local signing key, temporary tokens/outbox and actual loopback HTTP servers; no tokens are pasted here.

| Request case | Actual response / effect |
| --- | --- |
| Missing, malformed, expired, wrong audience, wrong issuer, wrong signature | HTTP 401 in all six cases |
| Read token → direct `draft_email` | HTTP 200, JSON-RPC error -32000, `insufficient_scope`, required `meridian:write`; outbox unchanged |
| Write-only token → order read | `insufficient_scope`; read/write scopes are independent |
| Write-only token → local draft | Success, `sent=false` |
| Fresh read+write requests → identical draft | Same content hash/receipt, second `reused=true`, no preceding search/session memory |
| Expired request deadline / mismatched source snapshot → draft | Rejected before publication; outbox unchanged |
| Unknown policy citation / extra arguments / invalid filter range | Rejected |

[Auth matrix](evidence/auth-matrix.json). Policy resources/prompt retrieval, path rejection, schema annotations/outputs, exact `0.1 + 0.2 = 0.3` and `561000.00`, catalog decimal strings/default filters, fresh requests and hash changes have focused tests. Source/citation-format checks do not establish universal semantic accuracy.

## Actual dependent Desk conversation

```powershell
.\.venv\Scripts\python.exe challenges/challenge8/demo_local.py
```

The runner invokes the real Desk chat dispatcher with `--agent --mcp-config <generated local config> --agent-seconds 300`. It supplies **scripted native model streams**, including native reasoning/tool identity replay, and starts the actual server through SDK stdio. The longer deadline is explicit for this local test; the application default remains 120 seconds.

Actual typed inputs:

```text
For every Alder Packaging LLC active order delayed more than 5 days in the selected isolated synthetic fixture, inspect every item and stock snapshot and save one consolidated apology to the fixture recipient quoting a returned shipping policy. Label synthetic facts; do not send anything.
/save c8_dependent
/exit
```

Actual final text produced by the scripted stream and accepted by Desk:

```text
Saved one local synthetic apology for MS-10099 and MS-10179, covering all seven items and stock snapshots. Draft 7c8f826839c7d5dc03d8640416f46b6602b4861ac409b2d5ae80f532af90795d; sent=false. No historical restocking or new ETA is asserted. Policy: "Carrier estimates are not guaranteed arrival dates." [shipping.md#2]
```

Observed: **5 native model-interface steps, zero actual provider requests**, two qualifying orders, all seven items/stocks, actual cached local policy retrieval, one content-deduplicated local draft receipt, two saved conversation messages, **43 canonical file hashes unchanged**. [Report including actual draft body/source results](evidence/dependent-demo/report.json), [terminal conversation](evidence/dependent-demo/conversation.txt). The report's internal model-interface invocation counter includes mocked SDK calls; it is not a paid/provider count. No general live-model success is claimed.

## Actual third-party server and Inspector

```powershell
.\.venv\Scripts\python.exe challenges/challenge8/verify_local.py --fetch-only --external-fetch
```

Actual generic call: `fetch__fetch` with `{"url":"https://example.com","max_length":2000,"raw":true}`. Both Meridian and fetch negotiated `2026-07-28`; actual public content contained `Example Domain`. Meridian credentials were not supplied to fetch. [Captured call/result](evidence/tests-20261201T110916Z/fetch.json). The initial parsed-HTML attempt reached HTTP 200 but timed out while the reference server installed Readability dependencies on first use; the explicit raw-HTML retest passed without that parser branch. No application retry/fallback was added.

Inspector 2.17.0 is in `.desk/mcp-inspector/`. Actual Node used: the bundled **24.22.3** runtime, not global 22.22.2. Actual invocations used its executable and the Inspector launcher below, from the repository root:

```powershell
$NODE24 = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1130-1169-0_26.1130.1169.0_x64__3k8sg7r9htsxt\dependencies\node\bin\node.exe'
& $NODE24 .desk/mcp-inspector/node_modules/@modelcontextprotocol/inspector/clients/launcher/build/index.js --cli -e PYTHONPATH=src --method tools/list --cwd . .venv/Scripts/python.exe -m mcp_ops
& $NODE24 .desk/mcp-inspector/node_modules/@modelcontextprotocol/inspector/clients/launcher/build/index.js --cli -e PYTHONPATH=src --method tools/call --tool-name calculate --tool-arg 'expression=0.1 + 0.2' --cwd . .venv/Scripts/python.exe -m mcp_ops
```

The first returned the seven published tools; the second returned `isError=false` and structured data with `result="0.3"`, `amount_2dp_half_up="0.30"`. [Actual discovery](evidence/inspector-tools-verified.txt), [actual tool response](evidence/inspector-calculation.txt). An earlier CLI attempt omitted the child's `PYTHONPATH` and failed; it was corrected explicitly rather than reported as success.

## Local usage and manual client acceptance

These are supported entry points, not paid runs performed by this task:

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m mcp_ops
.\desk.cmd chat --agent --mcp-config challenges/challenge8/config/stdio.json
.\desk.cmd chat --agent --mcp-config challenges/challenge8/config/with-fetch.json
```

For local HTTP, `python -m mcp_ops.dev_auth` creates ignored one-hour development key/token files without printing values. Set `MERIDIAN_MCP_KEY_FILE` to the absolute `dev-key.txt` path and start `python -m mcp_ops --transport streamable-http`. In a separate terminal set `MERIDIAN_MCP_TOKEN` from the local `read-write.token` file and use `config/http.json`. This is a development token fixture; interactive OAuth and a hosted issuer are not implemented or claimed.

Earlier agent-observed preparation: VS Code **1.148.0** was installed, and the [sanitized example](config/vscode.example.json) was copied to the previously absent ignored `.vscode/mcp.json`. Both Windows interfaces failed to bind the observed `AI Agents - Visual Studio Code` window, even after refreshing inventory, with: `window id 263874 no longer belongs to Microsoft.VisualStudioCode; current owner is Microsoft.VisualStudioCode`. That attempt produced no independent IDE discovery/execution capture. This is historical evidence, not a current pending gate, and it does not identify the client used in the user's later manual test.

**User-reported manual acceptance — 1 December 2026 (Asia/Calcutta):** after the remaining off-the-shelf client check was identified, the user confirmed **“testing is done .”** This confirmation closes B6/D2's manual client gate. No client identity/version, transport, tool name, command output, negotiated revision or screenshot was supplied for that test; none is inferred or recorded as independently observed. The prior 122 automated tests and actual Inspector/fetch/round-robin evidence remain unchanged. This confirmation does not establish paid inference or provider-dependent recall results.

## Boundaries and completion

Historical C7 mode remains explicit when `--mcp-config` is absent; MCP failures never switch to it. Reset/exit close the MCP runtime, and only accepted canonical text exchanges are saved. The eight slash commands remain unchanged. Keys/tokens, server logs, generated evidence, drafts and sessions are ignored; no credentials/model settings/canonical data were changed by implementation. No new memory system, context compaction or paused semantic verifier was added.

**Required Build/Done When acceptance is complete**, with the manual client result explicitly attributed to the user. A scoped C8 commit/push and the documented completion tag are now authorized; verify branch/tag refs at delivery and never overwrite a tag or force-push. Provider-dependent model recall observations remain unrun and pending; the manual client confirmation does not change the scripted nature of the Break It measurements in [NOTES.md](NOTES.md). Creating `ch09` and starting C9 are separate follow-up work.

## Branch review — 2 December 2026

Reviewed MCP configuration, independent server authorization, discovered schema handling, native replay and connection cleanup. Carried forward the authorized ch05 retry/telemetry fixes, seven SQLite ablation summaries in `src/ablation_table.sqlite3`, and automatic evaluator persistence. Fixed native stream cleanup so close errors cannot hide the original error/call audit or skip accounting. The draft-deduplication fixture no longer invents a policy citation requiring an ignored index; C8 creates its evidence folder before any test writes results.

**154 tests passed** across final C8 16, C7 50, C6 56, shared regressions 23 and evaluator persistence 9. [Final C8 results](evidence/review-final-20261202T131732Z/summary.json); [unchanged inherited C7/C6 results](evidence/tests-20261202T131130Z/summary.json). The original index-dependency failure and a later Windows local-HTTP connection-abort failure remain in their separate logs; the final sequential C8 run passed all16. These are guarded/scripted model checks with real local MCP traffic, not new live-provider acceptance. Only a local branch commit is included; no push or tag change.

Follow-up from the later-branch regression: bounded Windows ledger rename retries now handle transient lock codes5/32/33 without replaying a provider request. All11 experiment/budget tests passed, including two new real-file regressions for eventual publication and permanent reservation failure with zero SDK invocations. This raises distinct validated review coverage to **156 passing tests**; previously passing unrelated suites were not repeated.

## Tool-activity propagation from Challenge 7 - 3 December 2026

Merged `af43cbf` from `ch07`, carrying the published C6 conversation visibility
and its guide/runner. Resolved the engine import conflict by retaining C8's
`native_tools` validation and provider-neutral registry dispatch; no business
dispatch was reintroduced into the generic loop. The shared execution hook
reports actual registry start/results while cached reuse remains explicitly
labelled. Discovered MCP tool names render as readable capability/server labels,
for example Calculator (remote), with native IDs retained only internally.
MCP configuration, authentication, schema validation, deadlines, local draft
receipts, connection cleanup and the eight-command menu remain intact.

Actual verification: **162 offline tests passed** (C6 56, C7 52, C8 16,
shared/activity 38). C8 uses real local stdio/HTTP MCP transports with scripted
model responses; provider SDK factories were blocked. The generic native-loop
test also checks correlated Running/Completed events for a discovered unfamiliar
capability, and presentation tests check readable MCP labels without call IDs.
[Per-suite evidence](evidence/tool-activity-propagation-20261203/summary.json).
No paid/provider check, external fetch, account/configuration change or new live
acceptance claim was made. The prior C6 live catalog-limit omissions and lack of
live runtime invalid-argument execution remain documented without rerun.

## Ordinary-conversation integration - 3 December 2026

Merged C7 `dba29a3`. Ordinary chat now combines dynamically discovered MCP tools
with the three inherited workflow capabilities, without requiring `--agent`.
Explicit agent/ask and standalone workflows remain available. The legacy adapter
is applied before the conversation wrapper; the generic engine retains C8's
provider-neutral validation, discovery, native replay and connection cleanup.
The implicit local draft destination is `save/outbox/`; explicit paths remain
overrides and historical drafts/receipts were not moved.

**204 offline checks passed**: C6 56, C7 52, C8 18, shared 58, C3 completion 7
and C3 skills 13. The two added C8 checks exercise ordinary chat with real local
MCP transport and scripted provider responses, and Meridian's default/custom
outbox plus idempotent receipt. SDK factories were blocked. No provider call was
made. [Actual suite results](evidence/unified-conversation-final-20261203/summary.json).
Prior live results are historical evidence, not validation of this changed code.
