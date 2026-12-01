# Challenge 8 implementation plan — MCP

Updated 1 December 2026 (Asia/Calcutta). **Implementation and required Build/Done When acceptance are complete; the manual IDE/desktop check was confirmed by the user on this date and was not independently captured.** The user selected the official Python MCP SDK and authorized implementation, compatible dependency installation, local testing and documentation, then explicitly authorized the C8 commit and push. The completion checkpoint includes the ground-rule `ch08` tag if that tag is unused; Git results are verified and reported at delivery. No paid inference or email sending was performed by this implementation task. No inference method is assumed for the user's manual test.

This document covers Challenge 8 only. The checkout is `ch08`, tracking `origin/ch08`. Requirements, typed commands, actual responses and test evidence live in [challenge8.md](challenge8.md); actual Break It observations live in [NOTES.md](NOTES.md). Source requirements are the supplied challenge and [source-extracted.txt, physical page 11](../../documents/references/source-extracted.txt).

## 1. Selected dependencies and completed compatibility gate

Use **official Python MCP SDK `mcp==2.3.0`**, with `MCPServer` and `Client`, retaining the C7 loop and Bedrock adapter. No agent framework migration is part of C8. The SDK handles protocol messages, transport, discovery, resources/prompts and schema integration; our code owns operations, authorization policy, model-native adaptation, budgets, evidence and effects.

Local Python: **3.13.15**. Direct dependencies are pinned in [requirements.txt](../../requirements.txt): MCP 2.3.0, httpx2 2.17.0, Starlette 1.10.0, Uvicorn 0.54.0, PyJWT 2.15.1, jsonschema 4.26.0 and reference fetch server 2026.11.27. Existing Pydantic 2.12.5 and provider/RAG pins were preserved. Inspector is installed locally as 2.17.0 and runs under bundled Node 24.22.3; global Node 22.22.2 is below this Inspector's supported range.

[protocol_spike.py](protocol_spike.py) verified actual self-contained `2026-07-28` calls over stdio and Streamable HTTP, without initialize or a session ID; the selected high-level SDK client also passed. [Wire capture](evidence/protocol-spike.json). This is more than an older `stateless_http=True` setting. Modern configured clients are version-pinned; legacy probing is opt-in per server and was not needed in the passing integrations.

## 2. Implemented architecture

```mermaid
flowchart LR
    U[Desk user] --> A[Existing bounded loop]
    C[Server config] --> R[Generic MCP registry]
    A <--> R
    R <-->|stdio or authenticated HTTP| M[meridian-ops]
    R <-->|stdio| F[Reference fetch server]
    M --> D[Existing local data and retrieval]
    M --> O[Local draft outbox]
    I[MCP Inspector] <--> M
```

| Owner | Implemented responsibility |
| --- | --- |
| `src/mcp_ops/service.py` | Request-local domain facade over existing backends; authoritative policy citation checks, source snapshot and publication deadline |
| `src/mcp_ops/server.py` | Canonical strict Pydantic inputs, structured outputs, annotations, static policy resources and reusable prompt |
| `src/mcp_ops/auth.py` | SDK bearer verifier, issuer/audience/signature/expiry checks, independent per-operation scopes |
| `src/mcp_ops/__main__.py`, `dev_auth.py` | Explicit stdio/HTTP startup and offline development credentials |
| `src/mcp_client/config.py` | Versioned config, command arrays, environment references, trusted/optional servers and allowlists |
| `src/mcp_client/connections.py` | One async SDK task/session lifetime, paginated discovery, bounded calls, safe child environment, private stderr logs and cleanup |
| `src/mcp_client/registry.py` | Provider-safe names, collisions, dynamic schemas/results, generic resources/prompts, trusted evidence/receipts and final citation-format checks |
| `src/agent_loop/engine.py` | One generic bounded native model/tool loop with no business tool names or backend imports |
| `src/agent_loop/legacy.py`, `src/native_tools.py` | Isolated C7 compatibility and shared native call identity validation |
| `src/desk.py` | `--mcp-config`, session reuse, reset/exit cleanup and accepted-turn persistence |
| `challenges/challenge8/` | Reproducible tests, actual local demo, protocol spike, synthetic stress server and Break It runner |

`--agent --mcp-config <file>` selects the C8 path. Historical `--agent` without a config remains an explicit C7 compatibility mode; C6 direct-tool mode also remains. Neither is a fallback if an MCP server fails. The eight slash commands, dark palette, configured accounts/models and shared root modules are preserved. No business tool definitions reside in the generic MCP client or engine.

## 3. Server contracts

Server: `meridian-ops`. Read scope `meridian:read`: `list_orders`, `get_order`, `search_catalog`, `check_stock`, `search_policies`, `calculate`, policy resource reads and prompt access. Write scope `meridian:write`: `draft_email` only. Scopes are independent; a workflow token normally carries both. A read token may discover a write tool but cannot execute it directly.

