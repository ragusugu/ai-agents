# Challenge 6 — Tool calling

**29 November 2026 (Asia/Calcutta): implementation and bounded real-provider verification completed.** All five tools and the three source acceptance mechanisms were demonstrated; answer-quality limits below remain explicit. The original live budget remains **16/16 charged SDK invocations**: 15 successful provider responses and one local SDK parameter-validation failure, with no allowance refunded/reset. A subsequent single mixed-conversation retest passed under the final guard using a separate **2/2** operationally bounded allowance. Final C6 offline suite: **55 passed**. No push, branch switch, account/configuration change or canonical source-data mutation; reviewed local commit is authorized for delivery. Branch: `ch06`. [Ordered todo](IMPLEMENTATION_PLAN.md).

## Upstream integration — 1 December 2026

Merged the conversational Advanced RAG and native-ingestion index correction from `ch05`. Native `answer_documents` requests now use the workflow dispatcher in C6's newer stream path, including completed empty argument deltas. Policy-only questions/follow-ups use this validated RAG workflow; database, catalog, stock and arithmetic requests retain the C6 business tools, and mixed business/policy batches may use `search_policies`. Natural ingestion updates the same advanced index; explicit CLI/slash naive defaults and the eight-command menu remain intact. Failed turns restore any trimmed successful history.

Offline merge verification uses controlled provider streams and temporary local fixtures, with both SDK client factories blocked. C6 **56 passed**; C5 **67 passed, one opt-in cached CPU probe skipped**; C4 **37 passed**; C3 **78 passed**. Actual logs are saved in [the fresh merge verification evidence](evidence/offline-20261201T062456Z/summary.json). No live provider calls or new live acceptance claims.

## Source and beginner walkthrough

Authority: [source-extracted.txt](../../documents/references/source-extracted.txt), physical [PDF page 9](../../documents/references/agentic-ai-15-challenges.pdf), and matching text supplied by the user: **Tool calling**, Stage 3 **Giving the Model Hands**, Intermediate **4–6 hours** (source estimate). Page 2 requires a raw provider SDK, no agent frameworks for Challenges 1–7.

1. Start Desk chat and type naturally: `Where is order MS-10422?`, `Check stock for MS-VLV-0200`, or a discount question. No slash command, option or per-message enablement is required. Explicit `ask --tools` remains compatible.
2. The existing conversation model receives the original question, prior successful text exchanges, five business-tool schemas and three workflow schemas (structured output, policy ingestion and Advanced RAG answering). It chooses relevant tools, or no tool for casual conversation; there is no keyword router or separate classifier request.
3. The model selects independent tool call(s). Python validates their names, identities and arguments.
4. Local Python reads the database/catalog, computes decimal arithmetic or searches cached policy evidence. Every requested tool gets an audit record and a correlated result/error.
5. The same task model receives the actual native tool results and writes the final response. Native reasoning/signatures stay unmodified in ephemeral replay, never canonical saved text.
6. Real text deltas are displayed as drafts. Final completion/citation format is checked; rejected/interrupted drafts are visibly rejected and not saved as successful turns.

This is one tool-call round, followed by at most one synthesis request. A request for another dependent batch is logged and stopped. It is not the repeated Challenge 7 agent loop. Ordinary CLI asks, extraction/ingestion and the eight slash commands retain their behavior. Plain conversation now supports native business-tool selection without changing its configured chat account/model.

## BUILD — source mapping and verified scope

- [x] **B1 — Five JSON-schema tools:** `get_order(order_id)`, `search_catalog(query, filters)`, `check_stock(sku)`, safe `calculate(expression)`, and `search_policies(query)` wrapping C5 retrieval. All five schemas are available in plain chat and in the compatible explicit CLI tool mode. Real local adapters and strict validation verified.
- [x] **B2 — Native round trip:** selection → validation → real tools → native correlated results → final synthesis implemented and verified with mocked SDK streams and actual local tools. Actual Sonnet natural-chat and Kimi explicit-workflow native selection/result replay succeeded in the bounded run below.
- [x] **B3 — Structured failures:** invalid arguments, unknown tools/records and backend failures become `status=error` results. Protocol/transport/audit failures stop safely with a visible error; they are not successful tool results. No silent fallback/retry.
- [x] **B4 — Two calls in one response:** independent calls execute with their own IDs/results; one failure does not erase the other's success. Duplicate/missing IDs reject the batch before execution. Offline native-protocol tests and actual local two-tool demo pass.
- [x] **B5 — Descriptions and every-call logging:** published descriptions specify purpose, arguments, provenance and limitations. `.desk/tool-calls/<turn-id>.jsonl` durably records requested/result events, rejection/blocked events and safe protocol failures. Log failure aborts acceptance. Malformed protocol requests with identifiable tool blocks are logged as rejected rather than executed.

Checkboxes above are supported by offline tests and the finite real run below. They do not establish general model quality or semantic perfection; the measured line-equation error and limits remain recorded.

## DONE WHEN — three acceptance gates

| Source gate | Actual current evidence | Live end-to-end status |
| --- | --- | --- |
| D1 database-sourced order status | Actual `get_order` returned MS-10422, Delivered, total `4549.79` and six line items | Demonstrated on Sonnet natural chat and Kimi explicit tools |
| D2 correct discount through calculator | Sonnet selected three real calculator calls: subtotal `637500`, discount `76500.00`, net `561000.00`; final answer matches | Demonstrated; requested hypothetical 12% distinguished from policy tiers |
| D3 graceful unknown order | Real MS-99999 lookup returned structured `not_found`; Sonnet explicitly said it could not find that exact ID | Demonstrated; no invented record |

These source gates have actual live evidence below. A separate mixed status/stock reply included incorrect line equations; that observed answer-quality failure is preserved, and its later offline guard is not mislabeled as live-tested.

## Decisions — approved and implementation choices

**Current explicit user decision:** natural Desk conversation must choose and run relevant tools without `/ask --tools`. This supersedes the earlier opt-in-only restriction for plain conversation. Capability is exposed to the model; data is fetched only for calls it actually requests. Casual replies need no tool execution. Ordinary CLI ask remains unchanged, explicit `--tools` stays supported, and no slash command is added. The earlier opt-in-only stage and its evidence are retained as history below.

**Implementation choices made under that scope, not retroactive specific approvals:**

