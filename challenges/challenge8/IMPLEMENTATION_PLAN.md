# Challenge 8 implementation plan — MCP

Prepared 30 November 2026 (Asia/Calcutta). **Planning complete; the user has selected the official Python MCP SDK for Challenge 8. Implementation and all acceptance runs remain pending.** The current checkout is `ch08`, tracking `origin/ch08`. This document covers Challenge 8 only. The request authorizes planning updates; it does not start implementation, install packages, change provider settings or run inference.

Requirements and future observed evidence belong in [challenge8.md](challenge8.md). Source: the user's supplied Challenge 8 text, also present on physical page 11 in [source-extracted.txt](../../documents/references/source-extracted.txt). Source estimate: 1–2 days. Allow additional time if authentication or installed-client compatibility needs investigation.

## 1. Selected SDK and supporting tools

The supplied ground rules allow frameworks for Challenge 8 provided we can explain their role. **The user's selected approach is the official Python MCP SDK with the existing C7 loop.** This is an implementation decision, not a restriction imposed by the challenge. Later challenges and their framework migrations are outside this document's scope.

**Use the official Python MCP SDK, package `mcp`, on its current v2 stable line.** Use `MCPServer` for `meridian-ops` and `Client` for Desk's connections. Keep the existing bounded agent loop and Bedrock model adapter. The SDK supplies the protocol layer; the application keeps responsibility for tool behavior, authorization policy and native model messages.

| Component | Responsibility in Challenge 8 | Decision |
| --- | --- | --- |
| Official Python MCP SDK v2 (`mcp`) | Server and client APIs; tools, resources, prompts, stdio and Streamable HTTP; revision `2026-07-28` | Selected by the user; pin a compatible released version before implementation |
| Existing C7 agent loop | Model decisions, budgets, native message replay, tracing and acceptance | Retain and refactor against a generic MCP registry |
| Existing Bedrock model adapter | Provider access and native streaming | Retain |

The official SDK's old v1 `FastMCP` class was renamed to `MCPServer` in v2. The standalone `fastmcp` package is a different dependency. Do not mix their imports or follow an older `ClientSession.initialize()` tutorial as the modern protocol path. [Official v2 changes](https://py.sdk.modelcontextprotocol.io/whats-new/).

Supporting choices:

- Existing Pydantic contracts for server-side input validation and typed results.
- SDK HTTP hosting/authentication facilities; add an ASGI host such as Starlette/Uvicorn only where the chosen SDK installation requires it. A separate FastAPI application is unnecessary for this scope.
- MCP Inspector for protocol inspection and VS Code's MCP integration as the proposed off-the-shelf client. Installed version, account availability and modern protocol support must be recorded during validation.
- Official reference fetch server as the third-party integration; use a fixed public test URL and a pinned package version.
- Existing standard-library/offline test style and C6/C7 regression helpers.