Policy resources expose unchanged UTF-8 Markdown with MIME type and a source hash pinned at registration; changed files fail reads until restart. Unknown/traversal URIs fail. `delay-apology` is a reusable prompt, loaded into Desk only from explicitly configured trusted servers. It does not execute operations.

Server calls use fresh request-local backends. Draft checks resolve cited IDs against the authoritative source/index, independently of prior searches or process memory. Existing exclusive publication/content deduplication and `sent=false` receipts remain. Source snapshot and deadline metadata are self-contained per request; the server checks again before publication. The client separately tracks evidence actually returned in its run. Exact decimal strings, selling units, unknown promised dates and synthetic-fixture labels are preserved.

MCP input models retain C6/C7 strict types, extra-field rejection, validators and default factories. The catalog filter factory is also published as a JSON default for client-side repeat normalization. Structured results are checked against published output schemas. Unsupported remote schema references/media fail explicitly. Business-domain final-answer semantic accuracy is not certified; no C3 verifier or general semantic checker was introduced.

## 4. Authentication and lifecycle

HTTP binds to loopback. The SDK authenticates each protected request; the server middleware enforces scopes before dispatch. Missing/invalid/expired/wrong-issuer/wrong-audience/bad-signature tokens return 401. Insufficient scope returns **HTTP 200 with JSON-RPC error -32000 `insufficient_scope`**, not an HTTP 403; denied drafts have no file effect.

`dev_auth.py` issues one-hour **local development HS256 tokens** into ignored files without printing values. The SDK exposes protected-resource metadata. This is offline development token issuance, not a full hosted issuer or a demonstrated interactive OAuth flow. Tokens/keys do not enter checked-in configuration, model context or the public fetch server.

Clients use a single async runtime with SDK contexts entered and exited by the same task. Reset/exit close it; a later session reconnects. Each operation uses the remaining deadline; writes are not automatically retried after transport uncertainty. Windows HTTP test cleanup terminates only the child process tree it created. Non-cancellable I/O may return late; this is not a hard real-time guarantee.

Native IDs/signatures/results, bounded steps/tokens/cost checkpoints, repeat stops, original question, real provider-delta interface and successful-turn persistence remain in the loop. Rejected/interrupted drafts are not saved as successful replies. C7's synthetic provider streams are tests, not provider-backed correctness evidence.

## 5. Ordered gates and current state

1. **Complete:** compatible released SDK installation and real modern-wire spike.
2. **Complete:** server operations, static policy resources, prompt, strict inputs and structured outputs.
3. **Complete:** actual HTTP auth/scope matrix, independent fresh-request drafting, denied-effect assertions, stale-source and deadline checks.
4. **Complete locally:** config-driven registry, unfamiliar tools/same-name routing, native loop integration and affected regressions.
5. **Complete:** unmodified pinned reference fetch server added by config; public raw-HTML GET passed over modern stdio.
6. **Complete, mixed attribution:** real MCP Inspector discovery/tool execution has captured evidence. On 1 December 2026 the user confirmed “testing is done .” after the remaining manual client check was identified; that client gate is accepted as user-reported. Client details, transport, tool output and negotiated revision were not supplied. The earlier desktop window-binding failure remains historical, not a current pending status.
7. **Complete:** local two-instance round robin and the structurally measurable Break It experiments. Model recall observations remain pending because inference was not authorized.

Verification: **16 C8 +50 affected C7 +56 C6 tests passed** across the linked recorded runs, with a final targeted schema/routing check also passing. These counts are unchanged by the user's manual confirmation; tests were not rerun for this documentation update. See [challenge8.md](challenge8.md) for captured commands/results and the separate user-reported client acceptance. No earlier inference budget was reused.

## 6. Completion boundary

All required Build/Done When gates are accepted, with the manual off-the-shelf client result attributed to the user's 1 December 2026 confirmation rather than an agent capture. A prepared config, scripted model or Inspector alone was not treated as proof of that gate. Provider-dependent Break It recall observations remain unrun and pending; they do not block the required C8 checkpoint. The user has authorized a scoped commit and push, including the documented completion tag when unused. Verify the resulting branch and tag refs without overwriting an existing tag or force-pushing. The branch named `ch08` is distinct from the tag; use fully qualified push refspecs. Creating `ch09` and starting C9 remain a separate follow-up.

Context compaction, tools-on-demand and long-term memory remedies are outside C8. The source notebooks, C3 schema/verifier pause, C4/5 caches/indexes, canonical corpus and earlier evidence remain preserved. Generated logs, demo drafts, sessions, tokens and caches stay in ignored locations; source/tests/sanitized examples/docs remain reviewable.

## Sources

- [Official SDK v2](https://py.sdk.modelcontextprotocol.io/whats-new/) and [SDK source](https://github.com/modelcontextprotocol/python-sdk).
- [MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28), [versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning), [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization).
- [Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector), [VS Code MCP configuration](https://code.visualstudio.com/docs/agent-customization/mcp-servers), [reference fetch server](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch).