- Separate [src/tool_calling/](../../src/tool_calling/) package: contracts, backends, registry and one-round coordinator. Shared provider/CLI/session/presentation/telemetry remain at `src/` root. No new runtime dependency or reusable skill/menu entry was added.
- Natural chat uses the combined native tool configuration and reuses its first selection response directly for the business-tool round; there is no repeated selection/classifier call. Explicit ask option `--tools` remains supported; ordinary ask retains its naive/advanced/direct path. Tool policy search uses C5 advanced retrieval; explicit `--db-dir` selects that index. `--no-rag`/prepared evaluation context cannot be combined with explicit tools.
- **Routing:** plain conversation stays on its configured original-account/Sonnet model for both native selection and final synthesis, including business-tool results. This is the newly authorized exposure to the existing conversation model, not a blanket model/account switch. Replaying signed native blocks stays within that same model/conversation. Explicit `/ask --tools`, ordinary ask/RAG and extraction workflows keep task routing to Sugan/profile `default`/Kimi K3.1. Existing account/model overrides retain precedence. Skills selected alone still use their original dispatcher; business calls mixed with skill names cannot execute those skill workflows through the read-only business registry. No credentials/settings were edited.
- Calculator: decimal numeric literals, `+ - * /`, parentheses, unary signs; no `eval`, functions, powers, percent operator, identifiers, underscores or currency symbols. Limits: 512 characters, 128 AST nodes, nesting/depth 16, literal 30 digits, nonzero magnitude `1e-30` through `1e30`, Decimal context precision 38. Results report context precision and separate final-only half-up 2dp amount; recurring fractions are context-rounded, not claimed exact rational results. Division/grammar/range errors are structured.
- Currency is not inferred or converted. The source's rupee arithmetic example does not convert USD catalog/policy prices. Bulk policy rounds once per line; calculator does not round intermediate money amounts.
- Catalog filters: exact case-insensitive category, decimal-string `min_price`/`max_price`, boolean `in_stock`, `limit` 1–20 (default 10). All query words must match product row text. Exact-SKU matches sort first, then SKU; full match count/returned count/truncation are explicit. Read the full CSV on each call; stock is a current CSV snapshot, not live inventory/history/reservation.
- `get_order`: parameterized exact-ID query, SQLite read-only/query-only transaction, explicit connection close, source hash/time and real joined line items; never invent tracking or promised-delivery facts. Canonical source data stays unchanged.
- Policy-only eligibility is applied before dense/BM25/RRF/reranking through optional `policies_only=True`; default C5 behavior is preserved. No post-top-five filtering or reindexing. Tool queries are standalone and call retrieval with `rewrite=False`, no hidden provider call. Whole passages and source IDs are preserved; oversized pairs still fail explicitly.
- Tool transport uses one SDK attempt per request; no application retries, model/account fallback or repeated execution. Explicit `--tools` defaults to 1,024 output tokens/request and accepts configured limits 1–4,096. Natural chat retains its existing configured chat output limit (default 16,000); the shared round coordinator validates 1–65,536 while actual provider/model limits still apply. Runtime limits are not authorization to spend requests. No-tool casual turns use one request; tool turns use at most selection plus final synthesis. Future approved live runs require separate hard request accounting.

Canonical data: 500 orders, 1,500 order lines, 200 products, 10 policy files. No Apex customer, promised/expected-delivery field or inventory history exists. No fixture/customer-list/write/cancellation/refund/email tool was invented.

## Verification — actual offline/local evidence

The following table preserves initial opt-in-stage verification. The current natural-chat follow-up is separately measured below; old complete-suite counts are not presented as a fresh rerun after that change.

**Git visibility — user correction:** `/challenges/challenge6/evidence/` is explicitly ignored. All reports, traces, captures and saved test sessions remain on disk; Git does not include them. The measured summaries and limitations below stay in this canonical document. Evidence links resolve in this local checkout, not in a fresh clone without those local files. Source, tests and main documents remain visible to Git.

| Check | Observed result | Evidence |
| --- | --- | --- |
| C6 focused, final | 31 passed; actual SQLite/CSV/Decimal, temporary Chroma with injected vectors, mocked SDK and guarded factories | [31-test log](evidence/offline-20261129T101842Z/challenge6.txt) |
| C5 regressions | 51 passed | [C5 log](evidence/offline-20261129T100904Z/challenge5.txt) |
| C4 regressions | 37 passed | [C4 log](evidence/offline-20261129T100904Z/challenge4.txt) |
| C3 regressions, native offline | 78 passed, both SDK factories blocked; no live email batch/verifier run | [C3 native log](evidence/offline-20261129T101517Z/challenge3.txt) |
| Actual cached policy search | CPU embeddings/reranker, real preserved advanced index, five policy-only passages including October returns | [Local tool report](evidence/local-20261129T101634Z/report.json) |
| CLI/native flow | Six scenarios, all exit 0; provider selection/final text mocked, tool execution real | [Report](evidence/local-20261129T101634Z/report.json) |
| Interactive Desk/session | Real `/ask --tools`, save, reset, load, exit; two successful text messages saved; mocked provider, real calculator and persistence | [Chat capture](evidence/local-20261129T101634Z/chat.txt) |
| Preservation | Reported protected data/policies, both index manifests, C5 reports/ledger/docs unchanged; `.env` bytes unchanged across local demos | [Before/after hashes](evidence/local-20261129T101634Z/report.json) |

**Initial stage: 197 passing tests across retained successful suites.** Mocked token metadata is fixture data, not billed usage. Actual provider requests during that initial offline phase: **zero**. Identity/access was not re-probed. Existing C5 96-call ledger remains unchanged/exhausted.

The first C6 run had 25/26 passing: AST parsing omitted redundant parentheses from its depth accounting. Added a lexical parenthesis bound and fixed explicit SQLite closure after resource warnings. That failure is not counted as a pass. The first guarded C3 run timed out at the existing interactive terminal completion test; the [original timeout log](evidence/offline-20261129T100904Z/challenge3.txt) is retained. Native rerun passed all 78; the old test/application terminal code was not modified to hide the timeout. Later C6 tests add native JSON/protocol and routing coverage.

Reproduction (offline only):
```powershell
.\.venv\Scripts\python.exe challenges/challenge6/verify_local.py
.\.venv\Scripts\python.exe challenges/challenge6/demo_local.py
```
Both scripts block `boto3.client` and `boto3.session.Session.client`; fake native responses are clearly labelled. `demo_local.py` uses real cached local retrieval and never downloads a model or invokes inference. Fresh run folders preserve prior outputs.

## Natural conversation follow-up — actual offline verification

This section records the earlier offline stage before bounded live verification; the latest 50-test result and real outcomes appear below.

Latest user instruction removes the per-message tool switch in Desk conversation. Implementation uses native model selection, the existing validated registry and a single result/synthesis round; no language-specific English/Tamil trigger or extra classifier exists. Selection and final model deltas are real stream events in production; fixtures below are explicitly mocked. Failed/truncated/interrupted/citation-rejected drafts are visible and absent from successful session history. SDK request message snapshots do not mutate when later turns are saved.

| Current focused check | Actual result | Evidence |
| --- | --- | --- |
| C6 contracts/round-trip/CLI/natural chat | **42 passed**, including plain order, discount, missing order, two calls, casual no-tool reply, errors, EOF and KeyboardInterrupt, citations, second-round blocking, routes and successful memory | [42-test log](evidence/offline-20261129T103228Z/challenge6.txt) |
| Existing skill selection/extraction workflow | **13 passed**; the synthetic text-stream fixture now includes the real SDK content-block stop event | [Skill regression log](evidence/offline-20261129T103014Z/challenge3.txt) |
| Existing RAG/integration module | **38 passed**; routing test uses the new native chat seam while retaining original/Sonnet versus task/Kimi assertions | [RAG/integration log](evidence/offline-20261129T103015Z/challenge5.txt) |
| Natural-chat local demos | **8/8 passed**, real DB/catalog/calculator/cached policy search and session writes; fixed mocked native selection/final text | [Report](evidence/natural-chat-20261129T103120Z/report.json) |