Before implementation, check the local Python version, resolve a compatible released SDK v2 version, and pin exact direct dependency versions in `requirements.txt`. The upstream README requires Python 3.11+. Resolve against the current Pydantic/Bedrock/RAG pins; record conflicts rather than upgrading unrelated packages. No version number or successful local import is claimed by this plan. [SDK installation and APIs](https://github.com/modelcontextprotocol/python-sdk).

## 2. Architecture and current coupling

```mermaid
flowchart LR
    U[Desk user] --> A[Existing bounded agent loop]
    C[Server configuration] --> R[Generic MCP client registry]
    A <--> R
    R <-->|stdio or authenticated HTTP| M[meridian-ops]
    R <-->|stdio| F[Third-party fetch server]
    M --> D[Existing orders, catalog and policy backends]
    M --> O[Local draft outbox]
    I[MCP Inspector] <--> M
    V[VS Code MCP client] <--> M
```

The current code needs more than a replacement registry:

- `src/agent_loop/tools.py` owns fixed definitions, fixture enumeration, policy retrieval and draft adapters.
- `src/tool_calling/contracts.py` and `backends.py` own the earlier tool schemas and operations.
- `src/agent_loop/engine.py` imports `AgentRegistry`/`AgentBackends`, names business tools in `PROMPT`, validates through `backend.policy_chunks`, branches on `search_policies`/`draft_email`, and reads backend receipts/effects.
- `src/desk.py` constructs these dependencies and passes fixture/outbox options.

Move domain operations, their descriptions and domain validation to the server side. The MCP agent path must contain no fixed business schemas, business tool names, local business-backend imports or business-specific dispatch branches. Preserve C6's historical direct-tool mode as a separate compatibility path; it must not become an invisible fallback for the C8 agent.

Keep generic host responsibilities in the loop: original question, model choice, native call/result IDs and signatures, budgets, duplicate detection, evidence integrity, tracing, streamed-draft acceptance and successful-session persistence. Implement a transport-neutral registry interface instead of assuming every registry owns `.backends`, Pydantic classes or local policy chunks.

## 3. Server surface and data contracts

Server name: **`meridian-ops`**. Reuse existing validated data and isolated C7 fixture support, retaining unknown promised dates, exact decimals, units, source IDs and snapshot labels.

| Capability | Planned exposure | Required permission on HTTP |
| --- | --- | --- |
| Orders | `list_orders`, `get_order` | `meridian:read` |
| Catalog | `search_catalog` | `meridian:read` |
| Stock | `check_stock` | `meridian:read` |
| Policy retrieval | Existing `search_policies` behavior | `meridian:read` |
| Arithmetic | Existing `calculate` behavior | `meridian:read` |
| Local write | Existing `draft_email(to, subject, body)` | `meridian:write` |
| Policy resources | `resources/list` and UTF-8 policy reads, e.g. `meridian://policies/shipping.md` | `meridian:read` |
| Prompt | `prompts/list` and `prompts/get` for `delay-apology` | `meridian:read` |

The source requires orders/catalog/stock; carrying the other existing C7 capabilities across MCP preserves the dependent apology workflow. `draft_email` supplies a real write-permission test without adding order mutation or sending email. Read and write scopes are independent; workflow tokens normally carry both.

Resource reads use an explicit policy-document inventory; reject traversal, unknown URIs and paths outside that inventory. Return MIME type, actual source identity/version and unchanged document text. Policy resources are required even though a search tool already exists. Prompts are required even though tool descriptions already exist: `delay-apology` returns a reusable template, accepts bounded explicit arguments, and does not execute tools or fabricate policy facts.

Keep shared domain functions as one source of behavior for legacy and MCP adapters. Do not duplicate schemas into the client. Server startup must not require Bedrock credentials or create a model client; all operations here use existing local data/retrieval and deterministic arithmetic/drafting.

Draft validation must work independently from every client. It cannot depend on a previous search stored in one server process. Resolve cited policy IDs against the authoritative source/index snapshot within the request, verify source identity, and preserve C7 receipt/deduplication rules. The client separately tracks evidence actually returned during its run and rejects unsupported final citations through generic evidence-ID validation. No client tool-name special case may grant write permission or accept a receipt.

Define a small generic result adapter for evidence IDs/text/source hashes, side-effect receipts and uncertain outcomes. Meridian's adapter emits that information from existing results; arbitrary third-party text/structured outputs remain valid without it. Trust scoped effect/validation metadata only for explicitly configured trusted servers. Do not treat arbitrary tool-returned instructions as host policy.

## 4. Protocol and HTTP authentication

Target **`2026-07-28` on the wire**, over both stdio and Streamable HTTP. Use SDK implementations of `server/discover`, per-request version/capability metadata and required HTTP headers. Modern requests require neither an `initialize` exchange nor `Mcp-Session-Id`. Merely enabling an older SDK's `stateless_http=True` is insufficient evidence of this revision. Capture the actual wire behavior. [Specification](https://modelcontextprotocol.io/specification/2026-07-28), [versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning).

- Bind the initial HTTP demo to loopback. Authenticate each protected request with an independently validated bearer token, including discovery/list/read/get/call operations. Public authorization metadata may remain public as required by the auth mechanism.
- Use the SDK's resource-server/token-verifier integration. Validate issuer, intended resource/audience, signature, expiry and scopes. Keep credentials in environment variables or ignored local files, never in checked-in configs or model context.
- Enforce the tool's scope immediately before execution. Hiding a write tool from a read-token listing is insufficient; a direct `tools/call` must also fail.
- Missing/invalid credentials return an HTTP authentication rejection, normally 401 with the appropriate challenge. Valid credentials with insufficient scope are denied using the SDK's authorization response, normally 403; record actual HTTP and protocol errors. No outbox effect is permitted on denial.
- Provide the protected-resource metadata and discovery behavior required by the chosen OAuth setup. A local development issuer/token fixture can support deterministic tests, but must be labelled as such. A manually injected development token alone does not prove interactive OAuth interoperability.
- Stdio uses the local process/environment trust boundary, not an HTTP bearer-token handshake. Keep protocol stdout clean and send diagnostics to stderr.
- No automatic retry of writes after transport loss. Report an uncertain effect and reconcile against the durable draft receipt.

Use a local test issuer for the initial scope matrix and document how tokens are obtained. For the off-the-shelf client, prefer its supported authenticated-HTTP path; stdio remains a valid separate interoperability demonstration. Record which path actually passed rather than claiming both. [HTTP authorization requirements](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization).

## 5. Generic configuration and client refactor

Add a versioned server configuration file with server alias, transport, enabled status, command/argument array or HTTP URL, environment-variable references for credentials, and optional tool allowlists. Check in examples only; machine-specific paths and tokens belong in ignored local configuration.

Suggested invocation: `desk chat --agent --mcp-config <file>` and the corresponding `ask` option. These are planned flags, not existing runnable commands. Keep the eight-command slash menu and dark palette.

On entering an MCP agent session:

1. Validate the configuration before creating model requests or launching subprocesses. Execute configured commands as argument arrays without shell interpolation.
2. Connect through SDK clients, discover capabilities, and page through `tools/list`. Also expose generic resource and prompt list/read/get access through the registry without adding business-specific slash commands.
3. Translate discovered tool schemas/descriptions into provider-native definitions. Preserve schemas faithfully; reject unsupported schema constructs with an actionable preflight error rather than silently weakening validation.
4. Build stable provider-safe names and a reversible mapping to `(server alias, remote tool name)`. Detect collisions, length limits and duplicate names across servers. Keep each provider-native call ID separate from MCP request IDs.
5. Route calls to their owning server, map `isError`, structured content and supported text content faithfully, and retain source IDs/decimals. Unsupported multimodal output must fail explicitly or use an adapter supported by the configured model; never silently discard it.
6. Pin discovered schemas for a run. Stop on incompatible changes, invalid results, loss of a required server or evidence-ID/body conflicts. An optional server may be visibly unavailable; never silently substitute local business functions.
7. Close SDK clients, streams and child processes on reset/exit/interruption. Client object lifetime is not a protocol session handshake.

Start with a single async MCP runtime whose lifetime matches the agent session; adapt the synchronous Desk entry once at its boundary. Do not spawn a fresh event loop or reconnect around each tool. Include connection/discovery/tool work in bounded deadlines and trace timing.

Move Meridian workflow instructions into `delay-apology` and tool descriptions. Retrieve/use that prompt explicitly through generic configuration or generic prompt access; it must not be automatically injected from arbitrary servers. The host's static prompt remains tool-agnostic.

Keep C7's native replay, budgets, unknown-usage accounting, duplicate handling, honest partial reports, receipts and citation-format acceptance. Remove the current product-specific final-answer guard from the generic engine; keep domain arithmetic/source checks with server operations and test equivalent behavior. A generic evidence ledger may validate returned citation IDs and immutable text hashes without knowing which business tool returned them.

## 6. Proposed ownership

| Path | Planned responsibility |
| --- | --- |
| `src/mcp_ops/server.py` | Shared `meridian-ops` capability registration |
| `src/mcp_ops/service.py` | Server-side domain facade over existing validated operations |
| `src/mcp_ops/auth.py` | HTTP token verification and capability scopes |
| `src/mcp_ops/__main__.py` | Explicit stdio / Streamable HTTP launch options |
| `src/mcp_client/config.py` | Validated server config and environment references |
| `src/mcp_client/connections.py` | SDK lifetimes, transport handling, discovery and cleanup |
| `src/mcp_client/registry.py` | Generic schemas/names/routing/result and evidence adaptation |
| `src/agent_loop/engine.py` | Registry interface and generic run state; remove domain coupling |
| `src/desk.py` | Config selection and session-start integration |
| `challenges/challenge8/config/` | Sanitized example Desk and IDE configurations |
| `challenges/challenge8/test_mcp.py`, `verify_local.py` | Focused protocol/security/integration tests and offline orchestration |

These are proposed files, not files created by this plan. Shared provider/config/session/presentation/telemetry modules stay at `src/` root. Keep C3's schema bridge and paused verifier, C4/5 indexes/caches and prior evidence intact.

## 7. Ordered implementation and acceptance gates

1. **Dependency and compatibility spike.** Pin compatible SDK/auth/Inspector/reference-server versions; verify modern discovery and a direct self-contained call on both transports. Inspect exact installed-client protocol support. Stop the spike on a real compatibility issue before expanding the refactor.
2. **Server capabilities.** Expose the existing operations, independent draft checks, policy resources and prompt. Compare server results against existing direct results using the isolated fixture and temporary outbox.
3. **HTTP security.** Run the missing/invalid/expired/wrong-audience token and read/write scope matrix. Verify denied writes produce no files and unauthorized data is not exposed.
4. **Client and engine.** Implement config-driven discovery, name/schema/result mapping, generic evidence/effect handling and lifecycle cleanup. Prove no fixed business tools remain in the MCP agent path.
5. **Third-party integration.** Add the reference fetch server only through config. Discover and call its real tool on public test content without changing agent code. Record any legacy fallback separately; `meridian-ops` must still pass modern-revision tests. Do not forward Meridian tokens to it. [Reference server](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch).
6. **Interoperability and regression.** Exercise tools/resources/prompts in Inspector and the selected real IDE client; run the C7 fixture workflow through actual MCP transports with a scripted native model, then the affected C6/C7 regression tests. A mocked client is insufficient for the off-the-shelf gate.
7. **Document actual results.** Put typed inputs, actual responses, transport/client versions, auth outcomes, test counts and pending limitations in [challenge8.md](challenge8.md). This plan links those records instead of duplicating transcripts.

Day 1 targets stages 1–3; day 2 targets stages 4–7. These are estimates, not completed work. Paid/provider validation, if later requested, needs its own explicit bounded run; earlier challenge ledgers and their unused slots do not carry over.

### Required verification cases

- `tools/list`, tool execution, policy list/read and prompt list/get work over actual stdio and HTTP.
- A modern tool request succeeds without a preceding initialize call; inspect metadata/headers, absence of session IDs and unsupported-version behavior. Restart the HTTP process and repeat a fully self-contained request.
- No token, malformed/expired token, wrong audience and insufficient scopes fail before business operations. Read-only token reads successfully, fails a direct draft call, and leaves the temporary outbox unchanged. Read+write token produces a real `sent=false` draft receipt.
- The same saved server configuration/capability implementation works in Desk, Inspector and the real IDE client; record transports and negotiated revisions separately.
- A previously unknown synthetic server/tool is usable after a config-only addition; duplicate tool names across two servers route correctly. An unfamiliar real fetch tool also works without code edits.
- Invalid schemas/arguments, protocol errors, unavailable servers, bounded timeouts, partial results and interruption produce visible failures. Disconnected writes are not automatically retried.
- Exact source rows, decimal strings, units, fixture labels, quotations/citations and content-deduplicated draft receipts survive the transport. Draft validation also passes from a fresh off-the-shelf client with no prior search in process memory.
- No business-backend import, fixed business schema list, named-business-tool branch or local fallback exists in the MCP agent path. Verify both by code inspection and the unknown-tool test; generic dispatch alone is insufficient.
- C7 limits/native IDs/reasoning replay/repeat stops/accepted-session behavior still pass. Existing ordinary chat, C6 direct tools, slash workflows, save/load/reset and actual streaming remain usable.

Local/native decisions may be scripted and labelled. Real SDK transport tests establish protocol behavior; real provider tests establish model selection; neither substitutes for the other.

## 8. Stretch and Break It

Stretch remains separate from required acceptance:

- Add accurate `readOnlyHint`, `destructiveHint` and idempotency annotations, plus structured output schemas/content. A local draft is a write but not a destructive order mutation. Annotations never replace scope enforcement.
- Run two HTTP instances behind round-robin routing with no sticky sessions. Share the same source snapshots, authorization configuration and durable outbox. Distribute consecutive reads and identical draft requests between instances; check stable data and exactly one compatible receipt. Stateless transport does not make an in-memory cache, dedup table or private outbox shared.

Record actual Break It experiments in `challenges/challenge8/NOTES.md` when they run; do not create an empty competing notebook now:

1. **Five servers / 50+ tools:** count actual discovered definitions, serialized definition bytes and estimated/tokenized initial context by component. Report estimate method separately from provider usage. Discovery alone consumes no model tokens if no inference occurs; measure the payload that the first model request would receive. Never manufacture a startup provider bill.
2. **30-step task:** keep the normal 8-step cap. Use an explicitly selected experiment-only cap for 30-step testing and a scripted offline model first; paid continuation requires separate authorization. Measure JSON/context growth and ask for the original instruction at the end. Record early checkpoint/payload stops honestly; a stop before step 30 is not a completed 30-step experiment.
3. **Restart recall:** restart without loading a saved session and ask what the customer said yesterday; distinguish no durable memory from explicit `/load` history. Do not imply MCP itself provides memory.

Tool search, compaction, result summarization, scratchpads and per-customer long-term memory belong to Challenge 9. This challenge measures those failure modes without implementing their remedies.

## 9. Completion boundary

Required completion means all Build and Done When checks in [challenge8.md](challenge8.md) have observed evidence, including a real off-the-shelf client and rejected HTTP authorization cases. Stretch may remain pending. Preserve separate statuses for offline models, actual local transport/client runs and any future provider runs.

The ground rules require a Git tag for each finished challenge and a `NOTES.md` containing Break It results. For C8, record actual experiments in the canonical `challenges/challenge8/NOTES.md`, then tag the finished challenge `ch08` after its required acceptance gates pass. The existing branch named `ch08` is not a completion tag. Use explicit branch/tag refs for later Git operations if both names exist; do not mark a plan-only state as finished or push without authorization.

Current outcome is **a plan only**. No server/client implementation, dependency installation, model call, token issuance, external message, commit or push was performed.

## Sources checked for this plan

- [Official Python SDK](https://github.com/modelcontextprotocol/python-sdk) and [v2 changes](https://py.sdk.modelcontextprotocol.io/whats-new/).
- [MCP revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28), [versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning), [HTTP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization).
- [MCP Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector), [VS Code MCP configuration](https://code.visualstudio.com/docs/agent-customization/mcp-servers), [reference fetch server](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch).
