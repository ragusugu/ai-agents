# Challenge 8 — MCP

Prepared 30 November 2026 (Asia/Calcutta). Intermediate to advanced; source estimate 1–2 days. Requirements: the user's supplied challenge, also in [source-extracted.txt, physical page 11](../../documents/references/source-extracted.txt).

## Current status

Ground rules allow frameworks for Challenge 8 if their role can be explained. **The user selected the official Python MCP SDK and retention of the existing C7 loop for this challenge.** This document covers Challenge 8 only. Each finished challenge requires its Git tag (`ch08` here) and a `NOTES.md` with actual Break It results; neither requirement is satisfied merely by creating a plan or branch.

**Planning complete; SDK selection confirmed by the user. Implementation, protocol tests, HTTP authorization checks and client demonstrations are pending.** Use the official Python MCP SDK v2 (`MCPServer` + `Client`), retaining Desk's C7 agent loop. See the [implementation plan](IMPLEMENTATION_PLAN.md) for architecture, integration steps, SDK responsibilities and validation design.

| Stage | Status |
| --- | --- |
| Read requirements and inspect current C7 coupling | Complete |
| Framework/specification research and implementation plan | Complete |
| Dependency compatibility and modern-protocol spike | Pending |
| Server tools, policy resources and prompt | Pending |
| Authenticated HTTP and scope enforcement | Pending |
| Config-driven MCP agent and third-party connection | Pending |
| Inspector, real IDE client and regressions | Pending |
| Stretch and Break It experiments | Pending |

## Build

- [ ] B1: Create `meridian-ops` exposing orders/catalog/stock tools, policy documents as resources and one reusable prompt such as `delay-apology`.
- [ ] B2: Run the same server capability implementation over local stdio and Streamable HTTP, using revision `2026-07-28`: self-contained requests with no modern initialization/session handshake.
- [ ] B3: Authenticate HTTP requests and enforce read/write scopes per tool, including direct calls to write tools.
- [ ] B4: Refactor the C7 agent into an MCP client discovering tools from a server configuration file.
- [ ] B5: Connect one real third-party server, proposed: the reference fetch server.
- [ ] B6: Test with MCP Inspector and a real off-the-shelf client, proposed: VS Code's MCP integration.

## Done When

- [ ] D1: The MCP agent path contains zero hard-coded business tools, schemas or dispatch branches, and no local business-backend fallback.
- [ ] D2: The same server works from Desk and the actual off-the-shelf client; record versions, transports and protocol revisions.
- [ ] D3: An unauthenticated HTTP request is rejected, and a read-scoped token cannot call the real write tool. Verify no denied-write side effect.

## Stretch

- [ ] S1: Add accurate tool annotations and structured tool outputs.
- [ ] S2: Put two server instances behind round-robin routing and verify independent requests and shared durable draft behavior without sticky sessions.

## Evidence to record during implementation

No demo commands or responses have been executed for Challenge 8. Add actual typed inputs and captured responses here as each stage runs:

- Dependency pins and local Python compatibility; actual stdio and HTTP launch commands.
- Discovery/tool calls, policy resource reads and prompt retrieval over both transports.
- Missing/invalid/read-only/read+write token matrix with actual HTTP/protocol outcomes and outbox assertions. Never paste bearer tokens.
- Config-only third-party tool addition and real call result.
- Inspector and real IDE client observations, including any legacy compatibility path.
- C7 equivalent workflow over actual MCP with scripted decisions, source/draft checks and affected regression totals.
- Any separately authorized provider demonstration, with actual model/settings/budget and remaining limitations.

Clearly distinguish scripted model decisions, actual local SDK transports, actual external-client actions and paid provider behavior. The plan does not establish any of these as passed.

## Break It record

When run, keep experiments, failures and learning in `NOTES.md` in this directory: five servers/50+ tools startup context; a bounded 30-step task and original-instruction recall; restart and yesterday's-customer recall. No experiment has run yet. Context/memory remedies remain Challenge 9.