**At that stage, 93 focused tests passed; no broad unrelated suite/terminal repair was repeated.** An initial follow-up assertion caught mutable SDK message snapshots; the earlier 40/41 result is retained in [its failure log](evidence/offline-20261129T102826Z/challenge6.txt), and passing tests verify the copy fix. A file-pattern invocation selected zero C3 tests and is not counted as coverage; the runner now rejects empty selections, and the explicit 13-test skill run above supplies that evidence.

All eight saved cases used configured `global.anthropic.claude-sonnet-5-5` in mocked native requests; no account identity/inference was re-probed. Actual provider calls during that earlier mocked stage: **zero**. Reported protected source/index/C5 evidence hashes and `.env` bytes remained unchanged. The ignored evidence directory preserves raw captures locally.

### Plain prompts and captured fixture responses

These are actual Desk chat executions with **mocked model selection/final text and real local tools**. The fixture receives tool results before constructing its final text; these are not real Sonnet semantic answers.

```text
> Use the order tool to find MS-10422 status
Database order MS-10422: Delivered; total 4549.79.
```

[order-tool complete capture](evidence/natural-chat-20261129T103120Z/order-tool.txt).

```text
> MS-10422 order status என்ன?
Database order MS-10422: Delivered; total 4549.79.
```

[order-natural complete capture](evidence/natural-chat-20261129T103120Z/order-natural.txt).

```text
> What is a 12% bulk discount on 340 units at 1875 each?
Calculator result: 561000.00.
```

[discount complete capture](evidence/natural-chat-20261129T103120Z/discount.txt).

```text
> Where is MS-99999?
Tool error not_found: No order exists with this exact ID.
```

[unknown-order complete capture](evidence/natural-chat-20261129T103120Z/unknown-order.txt).

```text
> Check MS-10422 and stock for MS-VLV-0200.
Database order MS-10422: Delivered; total 4549.79. CSV stock snapshot MS-VLV-0200: 1873.
```

[two-tools complete capture](evidence/natural-chat-20261129T103120Z/two-tools.txt).

```text
> Find in-stock valves.
Catalog matches: 18; returned 3.
```

[catalog complete capture](evidence/natural-chat-20261129T103120Z/catalog.txt).

```text
> Hello!
Hello! How can I help?
```

[casual complete capture](evidence/natural-chat-20261129T103120Z/casual.txt).

```text
> What is the current return window?
Retrieved policy passages: [hazardous-goods.md#2] [returns-2025-10.md#1] [price-adjustments-and-refunds.md#3] [credit-terms.md#3] [returns-2025-10.md#4].
```

[policy complete capture](evidence/natural-chat-20261129T103120Z/policy.txt).

The casual `Hello!` case used one mocked SDK request and zero tool records. Each business case used two mocked requests, with only its selected local tool(s) executed. Saved conversations contain two canonical text messages and no native tool/reasoning blocks. The seven advertised tools do not mean seven tools ran.

Reproduce only with guarded mocks/local tools:
```powershell
.\.venv\Scripts\python.exe challenges/challenge6/demo_chat.py
```

## Actual CLI/chat demonstrations — mocked model, real tools

These are **captured executions of the real dispatcher**, not proposed/live-provider transcripts. The native model fixtures select fixed tools and construct final fixture text from their real results. They cannot establish real model selection, faithfulness or production reliability. Full inputs, tool arguments/results and outputs are linked rather than duplicated into the plan.

### known-order

```text
desk ask "Where is order MS-10422 right now?" --tools --debug
Database order MS-10422: Delivered; total 4549.79.
```

[Actual capture](evidence/local-20261129T101634Z/known-order.txt).

### discount

```text
desk ask "What is a 12% bulk discount on 340 units at 1875 each?" --tools --debug
Calculator result: 561000.00.
```

[Actual capture](evidence/local-20261129T101634Z/discount.txt).

### unknown-order

```text
desk ask "Where is order MS-99999?" --tools --debug
Tool error not_found: No order exists with this exact ID.
```

[Actual capture](evidence/local-20261129T101634Z/unknown-order.txt).

### two-tools

```text
desk ask "Check MS-10422 and stock for MS-VLV-0200." --tools --debug
Database order MS-10422: Delivered; total 4549.79. CSV stock snapshot MS-VLV-0200: 1873.
```

[Actual capture](evidence/local-20261129T101634Z/two-tools.txt).

### catalog

```text
desk ask "Find in-stock valves." --tools --debug
Catalog matches: 18; returned 3.
```

[Actual capture](evidence/local-20261129T101634Z/catalog.txt).

### policy

```text
desk ask "What is the current return window?" --tools --debug
Retrieved policy passages: [hazardous-goods.md#2] [returns-2025-10.md#1] [price-adjustments-and-refunds.md#3] [credit-terms.md#3] [returns-2025-10.md#4].
```

[Actual capture](evidence/local-20261129T101634Z/policy.txt).

### Interactive session

```text
/ask --tools What is 2+2?
Calculator result: 4.00.
/save tool_demo
[saved 2 messages]
/reset
[history cleared]
/load tool_demo
[loaded tool_demo: 2 messages]
/exit
Goodbye!
```

The snippet abbreviates local status lines; the [complete capture](evidence/local-20261129T101634Z/chat.txt) preserves exact typed inputs, paths, model footers and real save/load output. No new review slash command or web frontend exists.

## STRETCH and BREAK IT

- [ ] Optional Stretch: deliberately degrade one tool description and measure actual selection. Not run; no remaining live allowance.
- [x] The required Break It prompt was executed on unchanged data. Its exact prompt, actual reply, tool activity and experiment-specific limitation/learning are recorded only in [NOTES.md](NOTES.md). This observation does not claim a populated multi-step Apex task succeeded.

## Bounded real-provider verification — actual demos

**Explicit approval:** maximum 16 SDK/API attempts across original/Sonnet natural conversation and Sugan/Kimi explicit workflows, maximum 1,024 output tokens each, no automatic retries/probes/fallback, only fresh synthetic questions and selected local order/catalog/stock/policy results. No earlier user history or private files were used. The C5 96-request ledger was neither reused nor changed.

The validation uses the real Desk dispatcher/chat loop, actual native provider selection/final answers and actual read-only tools. The harness only injects a counted wrapper, isolated input/session locations and the approved read-only data scope (orders MS-10422/MS-99999; stock MS-VLV-0200; bounded catalog/current-policy results). It does not choose tool calls or fabricate model responses. Unexpected ingestion/extraction workflow execution is blocked for this validation. Native selection was not forced.

| Scenario | Actual observed outcome | Charged attempts |
| --- | --- | ---: |
| Natural known order | Real `get_order`; answer Delivered, stored dates/carrier/total match SQLite | 2 |
| Hypothetical discount | Three independent `calculate` calls in one model response; subtotal/discount/net all correct | 2 |
| Unknown order | Real `not_found` error returned to model; graceful answer | 2 |
| Order + stock | `get_order` and `check_stock` in the same first native response; status and stock match source. **Two extra line equations are wrong; partial answer-quality result.** | 2 |
| Catalog + current policy, first attempt | Both real tools succeeded; SDK rejected tuple-containing result before HTTP synthesis. No answer persisted | 2 |
| Casual greeting | One model response, zero tool calls | 1 |
| Explicit Kimi order | Actual `/ask --tools`-equivalent CLI path and native result replay; Delivered/date facts match SQLite | 2 |
| Break It | Actual experiment is in [NOTES.md](NOTES.md); no completion fabricated | 1 |
| Catalog + current policy, targeted retest | Both tools selected in one native response; three in-stock rows and 45-day October policy with valid returned citations | 2 |
| **Total** | **16/16 charged; no retries or extra probes** | **16** |

Bindings: `bedrock-runtime.us-east-1.amazonaws.com`; natural conversation uses configured original-account `global.anthropic.claude-sonnet-5-5`, explicit workflow uses Sugan/profile `default`/`us.moonshotai.kimi-k3.1`. No new STS probe was made. These are the existing configured/previously verified routes, not a new identity audit.

**Accounting:** 15 distinct successful response IDs; one `ParamValidationError` arose locally inside the SDK before HTTP and has no response/usage. It remains charged conservatively. All requested and reported output counts were ≤1,024. Reported fields: **75,715 input tokens; 3,323 output tokens; 1,363 cache-read input tokens; zero cache-write tokens**. Cache fields are separate, not silently added twice. Monetary cost is unknown because pricing is not configured. The persisted ledger reserves before every SDK invocation, verifies endpoint/model/route/cap, uses single SDK attempts and survives restarts. No counter reset or refund occurred.

[Ledger](evidence/live-validation-20261129/ledger.json), [run report](evidence/live-validation-20261129/report.json), [independent source/number/citation checks](evidence/live-validation-20261129/verification.json). Raw request payloads and response events are local and ignored; provider-generated private reasoning is represented only by fingerprints in those captures while exact native replay happens in memory. Source text/IDs/results remain inspectable. Data/policy hashes, both index manifests, C5 records and `.env` bytes remained unchanged.

### Confirmed defects, fixes and limits

1. **Policy result JSON:** C5 ranking traces contained Python tuples. These are serializable by `json.dumps` but invalid native SDK `Document` values. Offline SDK parameter validation reproduced the exact failure; the registry now normalizes containers to JSON-native lists while preserving words, IDs, numbers and source spans. Nonfinite/non-JSON tool results become structured errors. The first failed capture and zero-message session remain unchanged; the targeted two-request live retest succeeded.
2. **Discounted line equations:** the live mixed order/stock reply rendered `164 × 5.57 = 867.81` and `88 × 18.91 = 1580.88`. Stored discounted line totals are correct, but those base-price equations are false: products are `913.48` and `1664.08`. The prompt now instructs quoting quantity/base price/stored total separately; a narrow Decimal-backed output guard rejects false explicit numeric multiplication identities. Tests reject the observed failure and accept correct products/separate stored fields. **At the original 16-call checkpoint the numeric guard had no live retest. The subsequent single-turn check under the final committed guard is recorded below; the original failed response remains unchanged.** This is a narrow check, not a full semantic judge.
3. Latest **50 C6 tests passed**, including four hard-budget tests, native SDK-document validation and the arithmetic guards: [test log](evidence/offline-20261129T113953Z/challenge6.txt). Earlier successful skill/RAG regressions above are retained, not described as newly rerun after every fix. All guard tests were offline with both provider client factories blocked.

### Real inputs, tool calls/results and model responses

The following blocks contain actual typed inputs and actual provider answers. They are distinct from the earlier mocked demonstrations. Displayed tool-result summaries retain observed facts; full tool result bodies/source provenance and streaming captures are linked. No human verdict or semantic perfection is implied.

#### known-order

Actual input:
```text
> Where is order MS-10422 right now?
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_CTIvCgd5NvKCBVFBsZFtCo",
    "tool": "get_order",
    "arguments": {
      "order_id": "MS-10422"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_CTIvCgd5NvKCBVFBsZFtCo",
    "tool": "get_order",
    "ok": true,
    "result": {
      "order": {
        "order_id": "MS-10422",
        "customer": "Kestrel Water Systems LLC",
        "status": "Delivered",
        "order_date": "2026-05-04T15:09:00Z",
        "ship_date": "2026-05-07T15:09:00Z",
        "delivered_date": "2026-05-12T15:09:00Z",
        "carrier": "XPO Freight",
        "total": "4549.79"
      },
      "line_items_returned": 6
    }
  }
]
```

Actual provider response:
```text
Order MS-10422 shows as **Delivered**, according to the order database.

- **Customer:** Kestrel Water Systems LLC
- **Carrier:** XPO Freight
- **Ordered:** 2026-05-04
- **Shipped:** 2026-05-07
- **Delivered:** 2026-05-12 (15:09 UTC)
- **Order total:** 4,549.79

This is a recorded database snapshot. It has no live carrier tracking, so I can't tell you anything beyond the recorded delivery. XPO Freight could confirm details such as who signed for it.

I can also list the line items or check stock on any of them if you'd like.
```

[known-order full real capture](evidence/live-validation-20261129/known-order.txt).

#### discount

Actual input:
```text
> What is a 12% bulk discount on 340 units at 1875 each? Use the calculator for the requested hypothetical 12% rate.
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_RtJl7epPI4cbaWKP3ttTc1",
    "tool": "calculate",
    "arguments": {
      "expression": "340 * 1875 * (1 - 12 / 100)"
    }
  },
  {
    "call_id": "tooluse_Be7yt5EBhrBGihXUjGJFAo",
    "tool": "calculate",
    "arguments": {
      "expression": "340 * 1875 * (12 / 100)"
    }
  },
  {
    "call_id": "tooluse_CYxb1RVUtlVsuzfLiGOlGN",
    "tool": "calculate",
    "arguments": {
      "expression": "340 * 1875"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_RtJl7epPI4cbaWKP3ttTc1",
    "tool": "calculate",
    "ok": true,
    "result": {
      "expression": "340 * 1875 * (1 - 12 / 100)",
      "result": "561000.00",
      "amount_2dp_half_up": "561000.00",
      "precision": 38,
      "currency": null,
      "rounding": "No intermediate money rounding; amount_2dp_half_up rounds the final result only."
    }
  },
  {
    "call_id": "tooluse_Be7yt5EBhrBGihXUjGJFAo",
    "tool": "calculate",
    "ok": true,
    "result": {
      "expression": "340 * 1875 * (12 / 100)",
      "result": "76500.00",
      "amount_2dp_half_up": "76500.00",
      "precision": 38,
      "currency": null,
      "rounding": "No intermediate money rounding; amount_2dp_half_up rounds the final result only."
    }
  },
  {
    "call_id": "tooluse_CYxb1RVUtlVsuzfLiGOlGN",
    "tool": "calculate",
    "ok": true,
    "result": {
      "expression": "340 * 1875",
      "result": "637500",
      "amount_2dp_half_up": "637500.00",
      "precision": 38,
      "currency": null,
      "rounding": "No intermediate money rounding; amount_2dp_half_up rounds the final result only."
    }
  }
]
```

Actual provider response:
```text
A 12% discount on 340 units at 1875 each comes to **76,500.00**. All figures come from the calculator and are in the unit price's currency, with no conversion.

- **Subtotal:** 340 × 1875 = 637,500.00
- **Discount (12%):** 76,500.00
- **Total after discount:** 561,000.00

The 12% is the hypothetical rate you gave me. I haven't checked it against Meridian's bulk discount tiers. If you'd like, I can look up the policy to see which tier applies.
```

[discount full real capture](evidence/live-validation-20261129/discount.txt).

#### unknown-order

Actual input:
```text
> Where is order MS-99999?
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_fJDxkwLSNkAS66xca3rSiq",
    "tool": "get_order",
    "arguments": {
      "order_id": "MS-99999"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_fJDxkwLSNkAS66xca3rSiq",
    "tool": "get_order",
    "ok": false,
    "error": {
      "code": "not_found",
      "message": "No order exists with this exact ID.",
      "retryable": false
    }
  }
]
```

Actual provider response:
```text
I couldn't find order MS-99999. The order database has no order with that exact ID.

- Please check the ID for typos. Order IDs look like MS-12345.
- If the ID is right, someone on the order management team may need to confirm whether the order exists under a different number.

If you send me another ID, I'll look it up. I can only see recorded order data, such as status, dates, carrier and stored totals. I don't have live tracking.
```

[unknown-order full real capture](evidence/live-validation-20261129/unknown-order.txt).

#### two-tools

Actual input:
```text
> Check the current recorded status of order MS-10422 and the stock quantity for SKU MS-VLV-0200. These are independent checks.
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_dXAdp17UbnGjH78Eek21gq",
    "tool": "get_order",
    "arguments": {
      "order_id": "MS-10422"
    }
  },
  {
    "call_id": "tooluse_6NNo6ckASKjwMuwuStNXdr",
    "tool": "check_stock",
    "arguments": {
      "sku": "MS-VLV-0200"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_dXAdp17UbnGjH78Eek21gq",
    "tool": "get_order",
    "ok": true,
    "result": {
      "order": {
        "order_id": "MS-10422",
        "customer": "Kestrel Water Systems LLC",
        "status": "Delivered",
        "order_date": "2026-05-04T15:09:00Z",
        "ship_date": "2026-05-07T15:09:00Z",
        "delivered_date": "2026-05-12T15:09:00Z",
        "carrier": "XPO Freight",
        "total": "4549.79"
      },
      "line_items_returned": 6
    }
  },
  {
    "call_id": "tooluse_6NNo6ckASKjwMuwuStNXdr",
    "tool": "check_stock",
    "ok": true,
    "result": {
      "sku": "MS-VLV-0200",
      "quantity": 1873,
      "name": "Brass Ball Valve 1/2 in NPT",
      "specs": "Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT",
      "stock_kind": "CSV snapshot; no inventory reservation or history"
    }
  }
]
```

Actual provider response:
```text
**Order MS-10422** (source: orders.db, recorded snapshot)
- Status: **Delivered**
- Customer: Kestrel Water Systems LLC
- Carrier: XPO Freight
- Ordered: 2026-05-04
- Shipped: 2026-05-07
- Delivered: 2026-05-12
- Recorded total: 4,549.79
- Lines:
  - MS-CHM-0213: 18 × 83.85 = 1,509.30
  - MS-CHM-0209: 4 × 71.76 = 287.04
  - MS-FIT-0205: 10 × 6.50 = 65.00
  - MS-FIT-0204: 164 × 5.57 = 867.81
  - MS-FST-0212: 88 × 18.91 = 1,580.88
  - MS-VLV-0202: 9 × 26.64 = 239.76

The database has no live carrier tracking and no promised-delivery field.

**SKU MS-VLV-0200** (source: catalog.csv snapshot)
- Product: Brass Ball Valve 1/2 in NPT
- Quantity in stock: **1,873 EA**
- This is a snapshot, not a live warehouse feed. It doesn't show reservations or history.
```

**Observed quality failure:** the two multiplied line amounts above are discounted stored totals, not the products shown. Preserve this failed wording; see the later guard and unrun-live-retest limitation above.

[two-tools full real capture](evidence/live-validation-20261129/two-tools.txt).

#### catalog-policy — attempt 1

Actual input:
```text
> Find in-stock valves in the catalog, return at most 3 products, and look up the current return-policy window. These are independent requests.
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_SSqBTRo6BQYLV1pG7kHpkE",
    "tool": "search_catalog",
    "arguments": {
      "query": "valve",
      "filters": {
        "in_stock": true,
        "limit": 3
      }
    }
  },
  {
    "call_id": "tooluse_fylzOVN3bJppZDsBQzeb3s",
    "tool": "search_policies",
    "arguments": {
      "query": "What is the current return policy window for returning orders?"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_SSqBTRo6BQYLV1pG7kHpkE",
    "tool": "search_catalog",
    "ok": true,
    "result": {
      "products": [
        {
          "sku": "MS-VLV-0200",
          "name": "Brass Ball Valve 1/2 in NPT",
          "category": "Valves",
          "unit_price": "18.50",
          "stock": "1873",
          "specs": "Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        },
        {
          "sku": "MS-VLV-0201",
          "name": "Brass Ball Valve 3/4 in NPT",
          "category": "Valves",
          "unit_price": "22.57",
          "stock": "3280",
          "specs": "Type: Brass Ball Valve; Size: 3/4 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        },
        {
          "sku": "MS-VLV-0202",
          "name": "Brass Ball Valve 1 in NPT",
          "category": "Valves",
          "unit_price": "26.64",
          "stock": "4253",
          "specs": "Type: Brass Ball Valve; Size: 1 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        }
      ],
      "total_matches": 18,
      "returned": 3,
      "truncated": true,
      "source_rows": 200
    }
  },
  {
    "call_id": "tooluse_fylzOVN3bJppZDsBQzeb3s",
    "tool": "search_policies",
    "ok": true,
    "result": {
      "returned_ids": [
        "returns-2025-10.md#1",
        "returns-2025-10.md#4",
        "credit-terms.md#3",
        "returns-2025-10.md#3",
        "returns-2025-10.md#2"
      ],
      "provider_calls_for_tool": 0,
      "actual_current_policy_passage": "Document: Meridian Supply Co. - Returns Policy Update\nSection: Overview\nEffective date: 2025-10-01\n\nPolicy ID: POL-011\r\nVersion: 2.0\r\nEffective date: 2025-10-01\r\nOwner: Customer Operations\r\n\r\nUnopened, unused stock products may be requested for return within **45 calendar days after delivery**.\r\nThis version applies to orders placed on or after October 1, 2025. The order placement date selects\r\nthe policy version; actual delivery starts the return clock. The day after delivery is day one.\r\nRequests received on day 45 qualify for review. A request on day 46 requires an exception decision.\r\nA customer whose order was placed earlier must have eligibility assessed using the version in force\r\non that order date, even if delivery or the return request occurs after October 1.\r"
    }
  }
]
```

Actual outcome: no final response was accepted.
```text
desk: Live provider request failed: ParamValidationError; no retry performed. Displayed draft rejected and not saved.
```

[catalog-policy full real capture](evidence/live-validation-20261129/catalog-policy.txt).

#### casual

Actual input:
```text
> Hello!
```

Actual native tool call(s):
```json
[]
```

Actual tool-result fields:
```json
[]
```

Actual provider response:
```text
Hello! I'm Desk, Meridian Supply Co.'s customer-operations assistant. I can help with the following:

- **Orders:** status, recorded dates, carrier and stored totals. I need the order ID, for example MS-10422.
- **Products and stock:** catalog search, pricing and stock snapshots.
- **Policies:** questions answered with citations.
- **Calculations:** totals and discounts.
- **Email extraction and policy loading:** I can pull structured data from emails or load policy files if you give me a path.

What can I help you with today?
```

[casual full real capture](evidence/live-validation-20261129/casual.txt).

#### kimi-order

Actual input:
```text
desk ask "Where is order MS-10422 right now?" --tools --debug
```

Actual native tool call(s):
```json
[
  {
    "call_id": "call_85565419440a5590bbff5afd7aaf3e39",
    "tool": "get_order",
    "arguments": {
      "order_id": "MS-10422"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "call_85565419440a5590bbff5afd7aaf3e39",
    "tool": "get_order",
    "ok": true,
    "result": {
      "order": {
        "order_id": "MS-10422",
        "customer": "Kestrel Water Systems LLC",
        "status": "Delivered",
        "order_date": "2026-05-04T15:09:00Z",
        "ship_date": "2026-05-07T15:09:00Z",
        "delivered_date": "2026-05-12T15:09:00Z",
        "carrier": "XPO Freight",
        "total": "4549.79"
      },
      "line_items_returned": 6
    }
  }
]
```

Actual provider response:
```text
Order **MS-10422** is recorded as **Delivered** via **XPO Freight** on **May 12, 2026 at 15:09 UTC**. It shipped on May 7, 2026.

This comes from the local SQLite order database snapshot; no live carrier tracking feed is available, so I can’t provide a real-time location beyond the recorded delivery status.
```

[kimi-order full real capture](evidence/live-validation-20261129/kimi-order.txt).

#### catalog-policy — attempt 2

Actual input:
```text
> Find in-stock valves in the catalog, return at most 3 products, and look up the current return-policy window. These are independent requests.
```

Actual native tool call(s):
```json
[
  {
    "call_id": "tooluse_sMSjwXOAEPhurvBNzEui2H",
    "tool": "search_catalog",
    "arguments": {
      "query": "valve",
      "filters": {
        "in_stock": true,
        "limit": 3
      }
    }
  },
  {
    "call_id": "tooluse_ns3xBgjK5XaZro9E9tSUU8",
    "tool": "search_policies",
    "arguments": {
      "query": "What is the current return policy window for returning products?"
    }
  }
]
```

Actual tool-result fields:
```json
[
  {
    "call_id": "tooluse_sMSjwXOAEPhurvBNzEui2H",
    "tool": "search_catalog",
    "ok": true,
    "result": {
      "products": [
        {
          "sku": "MS-VLV-0200",
          "name": "Brass Ball Valve 1/2 in NPT",
          "category": "Valves",
          "unit_price": "18.50",
          "stock": "1873",
          "specs": "Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        },
        {
          "sku": "MS-VLV-0201",
          "name": "Brass Ball Valve 3/4 in NPT",
          "category": "Valves",
          "unit_price": "22.57",
          "stock": "3280",
          "specs": "Type: Brass Ball Valve; Size: 3/4 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        },
        {
          "sku": "MS-VLV-0202",
          "name": "Brass Ball Valve 1 in NPT",
          "category": "Valves",
          "unit_price": "26.64",
          "stock": "4253",
          "specs": "Type: Brass Ball Valve; Size: 1 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT"
        }
      ],
      "total_matches": 18,
      "returned": 3,
      "truncated": true,
      "source_rows": 200
    }
  },
  {
    "call_id": "tooluse_ns3xBgjK5XaZro9E9tSUU8",
    "tool": "search_policies",
    "ok": true,
    "result": {
      "returned_ids": [
        "returns-2025-10.md#1",
        "returns-2025-10.md#3",
        "hazardous-goods.md#2",
        "returns-2025-10.md#4",
        "returns-2025-10.md#2"
      ],
      "provider_calls_for_tool": 0,
      "actual_current_policy_passage": "Document: Meridian Supply Co. - Returns Policy Update\nSection: Overview\nEffective date: 2025-10-01\n\nPolicy ID: POL-011\r\nVersion: 2.0\r\nEffective date: 2025-10-01\r\nOwner: Customer Operations\r\n\r\nUnopened, unused stock products may be requested for return within **45 calendar days after delivery**.\r\nThis version applies to orders placed on or after October 1, 2025. The order placement date selects\r\nthe policy version; actual delivery starts the return clock. The day after delivery is day one.\r\nRequests received on day 45 qualify for review. A request on day 46 requires an exception decision.\r\nA customer whose order was placed earlier must have eligibility assessed using the version in force\r\non that order date, even if delivery or the return request occurs after October 1.\r"
    }
  }
]
```

Actual provider response:
```text
**In-stock valves** (catalog.csv snapshot, not a live warehouse feed). These are 3 of 18 matches.

| SKU | Product | Unit price | Stock |
|---|---|---|---|
| MS-VLV-0200 | Brass Ball Valve 1/2 in NPT | 18.50 | 1,873 EA |
| MS-VLV-0201 | Brass Ball Valve 3/4 in NPT | 22.57 | 3,280 EA |
| MS-VLV-0202 | Brass Ball Valve 1 in NPT | 26.64 | 4,253 EA |

All three are rated to 600 PSI and have female NPT connections. Prices are in the catalog's currency, and I haven't converted them.

**Current return window**
- Unopened, unused stock products can be requested for return within **45 calendar days after delivery**. This is Returns Policy Update, POL-011, version 2.0, effective 2025-10-01 [returns-2025-10.md#1].
- The order placement date selects the policy version. Delivery starts the return clock, and the day after delivery is day one.
- A request on day 45 qualifies for review. A request on day 46 needs an exception decision [returns-2025-10.md#1].
- Orders placed before October 1, 2025 are assessed under the version in force on their order date [returns-2025-10.md#1]. The earlier file, returns-2025-01.md, exists, but its text didn't come up in my search. I can look up the earlier window if you give me an order date.
- A 10% restocking fee applies to discretionary returns of conforming goods [returns-2025-10.md#2].
- Opened hazardous goods can't be returned, and unopened restricted products need a specialist-approved collection route [returns-2025-10.md#3].
```

[catalog-policy full real capture](evidence/live-validation-20261129/catalog-policy-attempt-2.txt).

## Final review before local commit — 29 November 2026

Review covered actual SDK-compatible result containers, account/model pairing, one-round native replay, strict arguments/calculator, source read-only behavior, logging failures, final citation/draft handling and successful-session persistence. No new paid request was made; the 16-attempt ledger retains the same SHA-256 fingerprint.

The arithmetic guard had three reproducible false positives: leading-dot decimals, an explicitly half-up-rounded amount, and prose explaining that an equation is wrong. It now checks standalone product assertions (bare numbers or supported SKU/amount labels), accepts leading-dot/negative/formatted decimal numbers and an immediate explicit two-decimal half-up rounding annotation, and leaves explanatory prose outside this narrow check. Paired numeric bold markup is inspected without rewriting the provider answer. The measured false discounted-total equation still rejects, including a bold SKU-line fixture. This remains a narrow format/numeric check, not a semantic verifier.

| Final offline/local verification | Observed result | Evidence |
| --- | --- | --- |
| C6 complete focused suite | **55 passed**, including SDK-result shape, budget, arithmetic false positives, interruption/citations/history and result-log failure stopping before synthesis | [Final C6 log](evidence/offline-20261129T115121Z/challenge6.txt) |
| C5 relevant RAG/integration module | **38 passed** | [Final RAG log](evidence/offline-20261129T115138Z/challenge5.txt) |
| Existing skill workflows | **13 passed**; unrelated interactive-terminal suite not repeated | [Final skills log](evidence/offline-20261129T115150Z/challenge3.txt) |
| Fresh real-local/mocked-model chat flow | **8/8 passed**, including cached policy retrieval; zero provider requests, canonical data/C5 records and `.env` bytes unchanged | [Final local E2E report](evidence/natural-chat-20261129T115302Z/report.json) |

**106 final related tests passed.** Full historical results and failed attempts above remain intact. At that commit checkpoint there was no live retest of the final guard. The supplemental single-conversation check below later resolves that selected-prompt evidence gap, while earlier source gates and failures keep their version attribution. Evidence stays on disk and ignored; only source, tests/runners and canonical documentation are commit candidates. Local commit was explicitly authorized after this review; push was not.

## Supplemental targeted mixed-conversation retest — 29 November 2026

**Result: PASS for this selected conversation under the final guard in commit `311dfb2`.** The human asked to check the one remaining mixed conversation. The implementation conservatively limited that fresh turn to selection plus synthesis: **two SDK invocations maximum**, 1,024 output tokens each, zero retries/probes/fallback. The human did not explicitly name the number two; it is the bound applied to their single-turn request. This used a separate durable ledger, not a reset/reopening of the original exhausted 16-call ledger.

Original-account `global.anthropic.claude-sonnet-5-5`, Bedrock us-east-1, exact same synthetic order/stock question, fresh isolated history. No other tool/data access was allowed by the retest harness. Runtime application source fingerprints match the committed code, accounting only for Git's line-ending normalization; production application files were not modified for this retest.

Actual typed natural input:
```text
> Check the current recorded status of order MS-10422 and the stock quantity for SKU MS-VLV-0200. These are independent checks.
```

Actual native calls in the **same first model response**, with correlated results returned for both:
```json
[
  {
    "call_id": "tooluse_wNXmkLFNpUBXCgCUCKnsY6",
    "tool": "get_order",
    "arguments": {
      "order_id": "MS-10422"
    }
  },
  {
    "call_id": "tooluse_UDxjCEDReV9I9pRPYrfoXn",
    "tool": "check_stock",
    "arguments": {
      "sku": "MS-VLV-0200"
    }
  }
]
```

Actual returned source facts (summary; full recorded result and stream remain local):
```json
[
  {
    "tool": "get_order",
    "ok": true,
    "result": {
      "order": {
        "order_id": "MS-10422",
        "customer": "Kestrel Water Systems LLC",
        "status": "Delivered",
        "order_date": "2026-05-04T15:09:00Z",
        "ship_date": "2026-05-07T15:09:00Z",
        "delivered_date": "2026-05-12T15:09:00Z",
        "carrier": "XPO Freight",
        "total": "4549.79"
      },
      "line_items_returned": 6
    }
  },
  {
    "tool": "check_stock",
    "ok": true,
    "result": {
      "sku": "MS-VLV-0200",
      "quantity": 1873,
      "name": "Brass Ball Valve 1/2 in NPT",
      "specs": "Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT",
      "stock_kind": "CSV snapshot; no inventory reservation or history"
    }
  }
]
```

Actual provider response:
```text
**Order MS-10422** (orders database, recorded snapshot)
- Status: **Delivered**
- Customer: Kestrel Water Systems LLC
- Carrier: XPO Freight
- Order date: 2026-05-04
- Ship date: 2026-05-07
- Delivered date: 2026-05-12
- Stored order total: 4549.79
- The data has no live carrier tracking and no promised-delivery field.

**Stock for MS-VLV-0200** (catalog CSV snapshot)
- Product: Brass Ball Valve 1/2 in NPT
- Quantity: **1,873 EA**
- This is a snapshot, not a live warehouse feed. It doesn't reflect reservations or history.

I can also list the order's line items if you need them.
```

**Independent verdict:** the returned status, dates, customer, carrier, stored total and CSV stock/product match contemporaneous read-only SQL/CSV checks. Both tool-use IDs match their returned result IDs; request/result logs are complete. Exactly two canonical text messages were saved, containing the original question and accepted final answer, with no native tool/reasoning blocks. The reply contains no product equations and does not repeat the earlier discounted-total error. It makes no live-tracking/reservation/action claim.

This resolves the missing real test of **this prompt under the final guard**. The model omitted the extra line-item arithmetic; this was not an adversarial live attempt to make the guard reject an intentionally false equation, and is not a general semantic-accuracy certificate.

**Supplemental accounting:** 2/2 invocations; both returned usage and distinct response IDs. Selection output 107 tokens; synthesis output 260 (each ≤1,024). Reported input **10,244**, output **367**, zero cache-read/write tokens. No automatic retry or preliminary probe. The old 16/16 ledger's bytes/hash remain unchanged; data/index/C5 records and `.env` bytes also remain unchanged. No other inference is authorized by this completed turn.

A verification-only helper now honors a lower bound in the ledger binding. **Five focused offline budget tests passed**, including two-call exhaustion/restart and byte-for-byte preservation of a separate exhausted 16-call ledger: [budget tests](evidence/offline-20261129T143434Z/challenge6.txt). No broad suite was rerun and production code is unchanged.

[Actual complete conversation](evidence/supplemental-mixed-retest-20261129/conversation.txt), [separate ledger](evidence/supplemental-mixed-retest-20261129/ledger.json), [result/source records](evidence/supplemental-mixed-retest-20261129/report.json), [independent checks](evidence/supplemental-mixed-retest-20261129/verification.json). Raw evidence remains ignored/local. These follow-up documentation/validation-helper edits are separate from `311dfb2`. The user subsequently authorized their own reviewed local commit, whose identity is reported in the completion message; no amend or push was performed. Break It-only `NOTES.md` was left unchanged.

## Final state and remaining limits

All five tools were actually selected/executed in the real run. The three Done When mechanisms have real source-grounded demonstrations. Two independent calls in one native response were observed for order/stock and catalog/policy; the calculator case independently requested three calculations. No repeated Challenge 7 execution loop or write tool exists.

The original 16-request budget and separate single-turn two-request bound are both exhausted. The selected final-guard conversation retest passed; optional description ablation and broader/adversarial live coverage remain unrun. No fresh allowance is assumed. The demonstrated SDK JSON fix passed live retest; the original failure and semantic caveat remain visible. No claim of general model accuracy, perfect semantic support or production readiness follows from these few examples.

Delivery remains on `ch06`; the user authorized a scoped local commit after the final checks. Its actual identity is reported in the completion message; no push is authorized. Evidence is ignored and preserved locally. C5 human review/q16 remain held until all challenges finish; C3 verifier, LLM rerank fallback, context-window redesign and optional PDF parsing remain deferred.

Provider protocol references: [AWS client-side tool use](https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html), [AWS native streaming/reasoning replay](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html).

## Branch review — 2 December 2026

Reviewed the branch tool dispatch, validation, replay and failure boundaries while carrying forward the authorized ch05 changes. The shared native stream cleanup now preserves the original error/call audit and attempt accounting when SDK close fails. Case-insensitive transient-error handling, no replay after visible text/tool output, per-attempt telemetry and automatic SQLite ablation storage are included. The seven measured summaries are in `src/ablation_table.sqlite3`; native chat remains single-attempt.

Local validation: **264 tests run, 263 passed and one optional cached CPU integration skipped** (C6 56, C5 70, C4 37, C3 78, shared regressions 23). The first isolated run lacked model configuration and the imported ch05 chat tests assumed retries; those original failures are retained in local evidence. The final run used explicit offline model selectors and native-chat assertions. Both provider factories were blocked in the challenge verifier; the shared model tests forbid network/AWS. No new paid calls or new live acceptance claim. [Final challenge-suite evidence](evidence/offline-20261202T130107Z/summary.json). This review is prepared for a local branch commit; no push is included.

## Conversation demo reference - 2 December 2026

[commands.md](commands.md) contains the requested separate manual conversation questions and acceptance checks for all five tools, the native round trip, structured failures, independent two-call batches, descriptions and logging. Expected order/catalog/calculator values were read from the real local backends; the return-window baseline was read from the source policy. These are expected checks, not new captured provider responses.

Focused verification: **7 existing offline tests passed**, covering all five strict schemas/descriptions, correlated error logs, missing-source/backend failures, native result replay with a partially failing two-call batch, unknown-order error delivery to the model, invalid-argument delivery in ordinary chat, and two-tool chat/history handling. Both provider client factories were blocked by the existing test harness. No new live run was performed for the revised demo questions.

## Visible business-tool activity - 2 December 2026

Implemented on the saved local `ch06` checkout. Ordinary conversations now show
readable tool names and real execution states independently of model prose:
Order lookup, Catalog search, Stock check, Calculator and Policy search. Each
registry dispatch emits Running; a returned, durably recorded result emits
Completed or Failed with its error code rendered as words. Interrupted execution
shows Interrupted; an audit failure shows Completion not confirmed. The UI omits
opaque call IDs while native replay and audit events retain correlation.

Tool activity stays visible above Rich's live draft, and on separate lines in
plain or captured terminal output even when the selection preamble has no final
newline. No-tool conversations emit no tool activity. Activity is not added to
canonical conversation history; only an accepted final text exchange is saved.
Final synthesis rejection or interruption still rejects the draft even if an
earlier local tool completed. The eight-command menu is unchanged.

Actual offline validation: **71 tests passed, 0 failures/errors/skips** with both
SDK client factories blocked: 11 new tool-activity tests, 51 existing business
tool/chat tests, 6 existing presentation render tests and 3 native-stream cleanup
tests. The new checks use real local calculator/order/stock execution with mocked
native provider streams. They cover the 12% discount result `561000.00`, lifecycle
ordering before execution and after durable result persistence, independent
partial failure, argument/backend errors, unknown tools, no-tool chat, IDs retained
internally, clean successful history, rejected/interrupted synthesis, execution
interruption, audit failure, and Rich interactive/noninteractive rendering.

[Exact offline test output](evidence/tool-activity-20261202/offline-tests.txt).
Regression checks remain offline; no new provider quality claim follows.

### Requested live conversation check - blocked before execution

A separate runner, `demo_tool_activity.py`, was prepared for the twelve numbered
[conversation questions](commands.md), with fresh history, the configured
`sugan` / `us.moonshotai.kimi-k3.1` / `us-east-1` route, at most 24 total SDK
invocations and 2048 output tokens per call. It reserves a durable budget before
transmission, prohibits rerunning a question and injects only transport/input/
capture adapters. It would save actual application output and native/audit
evidence separately. No persistent account settings or credentials were edited.

**Actual live outcome: 0/12 questions executed; 0/24 provider calls.** Automatic
approval review rejected launching that runner before process creation because
it did not accept the authorization relayed through another chat as direct user
authorization for outbound prompts and local business details. No live process,
probe, alternate route or workaround was run. The prepared live runner has not
been executed or validated against the provider. All twelve new live outcomes
remain pending, including runtime invalid-argument rejection and partial-failure
demonstrations. Existing historical live evidence above remains unchanged.


## Live conversation demo completed from the original chat - 2 December 2026

The earlier delegated launch rejection above remains part of the record. The user then directly requested local virtual-environment activation and a Desk conversation run in the original chat, where the exact route/data/budget approval was present. That launch was accepted. **12/12 questions completed as accepted application turns**, using **22/24 provider SDK calls**, each capped at **2048 output tokens**, on the approved Kimi Bedrock US East route. No question was rerun.

Actual captured output, selected tools and per-question call counts are underneath each numbered question in [commands.md](commands.md). Full [live report](evidence/conversation-demo-20261202/report.json), [budget ledger](evidence/conversation-demo-20261202/ledger.json) and [offline capture verification](evidence/conversation-demo-20261202/verification.json) remain local. Protected data and persistent configuration hashes remained unchanged.

All five tools were selected. Order/stock facts, calculator discount/decimal results, policy citations, structured unknown-order/division errors, independent two-call batches, partial-failure stock success, correlated audit records, and actual Running/Completed display were observed. **Parameter-level limitation:** the catalog demo returned only three products in the final answer, but the model omitted the requested tool limit; the backend correctly returned its default ten. The stricter catalog-parameter expectation was not met, and the actual output is preserved without rerun. **Question 11 clarified the invalid ID without execution:** live runtime invalid_arguments rejection was not exercised; offline coverage is separate. Application acceptance is not exhaustive semantic correctness. Stretch description mutation and the Break It task were not rerun. No commit or push was performed.
