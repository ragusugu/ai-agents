# Challenge 5 — Advanced RAG, measured

**Historical provider checkpoint, 29 November 2026 (Asia/Calcutta).** The approved Kimi run finished at **96/96 additional SDK inference requests**, including the planned demos. Retrieval and answer demonstrations pass their observed checks. Offline **format-aware-v2** revalidation accepts **39/40** saved judgments, recovering all 18 formatting cases. q16 still fails strict JSON/evidence validation; full-forty faithfulness remains unavailable. Human label/faithfulness review remains pending. The challenge is not certified complete. The new conversation integration below has separate offline evidence; it does not extend that provider validation.

Authority: [original PDF](../../documents/references/agentic-ai-15-challenges.pdf), page 8, **Advanced RAG, measured**, and [source extraction](../../documents/references/source-extracted.txt). This main document owns requirements, decisions, changes, stages/status, general demos, setup history and verification. [NOTES.md](NOTES.md) contains only actual Break It experiments and directly related outcomes/learning. [Implementation plan](IMPLEMENTATION_PLAN.md) and [AWS connection details](AWS_CONNECTION.md) are supporting references.

**Documentation convention:** General details belong in the main `challengeN.md`; its notebook is reserved for real Break It prompts, observed outputs and experiment-specific learning. Apply this convention to future challenges when they are started; no future challenge file is created here.

**Local evidence:** At the user's request, `/challenges/challenge5/evidence/` is ignored by Git. All linked raw responses, ledgers, reports and logs remain intact locally; they were not included in the implementation commit. Measured summaries and limitations remain in this canonical document.

## Minimum conversation integration — 30 November 2026

The existing native chat request now offers one additional typed workflow, `answer_documents`. The chat instruction requires this workflow for Meridian policy/catalog questions and implicit follow-ups; casual greetings and genuinely ambiguous questions can receive direct conversation/clarification. Selection uses the existing Sonnet/original chat request, not a new classifier or keyword router. The workflow invokes the existing `cmd_ask` in advanced mode on the task/Kimi route, reusing `retrieve_advanced` and the existing citation checks. It passes the original question as literal data and only prior successful history; native tool/reasoning blocks are not saved. Full debug dumps are **not** forced in ordinary chat. Explicit `ask --debug` remains available.

All existing advanced query steps execute behind a selected policy/catalog turn: optional history rewrite, policy applicability filtering, local BGE dense + BM25/RRF, local MiniLM reranking and five selected chunks. Structure-aware source chunking remains an ingest/update operation. Real stream deltas/progress and exactly-once selection/rewrite/answer usage are retained. Empty, interrupted, truncated or citation-rejected drafts do not become successful session history; failed chat turns also restore any history removed while trimming. Existing save/load/reset, native ingest/extraction routing, eight slash commands and explicit CLI naive defaults remain intact.

**Latest scope decision:** the user requested minimum changes. No new PDF/layout parser, background benchmark/report platform, agent framework, automatic ablation run or paid-authorization subsystem was added. Existing evaluators and reports remain separate. Runtime timings/tokens are not unlabelled-question recall/MRR. The frozen benchmark, source labels, old provider evidence and exhausted historical ledger are preserved. A separate authorized live test now verifies native selection and two completed RAG answers, with the partial/failing outcomes recorded below. Neither controlled event streams nor citation-format acceptance establish full semantic faithfulness.

### Conversational ingestion index correction — 1 December 2026

The native `ingest_policies` workflow now passes `--rag-mode advanced`, matching the index used by ordinary `answer_documents` turns. Previously it wrote to the naive index, so a successful conversational policy load/update could be invisible to the next ordinary question. Both native workflows now honor `DESK_ADVANCED_DB_DIR`. Explicit CLI `ingest` and `/ingest` retain their naive defaults; use `--rag-mode advanced` when loading policies for ordinary chat through those commands. The ingestion skill guidance and native tool description explain this distinction.

The new offline regression uses a real temporary Chroma index with deterministic test embeddings, controlled reranker scores and controlled native/answer event streams. It ingests a temporary Meridian policy with a 45-day return window, verifies the supplied answer context, updates it to 60 days and verifies the old text is absent from the next answer context. The separate naive directory remains untouched. This checks ingestion/update/answer wiring, not live model selection or semantic faithfulness. The pre-fix test reproduced successful naive ingestion followed by an advanced-index-not-found error; the corrected test passes. Fresh retained-suite verification: **C5 67 passed, one opt-in cached CPU probe skipped (68 discovered); C4 37 passed; C3 78 passed**. Actual logs are in [ingestion fix evidence](evidence/ingest-index-fix-20261201/summary.json). No live provider requests were made.

### Follow-up correction and pending live recheck — 30 November 2026

After the user requested completion of the remaining checks, the existing advanced-answer instruction in `src/constants.py` was tightened: preserve the catalog's price string and selling unit, never infer a currency symbol/code absent from the supplied source, and explicitly say when currency is unspecified. This is a prompt correction, not a new semantic validator or a claim that all future model answers are faithful. The retrieval engine, source data and production 16,000-token default are unchanged.

Fresh offline verification after this correction: `.venv/Scripts/python.exe -m unittest discover -s challenges/challenge5 -p 'test_*.py' -v` ran **67 tests: 66 passed, one opt-in cached CPU probe skipped**. The focused conversation run also passed 15 tests with that same optional probe skipped; these are overlapping tests, not additional distinct passes. [Fresh full C5 test log](evidence/conversation-recheck-20261130/offline-tests.txt). `git diff --check` passes.

A local evidence harness is prepared to load the previously accepted returns session, run the bulk follow-up, reset and run exact SKU lookup, then reset and request an unsupported-policy refusal. It allows at most **seven new actual SDK requests**, no retries, existing original/Sonnet and Sugan/Kimi routes at `https://bedrock-runtime.us-east-1.amazonaws.com`, at most **4,096 output tokens per request**; only selected Meridian policy/catalog excerpts and short accepted returns history are included. The harness reserves calls durably, captures actual output and saves successful sessions in an isolated folder. It will not alter the old ledger or old captures. [Prepared local-only harness](evidence/conversation-recheck-20261130/run.py).

**Live status: blocked before execution.** Automatic approval review rejected the new request because the prior explicit approval covered only the already-consumed twelve requests; it did not accept the subsequent generic "do it" as specific authorization for this new payload/destination/budget. **Zero new inference requests were made, and no follow-up ledger exists.** Specific approval for the seven-request/4,096-token check is required before execution. The earlier truncated bulk answer, unsupported currency symbol and uncompleted live refusal remain historical limitations, not newly passed checks. No commit or push.

### Offline verification and actual controlled demonstrations

- Final command after the shared transport fix: `python challenges/challenge5/verify_local.py --output-dir challenges/challenge5/evidence/conversation-20261130/final-tests`. C5 **66 passed, one opt-in CPU probe skipped** (67 discovered), C4 **37 passed**, C3 **78 passed**. [Final saved suite logs/counts](evidence/conversation-20261130/final-tests/summary.json). The earlier pre-fix run remains in `evidence/conversation-20261130/tests/` as historical evidence.
- The opt-in cached CPU probe then passed separately with `DESK_TEST_CACHED_RAG=1`: actual BGE/Chroma/BM25/RRF/MiniLM/date filtering ran for three normal-chat questions. Native selection, rewrite and answer providers were controlled event fixtures; both AWS client factories were blocked. [Actual trace, payloads, streamed transcript and saved session](evidence/conversation-20261130/cached-chat.json). Its three selections, two rewrites and three answer streams total exactly **57 reported fixture input / 20 output tokens** in the saved session, with six canonical text messages and the original chat-model session setting preserved. These are controlled-provider token counts, not measured live provider prices/accuracy.
- Actual inputs to that controlled chat were `What is the current returns policy?`, `what about for bulk?`, `MS-VLV-0200 specifications and price`, `/save cached`, `/exit`. The first two responses explicitly began `Controlled provider fixture, selected passage:` followed by a real retrieved October returns passage/citation. The third began `Controlled catalog fixture:` followed by the actual retrieved product fields/citation. These are wiring demonstrations, not actual Kimi-generated answers. A first probe incorrectly required a specific returns chunk for a broad question; it failed before the fixture was corrected to validate the actual selected current-policy passage. No retrieval setting, source or golden label was changed to repair that fixture.
- Fifteen focused event-stream tests plus the separate opt-in CPU probe cover task/chat routing, prior successful history, original identifiers/decimal/unit strings, no forced debug dump, greetings/ambiguity without retrieval, save/reset/load, exact refusal, unavailable/corrupt-index error propagation, bad citations, interrupted/empty/truncated drafts, rollback after trimming, real incremental text callbacks, reasoning exclusion, strict tool arguments, dash-prefixed original question and unchanged menu/CLI defaults. The observed Bedrock empty-argument event shape is exercised, and missing required ingest arguments still cannot execute a workflow. Existing native ingestion/extraction and C4/C5 source/date/reranker/budget checks remain covered by retained suites. Including the separately passed CPU probe, **182 distinct tests were exercised successfully**; the skipped discovery is not counted as an extra pass.

The new application changes are confined to `src/constants.py`, `src/skill_tools.py`, `src/desk.py`, the small `src/advanced_rag/conversation.py` adapter and the empty native-argument transport fix in `src/model.py`. Bedrock emitted a completed zero-parameter tool call with an empty input delta; the shared stream parser now treats that as `{}`. Malformed JSON and missing required typed workflow fields still fail. New focused tests are in `test_conversation.py`; the existing evaluator/report scripts, retriever, configured models, credentials, source corpus, labels and historical evidence are unchanged. Human review and q16 remain pending; C5 still has no live order/cancellation/calculator tools.

### Bounded real-provider conversation — 30 November 2026

**Actual run, not a mocked model selection.** The user explicitly approved selected Meridian policy/catalog text and short chat history going to the existing Bedrock routes, at most **12 actual SDK requests**, at most **1,024 output tokens per request**. The existing original/Sonnet route handled conversation/native selection; Sugan/Kimi handled the rewrite/answers. No identity probes, fallback, provider/model reassignment, automatic retries or full benchmark/judge were run. All twelve requests are now spent; no further provider request is authorized by this cap.

The evidence process fed the following real strings to the production `cmd_chat` reader and captured actual provider streams. It changed only the process-local output cap, SDK/application attempt limit (one), capture hooks and isolated session-save location. It did not force a model selection, rewrite a question/context or inject model-thinking settings. The production output limit is unchanged: `DESK_MAX_TOKENS` when set, otherwise `DEFAULT_CHAT_MAX_TOKENS=16000`; the project `.env` has no `DESK_MAX_TOKENS` setting. A draft failing at the test cap is not evidence that a full production-cap follow-up completed or failed.

| Phase/scenario | Actual observed outcome |
| --- | --- |
| Initial phase, requests 1–5 | Greeting completed. Sonnet selected `answer_documents` for the policy/SKU/unsupported-policy questions, but Bedrock supplied an empty tool-input delta and the old JSON parser rejected it before dispatch. The follow-up correctly asked for clarification after the failed policy turn left no accepted topic. No RAG answer was accepted. This failed capture is preserved, not overwritten. |
| Shared transport correction | A completed empty input is interpreted as `{}`; strict typed workflow validation remains. Offline tests cover the observed shape and continued rejection of missing required ingest fields. Source-version hashes distinguish requests 1–5 from the fixed source used for requests 6–12. |
| Current returns, requests 6–7 | Real native selection → actual advanced retrieval/reranking → real Kimi answer. Completed and citation-format accepted: newer October 2025 policy, 45 days and 10% restocking fee. |
| Save/reset/load | `/save returns`, `/reset`, `/load returns` saved and restored the two accepted canonical text messages and their token totals, with no inference for those commands. |
| Bulk follow-up, requests 8–10 | Real native selection and real Kimi rewrite preserved the returns topic from the loaded successful history. Real advanced retrieval selected the current returns/bulk context. The streamed final answer hit `max_tokens` at 1,024 output tokens and was visibly rejected, with no accepted bulk turn recorded. **Live follow-up final-answer acceptance remains unverified.** |
| Fresh SKU, requests 11–12 | After a new reset, real native selection → actual advanced retrieval → real Kimi answer completed and passed citation-format checks for `MS-VLV-0200`/`catalog.csv#1`. Numeric base price `18.50`, unit `EA` and listed specifications match the catalog. The answer added `$`; selected source text does not explicitly establish a currency, so that symbol remains a semantic-faithfulness caveat. |
| Unsupported company-policy refusal | Selected a tool in the original failed-parser phase; no final RAG refusal was completed. Offline refusal paths pass; **live unsupported-policy refusal remains unverified**. No extra requests were made to repair it. |

Actual first-phase inputs (failed historical phase):
```text
> Hi
> /reset
> What is the current unopened stock return window and restocking fee?
> what about for bulk?
> /save returns
> /reset
> /load returns
> What are the specifications and base unit price for MS-VLV-0200?
> What is Meridian's company policy for employee pet-sitting reimbursement?
> /save final
> /exit
```

Actual corrected returns conversation inputs:
```text
> /reset
> What is the current unopened stock return window and restocking fee?
> /save returns
> /reset
> /load returns
> what about for bulk?
```

Accepted current-returns answer, exactly as saved:
```text
The current policy is the newer **Meridian Supply Co. – Returns Policy Update**, **POL-011, version 2.0**, effective **October 1, 2025**, for orders placed on or after that date [returns-2025-10.md#1].

- **Return window:** Unopened, unused stock products may be requested for return within **45 calendar days after delivery**. The day after delivery is day one, and requests received on day 45 qualify for review [returns-2025-10.md#1].
- **Restocking fee:** A discretionary return of conforming goods incurs a **10% restocking fee**, calculated on the net merchandise value paid for the returned quantity after its original bulk discount [returns-2025-10.md#2]. Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee under their respective review processes [returns-2025-10.md#2].
```

Actual bulk standalone search query (original answer question remained `what about for bulk?`):
```text
Meridian Supply Co. Returns Policy Update POL-011 version 2.0 effective October 1, 2025: bulk order return window and restocking fee for unopened, unused stock products, including whether the 45-calendar-day window and 10% restocking fee after the original bulk discount apply
```

Actual incomplete bulk draft (not an accepted answer):
```text
For **bulk orders**, unopened, unused stock products follow the same rules under **Meridian Supply Co. – Returns Policy Update, POL-011, Version 2.0, effective 2025-10-01**, the newer update for orders placed on or after October 1, 2025; earlier orders use the version in force on their order date. [returns-2025-10.md#1]

- **Return window:** Request within **45 calendar days after delivery**. The day after delivery is day 1; day 45 qualifies for review, while day 46 requires an exception decision. [returns-2025-10.md#1]
- **Restocking fee:** A discretionary return of conforming goods carries a **10% fee**, calculated on the **net merchandise value paid for the returned quantity after its original bulk discount**—not the undiscounted list value. [returns-2025-10.md#2]
- Bulk discounts are determined separately per order line and SKU: 0% for 1–49, 5% for 50–199, 10% for 200–499, and 15% for 500 or more selling units. [bulk
Answer stopped with max_tokens; displayed draft is incomplete and was not saved.
```

Actual independent SKU conversation inputs:
```text
> /reset
> What are the specifications and base unit price for MS-VLV-0200?
> /save final
> /exit
```

Accepted SKU answer, exactly as saved (currency caveat above still applies):
```text
**MS-VLV-0200 — Brass Ball Valve 1/2 in NPT** [catalog.csv#1]

- **Base unit price:** $18.50 [catalog.csv#1]
- **Specifications:** Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT. [catalog.csv#1]
```

#### Accounting, sessions and preservation

- One cumulative ledger: **12/12 SDK invocations**, eight Sonnet selection/conversation calls and four Kimi task calls, twelve distinct response IDs, each payload hash verified. Transport acceptance is not application/semantic success. The first five records and all prior retest records remained unchanged as later requests were appended; the original five-request report is still the original failed report.
- Reported usage across all phases: **22,869 input tokens + 4,295 cache-write input tokens = 27,164 sent input tokens**, zero cache-read tokens, **3,193 output tokens**. No complete cost estimate is asserted. Selection, rewrite and answer calls are each counted once. Footer `attempts 2/3` aggregates separate workflow calls; it does not mean a retry occurred.
- Saved successful returns session: **4,184 input / 752 output**, two canonical messages. Saved fresh-SKU session: **3,760 input / 515 output**, two canonical messages. Both totals equal their actual ledger calls including cache-write input; no native reasoning/tool blocks were stored in canonical text.
- Actual model deltas/progress were captured as produced, with the draft/citation-check notice and a visible truncation rejection. No simulated streaming or full debug dump was used. The bulk rewrite received only the two restored successful returns messages; it did not contain a duplicate current turn.
- The last live source-version snapshot matches all current application source files. The advanced source manifest, `.env`, all **66 protected original evidence files** and the historical **96-request** ledger remain unchanged. Golden labels/source text and the naive index were not altered. `NOTES.md` was not changed.

[Cumulative ledger](evidence/conversation-live-20261130T230244-413f03b3/ledger.json), [initial failed phase](evidence/conversation-live-20261130T230244-413f03b3/report.json), [corrected returns/follow-up report](evidence/conversation-live-20261130T230244-413f03b3/targeted-retest/report.json), [fresh-SKU report](evidence/conversation-live-20261130T230244-413f03b3/fresh-sku/report.json), [offline reconciliation/provenance checks](evidence/conversation-live-20261130T230244-413f03b3/verification.json). Raw actual request/response events, transcripts and sessions remain locally in this ignored evidence folder.

**Result:** the minimum code integration is implemented and offline-reviewed. Real ordinary-chat selection and completed RAG answers are demonstrated for current returns and exact SKU. The bulk final-answer acceptance at the bounded test cap, live unsupported-policy refusal, added currency semantics, original q16, full-forty faithfulness and human review remain open. New PDF/background/report infrastructure remains deferred. No commit, push, branch change or new live budget was created.

## Current architecture — terminal, retrieval and evaluation

The interface is the existing **Desk terminal/CLI and chat**, not a web dashboard. The first diagram shows the current answer path; the second separates local data preparation from benchmark evaluation. These diagrams describe the implementation, not additional proposed features.

### Runtime: what happens after a question

```mermaid
flowchart TD
    subgraph UI["Desk terminal and shared routing"]
        T["CLI / chat interface<br/>Existing eight slash commands"]
        ROUTE{"Operation and configured purpose"}
        T --> ROUTE
    end

    subgraph OTHER["Existing alternate routes"]
        CHAT["Conversation and native workflow selection<br/>Bedrock Sonnet / original account"]
        NAIVE["Default ask: existing naive RAG<br/>Kimi task route; baseline preserved"]
        TASK["Other model workflows<br/>Bedrock Kimi 3.1 / Sugan account"]
    end
    ROUTE -->|"ordinary chat"| CHAT
    ROUTE -->|"ask without advanced flag"| NAIVE
    ROUTE -->|"workflow, including inside chat"| TASK
    CHAT -->|"real reply"| T
    CHAT -.->|"when a workflow is selected"| TASK
    NAIVE -->|"real answer"| T
    TASK -->|"real workflow progress and results"| T

    subgraph RAG["Advanced RAG: selected ordinary policy/catalog turns or explicit advanced ask"]
        Q["Original question<br/>plus prior successful history"]
        HISTORY{"Prior successful history?"}
        REWRITE["Kimi / Sugan<br/>standalone-query rewrite"]
        IDX[("Isolated advanced Chroma<br/>guarded snapshot and provenance")]
        SELECT["Policy-family applicability<br/>latest, historical or comparison intent"]
        DENSE["Local CPU BGE query embedding<br/>dense search over eligible sources"]
        BM25["Local BM25<br/>eligible chunk text"]
        RRF["Reciprocal rank fusion<br/>unique pool: at most 20"]
        CE["LOCAL MiniLM CPU cross-encoder<br/>query plus passage token check"]
        KEEP["Keep five source chunks<br/>preserve citation IDs"]
        ANSWER["Kimi / Sugan cited answer<br/>original question plus resolved intent"]
        CHECK{"Final citation-FORMAT validation"}
        SAVE["If in chat: record successful turn<br/>existing session save/load"]
        REJECT["Visible error or rejected draft<br/>no successful turn saved"]
        Q --> HISTORY
        HISTORY -->|"yes"| REWRITE
        HISTORY -->|"no: original query"| SELECT
        REWRITE --> SELECT
        IDX --> SELECT
        SELECT --> DENSE
        SELECT --> BM25
        DENSE --> RRF
        BM25 --> RRF
        RRF --> CE
        CE --> KEEP
        CE -->|"oversized pair or invalid input"| REJECT
        KEEP --> ANSWER
        Q -.->|"retain original question"| ANSWER
        ANSWER --> CHECK
        ANSWER -->|"interrupted or incomplete"| REJECT
        CHECK -->|"pass"| SAVE
        CHECK -->|"fail"| REJECT
    end
    ROUTE -->|"advanced ask, including /ask inside chat"| Q
    CHAT -->|"answer_documents selected: original question and successful history"| Q
    ANSWER -.->|"real streamed deltas: draft until checked"| T
    SAVE -->|"accepted result"| T
    REJECT --> T
```

### Data preparation and evaluation: separate from ordinary answers

```mermaid
flowchart TD
    subgraph BUILD["Local data preparation: no answer-model call"]
        MD["10 UTF-8 Markdown policies<br/>advanced /ingest or CLI"]
        CSV["Complete catalog.csv: 200 products<br/>SEPARATE catalog adapter"]
        CHUNK["Headings and whole tables<br/>title / section / date headers"]
        ROWS["Product rows with exact SKU<br/>price, units and specifications"]
        EMB["Local CPU BGE embeddings<br/>cache under .desk/models/"]
        GUARD["Manifest, hashes and provenance<br/>scoped updates and OS locking"]
        DB[("Isolated advanced Chroma<br/>236 chunks / 11 sources")]
        MD --> CHUNK
        CSV --> ROWS
        CHUNK --> EMB
        ROWS --> EMB
        EMB --> DB
        GUARD -.->|"guards persistence and reads"| DB
    end

    subgraph EVAL["Separate benchmark workflow: not every chat reply"]
        GOLD["Frozen 40 questions<br/>draft expected source/chunk mappings"]
        METRICS["A0-A5 staged retrieval ablations<br/>recall at 5 and MRR at 5"]
        EANSWER["Kimi answer calls<br/>actual question and selected source context"]
        JUDGE["SEPARATE Kimi judge calls<br/>question plus answer plus source context"]
        RAW[("Saved raw outputs and contexts<br/>original report and 96-request ledger")]
        DEMOS["Eight CLI/chat/Break It calls<br/>same approved request ledger"]
        OFFLINE["Offline schema and quote validation<br/>format-aware-v2: zero model calls"]
        COVERAGE["39 of 40 judgments accepted<br/>213 of 215 claims supported<br/>accepted subset only; q16 rejected"]
        HUMAN["Human label and faithfulness spot-check<br/>Codex conversation and review.md<br/>PENDING: no Desk review UI"]
        GOLD --> METRICS
        METRICS --> EANSWER
        EANSWER --> JUDGE
        JUDGE --> RAW
        DEMOS --> RAW
        RAW --> OFFLINE
        OFFLINE --> COVERAGE
        COVERAGE --> HUMAN
        RAW -.->|"real question, source, answer and judge packet"| HUMAN
    end
    DB --> METRICS
```

1. **Interface and model routing.** Desk shows progress, streamed text and local results in the terminal. Current automatic routing sends ordinary conversation to **original-account Sonnet**; `/ask` and other model workflows use **Sugan/Kimi**, even when invoked inside chat. Ingest/save/load/reset are local operations. No menu entry was added. Owners: [desk.py](../../src/desk.py), [configuration.py](../../src/configuration.py), [model.py](../../src/model.py).
2. **Build data independently.** Markdown policies enter through advanced ingest; CSV products use the separate catalog adapter, not `/ingest`. Structure-aware chunks and catalog records receive local BGE embeddings and guarded provenance in the isolated advanced index. The naive baseline stays separate. Owners: [ingest.py](../../src/advanced_rag/ingest.py), [chunking.py](../../src/advanced_rag/chunking.py), [catalog.py](../../src/advanced_rag/catalog.py).
3. **Find and rank evidence locally.** Advanced retrieval is opt-in. History may require a provider rewrite; then applicable/latest policy-family selection happens **before** dense/BM25 search. RRF caps the unique pool at twenty; the local MiniLM keeps five. Oversized pairs fail explicitly. LLM reranking fallback and context-window redesign remain deferred. Owners: [retrieval.py](../../src/advanced_rag/retrieval.py), [metadata.py](../../src/advanced_rag/metadata.py), [lexical.py](../../src/advanced_rag/lexical.py), [reranking.py](../../src/advanced_rag/reranking.py).
4. **Answer, stream and accept.** Kimi receives the original question, selected chunks and any resolved intent. Real provider deltas are visible as a draft; final citation-format checks determine acceptance. CLI returns the accepted result; in chat, only successful turns are recorded. Failed/interrupted drafts are visibly rejected and excluded from successful turns. This check does not certify semantic faithfulness. Owner: [desk.py](../../src/desk.py).
5. **See backend activity in the terminal.** `--debug` exposes the rewrite, dense/BM25/RRF ranks, reranker logits, selected context IDs and source trace; normal output shows real progress and answer streaming. See the [actual saved debug chat capture](evidence/kimi-validation/demos/chat.txt). Rendering owner: [presentation.py](../../src/presentation.py). There is no new web dashboard or simulated streaming.
6. **Measure separately.** Frozen questions and expected mappings drive retrieval metrics and ablations. Benchmark answers and judgments are separate Kimi calls; the judge receives the actual answer and retrieved context. The approved run already used **96/96 requests: 88 evaluation + eight demos**. All forty cases completed; A5 recall@5 is **0.9750**, MRR@5 **0.9458**. No evaluation is automatically run on ordinary replies. Owners: [evaluate.py](evaluate.py), [validation_budget.py](validation_budget.py).
7. **Validate saved outputs, then obtain a human decision.** Offline v2 recovered eighteen formatting-only cases from the original v1 snapshot; current accepted coverage is **39/40**, with **213/215** supported claims on that subset. q16 remains rejected for prose before JSON and empty evidence on a supported claim. All 66 protected originals and the 96-request ledger remain unchanged; revalidation used zero model calls. The [offline report](evidence/kimi-offline-revalidation-v2/validation.md) and [review packet](review.md) retain the audit trail. Human review can take place in this Codex conversation using the [pending conversation demo](#human-review-conversation-demo--pending-template); only the human's actual verdict/comments may be recorded. Dedicated Desk review UI is not implemented.

Current final verification: **51 focused C5 +37 C4 +78 C3 tests pass**; see the final code-review checkpoint below. Human label/faithfulness review and the q16/full-forty faithfulness gate remain pending; neither diagram marks the entire challenge complete. The architecture section itself runs nothing; later local checks are recorded separately below.

## BUILD — seven PDF items

| Requirement | Observed implementation/evidence | Status |
| --- | --- | --- |
| Freeze 40 questions → expected chunks; recall@5/MRR; faithfulness LLM judge + manual check | Version-2 frozen questions/source hashes/anchor mappings; all 40 retrieval cases, 40 answers and 40 judge attempts. Labels are assistant drafts. Offline v2: 39 judgments validate, q16 remains rejected; human review pending. Original v1 evidence remains intact. | Partial quality gate |
| Structure-aware chunks: headings, whole tables, title/section/date headers | Original-text sections and intact tables; explicit tokenizer bounds, real local table check and source-offset tests. | Local PASS |
| BM25 + dense, fused with RRF | Distinct channel scores/ranks, exact identifier terms and deduplicated top-20 pool. | Local PASS |
| Retrieve 20 → cross-encoder → keep 5 | Cached MiniLM ONNX on CPU, validated finite scores, preserved provenance; no LLM fallback. | Local PASS |
| History → standalone query | Eight real Kimi rewrites plus actual two-turn `/ask` workflow inside chat; original question retained for answering. | Provider PASS for observed cases |
| Prefer latest effective date | Current/historical/comparison paths tested; actual newer-policy answer explicitly identifies October update. | Observed PASS |
| Measure ablations after each step | Complete fixed-corpus A0–A5 table below, including regression rows and timing limits. | Measured 40/40 per row |

## DONE WHEN — three PDF items

- [x] Full ablation table; final macro **recall@5 = 0.9750 >= 0.85**, using forty assistant-draft labels.
- [x] Exact SKU query returns `MS-VLV-0200`, specifications and **$18.50 per EA**, with `[catalog.csv#1]`.
- [x] Current conflict answer explicitly identifies the **newer October 1, 2025 policy**, 45 days / 10%, with the newer policy citations.

These observed checks do not waive the Build requirement for reliable faithfulness measurement and a manual human spot check. Retrieval recall is not answer accuracy, and a citation-format check does not establish semantic support.

## STRETCH

- [x] Full catalog included from the first comparable baseline: **200 products + ten policy documents**, 236 advanced chunks across 11 sources.
- [ ] Optional PDF table/diagram with layout-aware or multimodal parsing — deferred, not implemented, not blocking core work.

## Stages and ablations

All rows use the identical full frozen corpus and forty questions. Recall@5 is macro relevant-chunk recall; MRR@5 is mean reciprocal rank with cutoff five and zero for a miss. Source spans preserve original CRLF coordinates. Local-only rows are reused unchanged from their source-validated report; Kimi A4/A5 are newly measured.

| Stage | Configuration | Recall@5 | MRR@5 | Mean retrieval time | Cases / attribution |
| --- | --- | --- | --- | --- | --- |
| A0 | Fixed-window dense | 0.8250 | 0.7333 | 0.262s | 40/40; reused local-only measurement |
| A1 | Structure/header dense | 0.7625 | 0.6646 | 0.401s | 40/40; reused local-only measurement |
| A2 | BM25 + dense / RRF | 0.9500 | 0.7871 | 0.525s | 40/40; reused local-only measurement |
| A3 | Local cross-encoder | 0.9375 | 0.8675 | 3.607s | 40/40; reused local-only measurement |
| A3+dates | Date-only comparison, no rewrite | 0.9500 | 0.9062 | 2.835s | 40/40; reused local-only measurement |
| A4 | Kimi history rewriting | 0.9625 | 0.9050 | 2.472s | 40/40; new Kimi-dependent run |
| A5 | Kimi rewriting + applicable/latest policy | 0.9750 | 0.9458 | 2.370s | 40/40; new Kimi-dependent run |

Generic repeated case-handling text can be noisy. Structure-only retrieval regressed; reranking improved MRR while lowering recall from the hybrid row. All rows are retained. Times cover local retrieval, exclude provider rewrite latency, and include workstation/cache effects; they are not clean hardware benchmarks. Actual rewrite latency/usage is separately recorded per case. The forty cases are a development diagnostic, not held-out or human-certified accuracy.

[New Kimi report](evidence/kimi-validation/report.json), [read-only verification](evidence/kimi-validation/verification.json), [shared request ledger](evidence/kimi-validation/ledger.json), [console](evidence/kimi-validation/evaluation-console.txt), [reused local report](evidence/labels-v2-local/report.json), [golden questions](golden_set.json), [corpus manifest](corpus_manifest.json).

**SQLite storage (2 December 2026):** `store_ablation_table(output, report)` in [evaluate.py](evaluate.py) collects the in-memory stage summaries into `ablation_table` in the shared [src/ablation_table.sqlite3](../../src/ablation_table.sqlite3), as requested. `write_report()` refreshes this table automatically, including Windows fallback checkpoints. Rows contain configuration, recall@5, MRR@5, mean retrieval time, completed cases, attribution and source/model references; unfinished summaries retain NULL metrics. Repeated saves replace only the matching report's rows; reports from different folders share the database without overwriting one another. The database contains all seven Kimi stage summaries, with exact numeric agreement against the unchanged JSON. Local verification: `python -m unittest challenges.challenge5.test_advanced.EvaluationTests -v` passed **9/9**; repeat import kept seven rows and SQLite integrity check passed. This was a local persistence check; no benchmark or provider calls were run.

### Source-coordinate correction history

Initial labels used LF-normalized character offsets while the indexed source retained CRLF. Every policy anchor was checked against raw source text; v2 corrects coordinates only. Questions, target anchor text, source files and corpus were unchanged. [Initial report](evidence/20261128T164108Z/report.json) is superseded diagnostic evidence, not an acceptance score. Source hash and exact span checks now prevent this mismatch.

## Faithfulness — offline versioned revalidation

The original Kimi run captured 40 answers and 40 judge responses. Its **exact-substring-v1** validator accepted 21 judgments (101/102 supported claims). That original report and every raw response remain unchanged.

The authorized **offline format-aware-v2** check revalidated all forty responses and accepts **39/40**. It recovered all **18** quotation-rejected cases: **33** quotations differed only in whitespace/line wrapping, and **two** also differed in paired Markdown prose-bold markers. The earlier description of these as paraphrases was inaccurate; full inspection found formatting differences, not changed words. No fuzzy matching or evidence rewriting was used.

Current accepted coverage: **215 substantive claims across 39 answers**, **213** judged supported and two unsupported: **99.07% claim-weighted faithfulness for those 39 answers only**. q07 and q29 retain unsupported verdicts. Formatting matching verifies quotation fidelity, not semantic support; the latter is still the saved LLM assessment and requires human review. No full-40 score or human-certified accuracy is claimed.

**q16 remains rejected.** Its raw response has a prose prefix and fails strict JSON parsing. Diagnostic extraction found one claims object, but it also contains a supported absence claim with empty evidence and fails validation. Extraction was diagnostic only; no parser policy was broadened, no claim dropped and no perfect refusal score assigned.

Every accepted quotation records original chunk ID/source, raw evidence, matching mode and original retrieved-text character span. All **66 protected original files** have identical before/after SHA-256 hashes. Provider calls: **zero**; the ledger stays **96**. Judge prompt/model outputs, corpus and version-2 labels are unchanged. Historical live reports now reject validator-version mismatches before any save/client construction.

[Versioned offline report and all source-span audits](evidence/kimi-offline-revalidation-v2/report.json), [readable case table and preservation proof](evidence/kimi-offline-revalidation-v2/validation.md), [original unchanged v1 report](evidence/kimi-validation/report.json). The updated [human packet](review.md) expands eleven cases including q16 and both unsupported-claim cases, with a forty-case index. No human checkbox is completed.

## Exact provider accounting and routing

- New authorization: **96 additional inference requests**, all accepted by the SDK, with 96 distinct SDK response request IDs and usage records. Evaluation: eight rewrites + forty answers + forty judge calls = **88**. Demos: **8**. No transport retries occurred.
- Binding: personal **Sugan** account (masked `299…6474`), named profile `default`, model `us.moonshotai.kimi-k3.1`, endpoint `https://bedrock-runtime.us-east-1.amazonaws.com`. Validation-only `reasoning_effort=none`; every requested and reported output count was <=1,024.
- Reported usage: **102,526 input tokens; 13,363 output tokens; 13,340 cache-read input tokens; zero cache-write tokens**. These are separate provider fields. Monetary cost is unknown because pricing is not configured.
- One strict persisted ledger is shared across evaluation, restart and demos. Each SDK invocation is reserved before sending, with SDK `total_max_attempts=1`. The counter cannot reset on restart; failed/reserved attempts remain charged. The new cap is now exhausted.
- Plain conversational chat remains original/Sonnet; workflows inside chat remain Sugan/Kimi. Local save/load/reset/ingest invoke no model. Original credential assignment bytes match the ignored original backup; global AWS defaults were not changed.
- The old Claude report still records 14 evaluation requests and its own incomplete run. The [unintended regression-call incident](evidence/provider-incident.json) retains separate incomplete transport accounting. Neither record was erased, relabeled or treated as unused new budget.

### Historical provider stops and authorization boundaries

The original Claude run used 14 SDK requests, saved three answers and two completed judgments, then stopped when the comparison-answer judge reached the 1,024-output-token cap. No complete forty-answer faithfulness score is claimed for that run. Raw failure remains in its [historical report](evidence/provider-validation/report.json). Compact versioned judge serialization and frozen-A5 context reuse were subsequently used for the separately authorized Kimi evaluation; a truncated judgment never became success.

Both account identities were verified separately. The generic Sugan/Kimi connection probe returned OK, proving invocation access rather than RAG quality. Current purpose routing and original credential preservation are recorded above; [connection details](AWS_CONNECTION.md) remain a supporting reference.

### Offline regression network-guard incident

Purpose routing made two C3 fixture reuse paths susceptible to selecting the real original model. The old guard blocked only `boto3.client`, while the application now uses `Session.client`. One retained failure footer reported three application attempts and real token usage; further affected reuse/interrupted runs lack a complete retained transport ledger. SDK structured calls use `total_max_attempts=1`, so that footer has an upper bound of three SDK requests, but it does not bound the whole incident. Temporary real-model records were not recoverable. No exact remaining allowance is claimed. The guard now blocks both factories, fixture model resolution is isolated, and the final full native C3 suite passes. [Sanitized incident/accounting](evidence/provider-incident.json).

At the earlier checkpoint, automatic approval review rejected moving the Claude-specific destination/payload approval to Kimi. The user then explicitly approved the new separate 96-request Kimi run. This did not reset the prior 104-request authorization, erase unintended spend, or turn historical Claude evidence into Kimi evidence. The complete Kimi and offline-v2 results are recorded in the measurement/faithfulness sections above.

## Actual CLI/chat input and responses

The provider demos use the actual Desk dispatcher and chat loop with real streamed model output. Transcripts capture typed command strings, debug source traces, progress and real save/reset/load results. Budget injection changes only the client wrapper; it does not simulate responses. Evaluation answers separately reuse the validated frozen A5 context through the documented `cmd_ask` API seam.

### Exact SKU

Typed input:
```text
desk ask "What are the specifications and catalog base price of SKU MS-VLV-0200?" --rag-mode advanced --debug
```

Actual response:
```text
SKU **MS-VLV-0200** is a **Brass Ball Valve, 1/2 in NPT**, with a catalog base price of **$18.50 per EA**. [catalog.csv#1]

**Specifications:**
- Type: Brass Ball Valve
- Size: 1/2 in
- Series: NPT
- Selling unit: EA
- Maximum pressure: 600 PSI
- Connection: Female NPT [catalog.csv#1]
```

[Full exact-SKU trace](evidence/kimi-validation/demos/exact-sku.txt).

### Newer policy and stateful follow-up

Typed input:
```text
/ask What is the current unopened stock return window and restocking fee? Identify the newer policy and effective date. --rag-mode advanced --debug
```

Actual response:
```text
Under the **Meridian Supply Co. – Returns Policy Update, Version 2.0**, effective **October 1, 2025**, unopened, unused stock products may be requested for return within **45 calendar days after delivery**, with the day after delivery counted as day one. [returns-2025-10.md#1]

This is the **newer policy update**, applying to orders placed on or after October 1, 2025; earlier orders use the version in force on their order date. [returns-2025-10.md#1]

A **10% restocking fee** applies to discretionary returns of conforming goods, calculated on the net merchandise value paid for the returned quantity after its original bulk discount. [returns-2025-10.md#2]
```

Typed input:
```text
/ask what about for bulk? --rag-mode advanced --debug
```

Actual response:
```text
For bulk orders, the return window is the same: **45 calendar days after delivery** for unopened, unused stock products, with the day after delivery counting as day one [returns-2025-10.md#1]. This applies under the **Meridian Supply Co. - Returns Policy Update, Version 2.0, effective October 1, 2025**, for orders placed on or after that date; earlier orders use the version in force when they were placed [returns-2025-10.md#1].

The difference is the restocking-fee calculation: a discretionary return of conforming goods has a **10% restocking fee**, calculated on the **net merchandise value paid for the returned quantity after its original bulk discount** [returns-2025-10.md#2]. Original outbound shipping is not refundable for a change of mind, and the customer pays return freight [returns-2025-10.md#2].

Bulk discounts are calculated separately per order line and SKU, using that line’s quantity: **0% for 1–49, 5% for 50–199, 10% for 200–499, and 15% for 500 or more** selling units [bulk-pricing.md#1]. Quantities cannot be combined across unrelated SKUs or multiple orders to reach a discount tier [bulk-pricing.md#1].
```

Local commands then executed:
```text
/save challenge5-live-20261129T032419Z
/reset
/load challenge5-live-20261129T032419Z
/exit
```

Observed: save persisted four successful messages, reset cleared the live conversation, load restored those four messages, and exit completed. Local commands made zero provider requests. [Complete chat/progress/session capture](evidence/kimi-validation/demos/chat.txt), [demo report including saved session](evidence/kimi-validation/demos/report.json).

### Out-of-scope refusal

Typed input:
```text
What is the favorite color of the CEO of Meridian Supply Co.?
```

Actual response:
```text
not in the documents
```

[Full refusal capture](evidence/kimi-validation/demos/out-of-scope.txt). The three actual Break It inputs/responses and their experiment-specific outcomes are in [NOTES.md](NOTES.md).

## Actual local input and result


```powershell
.\desk.cmd ingest data\policies --rag-mode advanced --offline
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m advanced_rag.catalog data/catalog.csv --offline
.\.venv\Scripts\python.exe challenges/challenge5/smoke_local.py
```

Observed policy ingest: ten files, 36 structure chunks, 36 embeddings on first import. Separate catalog import: 200 products, 200 embeddings, **11 indexed files / 236 chunks**. These operations used local CPU embeddings and preserved the naive database. Repeating unchanged sources reuses embeddings; scoped update/prune behavior is covered by temporary-index tests.

Actual local smoke output:

```text
exact-sku: catalog.csv#1, catalog.csv#101, catalog.csv#12, catalog.csv#113, catalog.csv#81
newer-policy: returns-2025-10.md#2, returns-2025-10.md#1, warranty.md#2, hazardous-goods.md#2, returns-2025-10.md#3
historical: returns-2025-01.md#1, hazardous-goods.md#2, credit-terms.md#3, order-cancellation.md#1, order-cancellation.md#3
comparison: returns-2025-10.md#1, returns-2025-01.md#1, returns-2025-01.md#3, returns-2025-10.md#3, returns-2025-01.md#4
table: bulk-pricing.md#1, price-adjustments-and-refunds.md#1, catalog.csv#155, catalog.csv#159, catalog.csv#147
```

The smoke checked full catalog count, exact SKU in top five, current/newer policy, old-version exclusion for current questions, historical selection, both versions for comparisons, intact shipping table and unchanged naive manifest. It generated **no provider requests**. It does not establish answer faithfulness or live stock.


## Verification

**51 focused Challenge 5 tests PASS**, including shared-budget restart, demo sharing, pre-send persistence, failed reservations, stream usage, model/output/binding/retry guards and prior retrieval/integration checks. **37 Challenge 4 and 78 Challenge 3 regressions PASS** in the final verification. Earlier snapshots remain linked as historical records. No live email batch was run. Mocked provider wiring is separate from the real CPU/model/index and real Kimi runs.

[Latest 51-test suite](evidence/final-verification-20261129/tests/challenge5-final-datecheck.txt), [prior 47-test offline suite](evidence/tests/judgment-revalidation-v2-suite.txt), [prior 39-test budget suite](evidence/tests/challenge5-kimi-budget.txt), [summary with native confirmation](evidence/tests/summary.json), [C4 output](evidence/tests/challenge4.txt), [full native C3 output](evidence/tests/challenge3-final-native.txt). Earlier sandbox loopback and short source-map-read timeouts remain recorded; they are not counted as passes. Final native C3 passed all 78 tests. The corrected offline guard blocks both SDK client factories.

Canonical reproduction/inspection commands (the inference budget is already exhausted; do not start a new provider batch):
```powershell
.\.venv\Scripts\python.exe challenges/challenge5/revalidate_judgments.py
.\.venv\Scripts\python.exe challenges/challenge5/prepare_review.py
.\.venv\Scripts\python.exe -m unittest discover -s challenges/challenge5 -p test_*.py -v
```

### Report persistence and earlier test diagnostics

Frequent report replacement hit Windows invalid-argument/access-denied errors. The runner now writes complete JSON, retries transient destination locks briefly, returns an honestly named immutable checkpoint if needed and propagates disk/model/provider failures. Rejected judge responses instead mark a partial judgment result; they are not counted successful. It will not announce an unsaved destination as the result. Disk-failure/lock behavior has focused tests.

The earlier sandbox C3 attempt stalled before its interactive test body in asyncio/socketpair. A separate 60-second diagnostic stopped during mocked batch source-map reads. An earlier native run passed all 78 tests in 51.940s; the later final native result is 78 tests in 99.393s, recorded above. Neither interrupted diagnostic is counted as a pass. No unrelated GUI behavior was changed to conceal a timeout. [Earlier native log](evidence/tests/challenge3-final-native.txt), [final native log](evidence/final-verification-20261129/tests/challenge3-native.txt).

## Human review conversation demo — pending template

**DEMO / REVIEW TEMPLATE. No human reply or completed review is recorded.** This is retained for later use; the human-review deferral is recorded in the remaining-gates section. This can take place in the current **Codex conversation**: present real saved material, receive the human decisions/comments, then record those actual decisions. A dedicated human-review flow inside Desk has not been implemented; this documentation adds no slash command or UI.

### Assistant → reviewer: real saved case q28

The question, answer and judge output below are actual saved Kimi-run material, not a simulated model conversation.

**Actual saved question:**
```text
Who approves a refund above $500, and does one dollar need approval?
```

**Actual saved Kimi answer:**
```text
Finance managers must approve refunds above $500.00, and yes, even a one-dollar adjustment requires explicit approval before execution. [price-adjustments-and-refunds.md#2]
```

[Full answer/debug capture](evidence/kimi-validation/q28-answer.txt). Source: [price-adjustments-and-refunds.md](../../data/policies/price-adjustments-and-refunds.md), retrieved chunk `price-adjustments-and-refunds.md#2`. Full supplied context is in the original report.

**Actual source excerpts, original content/formatting:**

Chunk character span [116, 205) — whitespace_and_paired_prose_bold matching:
```text
All refunds require **explicit approval before execution**, even a one-dollar adjustment.
```

Chunk character span [295, 348) — whitespace matching:
```text
Finance managers must

approve amounts above $500.00.
```

**Actual saved judge assessment:**
```json
{
  "claims": [
    {
      "text": "Finance managers must approve refunds above $500.00.",
      "verdict": "supported",
      "evidence": "Finance managers must approve amounts above $500.00."
    },
    {
      "text": "Even a one-dollar adjustment requires explicit approval before execution.",
      "verdict": "supported",
      "evidence": "All refunds require explicit approval before execution, even a one-dollar adjustment."
    }
  ]
}
```

**Validator status:** v1 rejected formatting; offline v2 accepts both quotations without changing words. This is not a human verdict. The draft label maps approval requirements to this source chunk; source-label review is also pending.

**Review prompt template:** Compare both answer claims with the source excerpts and linked full context. Does the answer correctly state who approves refunds above $500 and whether even a one-dollar adjustment needs approval? Review the draft expected-source mapping separately. Explain disagreement or uncertainty with source references.

### Human → assistant: input pending

This is an unfilled form, **not an actual or hypothetical typed human verdict**:
```text
Finance-manager approval claim: [supported / unsupported / uncertain]
One-dollar approval claim: [supported / unsupported / uncertain]
Draft source-label mapping: [accept / needs correction / uncertain]
Comment and source reference: [pending]
Reviewer: [pending]
Review date: [pending]
Review status: PENDING — no human decision received
```

After an actual human reply in the Codex conversation, record only the supplied decisions, reviewer/date and comments in the canonical review packet. Asking for this demo, approving a provider batch or accepting formatting normalization does not complete human review.

## Final code review and local end-to-end verification — 29 November 2026

The current source was reviewed against all seven Build items, three Done When gates, two Stretch items and the three Break It prompts in the extracted PDF. Four implementation defects were fixed without changing golden labels or source data:

1. **Policy dates:** explicit order-placement dates now override “current/latest/now”; mixed named/ISO notation selects the first date in the placement clause. Bare “both boxes” no longer enables version comparison. [metadata.py](../../src/advanced_rag/metadata.py).
2. **Ledger continuity:** evaluation/demo resumes reject a different or missing report-bound ledger before client construction. [validation_budget.py](validation_budget.py).
3. **Chunk-loop progress:** targets at/below the64-token header reserve could cause a nonadvancing loop; invalid targets now fail explicitly while default240-token chunking is unchanged. [chunking.py](../../src/advanced_rag/chunking.py).
4. **Evidence wording:** this main record distinguishes fatal evaluation errors from explicitly partial judge-validation results; it does not claim every partial result exits nonzero.

| Fresh verification | Actual observed result | Evidence |
| --- | --- | --- |
| C5 focused tests |51 PASS, including policy-date, ledger, token-loop and previous integration/validator checks | [Log](evidence/final-verification-20261129/tests/challenge5-final-datecheck.txt) |
| C4 regressions |37 PASS | [Log](evidence/final-verification-20261129/tests/challenge4.txt) |
| C3 native regressions |78 PASS; completed separately after the earlier runner was interrupted | [Log](evidence/final-verification-20261129/tests/challenge3-native.txt) |
| Fresh real CPU index and retrieval |36 policy +200 product embeddings; isolated236 chunks/11 sources;40-case replay recall@5=.9750, MRR@5=.9458 | [Original fresh local phase](evidence/final-local-e2e-20261129/report.json) |
| Date regression probes |Historical/current/both-boxes source eligibility and mixed-format order/delivery dates pass | [Seven-query smoke](evidence/final-local-e2e-20261129/smoke.json), [mixed-date CPU probe](evidence/final-verification-20261129/policy-date-mixed-format.json) |
| Controlled SDK CLI/chat E2E |Two successful exchanges, original question +resolved intent, save/reset/load and invalid-citation rejection pass using real local retrieval | [Completed E2E](evidence/final-local-e2e-20261129-complete/report.json), [labelled mocked chat](evidence/final-local-e2e-20261129-complete/mocked-chat.txt) |

Actual fresh local commands included:

```powershell
.\.venv\Scripts\python.exe challenges/challenge5/e2e_local.py --output-dir challenges/challenge5/evidence/final-local-e2e-20261129
.\.venv\Scripts\python.exe challenges/challenge5/e2e_local.py --output-dir challenges/challenge5/evidence/final-local-e2e-20261129-complete --reuse-local-run challenges/challenge5/evidence/final-local-e2e-20261129/report.json
```

The first run completed its real local build/retrieval phase, then a controlled-provider fixture required a fee passage without explicitly asking for a fee. That failed attempt is preserved. The corrected fixture explicitly asks the fee and retains the source/version/citation checks; only mocked chat was rerun on the completed fresh index. Its answers and token values are controlled fixtures, **not new Kimi output**. Saved Kimi rewrites were reused as inputs for the40 local retrieval cases, not regenerated.

**No new inference occurred.** All66 protected historical files and the naive manifest remain unchanged. Read-only reconstruction matched the persisted hashes of all8 prior live rewrites,40 original-question answers and40 actual-answer/source-context judgments. Those96 calls remain historical, with the same exhausted budget. The provider/client/prompt path was not changed by these local fixes; this is not a fresh live-provider end-to-end claim.

**q16 remains open beyond its judge parser issue.** The real relevant chunk `shipping.md#2` reached the hybrid pool, but local reranking put it12th, outside keep5. The source says tracking is assigned only after dispatch; selected context omitted that fact and the saved Kimi answer refused. Fresh local replay preserves that miss. No hardcoded retrieval answer or label change hides it. Full-40 validated faithfulness and actual human spot checking remain pending. Optional PDF parsing, LLM reranking fallback and context redesign remain deferred.

[Final consolidated verification](evidence/final-verification-20261129/summary.json). The entire evidence folder is local-only/ignored at the user's explicit request. All reports, ledgers and raw responses remain unchanged. Only the verified disposable, non-reparse `challenges/challenge5/__pycache__/` directory was removed; source, tests and meaningful records were preserved. Models, databases, sessions, credentials and other projects were untouched by that cleanup. The simple [read.md](read.md) is a walkthrough, not an audit notebook.

## Remaining gates and exclusions

**User decision: human label/faithfulness review, including review of unresolved q16, is on hold until all challenges are finished.** It remains pending; neither the batch approval nor a review template is human signoff. Offline v2 recovered the 18 formatting cases; q16 remains rejected and full-40 validated faithfulness is unavailable. Output cleanup and a fresh live-provider run remain deferred. The separately attributed fresh local/mocked E2E checks above used no new inference. Do not mark the entire challenge complete.

LLM reranking fallback, context-window redesign/window scoring and optional PDF/layout parsing remain deferred. Oversized input errors remain explicit; no silent evidence truncation or skipping was introduced. The full catalog, separate advanced module/index, naive baseline, eight-command menu and Markdown-only ingest contract remain intact. Implementation was committed as `1c5b82ceff79c11d6808bb60e8ca35e0d838921b` on `ch05`; the user subsequently pushed it. This documentation reorganization remains uncommitted. No additional commit, amend, push, history rewrite or cloud change is performed here.

## Actual historical CLI/dispatcher answers


The following are exact original-account Claude responses from the real Desk dispatcher with provider streaming I/O on 28 November. The current default task route is Kimi, so these are explicitly historical outcomes, not claims that Kimi produced them. Full debug context, source IDs and usage are in the linked captures.

### q01

Typed question / captured dispatcher input:

```text
What is the current unopened stock return window and restocking fee?
```

Actual response:

```text
The current policy is Meridian Supply Co. - Returns Policy Update, POL-011, Version 2.0, effective 2025-10-01. It is the newer update. [returns-2025-10.md#1]

- **Return window:** Unopened, unused stock products may be requested for return within 45 calendar days after delivery. The day after delivery is day one, and a request received on day 45 qualifies for review. [returns-2025-10.md#1]
- **Restocking fee:** A 10% restocking fee applies to a discretionary return of conforming goods. It is calculated on the net merchandise value paid for the returned quantity, after the original bulk discount. [returns-2025-10.md#2]

This version applies to orders placed on or after October 1, 2025. Earlier orders are assessed under the version in force on the order date. [returns-2025-10.md#1]

The restocking fee does not apply to verified fulfillment errors, transit damage, or accepted warranty defects. [returns-2025-10.md#2]
```

[Full capture](evidence/provider-validation/q01-answer.txt).

### q02

Typed question / captured dispatcher input:

```text
For an order placed on September 15, 2025, what are the return window and fee?
```

Actual response:

```text
For an order placed on September 15, 2025, the applicable policy is the Returns Policy, POL-001, Version 1.0, effective 2025-01-01. It covers orders placed from January 1 through September 30, 2025, and the original order date selects the version [returns-2025-01.md#1].

- **Return window:** Unopened, unused stock products may be requested for return within 30 calendar days after delivery. The day after delivery is day one, and a request received on day 30 is inside the window [returns-2025-01.md#1].
- **Fee:** A 15% restocking fee applies to a discretionary return of conforming goods. It is calculated on the net merchandise value actually paid for the returned quantity, after its original bulk discount [returns-2025-01.md#2].
- **Other charges:** Original outbound shipping is not refundable for a change of mind, and the customer pays return freight [returns-2025-01.md#2].
- **Fee exceptions:** The restocking fee does not apply to verified shipping damage, a fulfillment error, or an accepted warranty claim [returns-2025-01.md#2].
```

[Full capture](evidence/provider-validation/q02-answer.txt).

### q03

Typed question / captured dispatcher input:

```text
Compare January and October 2025 return windows and restocking fees.
```

Actual response:

```text
**Comparison of the two 2025 returns policy versions**

| | January 2025 (POL-001, v1.0, effective 2025-01-01) | October 2025 (POL-011, v2.0, effective 2025-10-01, the newer update) |
|---|---|---|
| **Return window** | 30 calendar days after delivery [returns-2025-01.md#1] | 45 calendar days after delivery [returns-2025-10.md#1] |
| **Restocking fee** | 15% on a discretionary return of conforming goods [returns-2025-01.md#2] | 10% on a discretionary return of conforming goods [returns-2025-10.md#2] |

**Which version applies**
- v1.0 applies to orders placed from January 1 through September 30, 2025 [returns-2025-01.md#1].
- v2.0 applies to orders placed on or after October 1, 2025 [returns-2025-10.md#1].
- The order placement date selects the version, and delivery starts the return clock [returns-2025-10.md#1]. An earlier order is assessed under the version in force on its order date, even if delivery or the return request comes after October 1 [returns-2025-10.md#1].

**Unchanged between versions**
- Both versions calculate the fee on the net merchandise value paid for the returned quantity, after the original bulk discount [returns-2025-01.md#2][returns-2025-10.md#2].
- Neither refunds original outbound shipping for a change of mind, and the customer pays return freight [returns-2025-01.md#2][returns-2025-10.md#2].
- Neither charges a restocking fee for verified fulfillment errors or shipping/transit damage, or for accepted warranty claims [returns-2025-01.md#2][returns-2025-10.md#2].

**Day counting**
- In v1.0, the day after delivery is day one, and a request on day 30 is inside the window [returns-2025-01.md#1].
- In v2.0, the day after delivery is day one, and a request on day 45 qualifies for review. A request on day 46 requires an exception decision [returns-2025-10.md#1].
```

[Full capture](evidence/provider-validation/q03-answer.txt).


## Commit review — 2 December 2026

The requested SQLite storage in `src/ablation_table.sqlite3` and automatic evaluator updates are included with the pending model retry/accounting fixes. Transient provider codes are classified case-insensitively; failed attempts are counted once; visible text or tool output is never replayed after interruption; stream cleanup cannot mask the original outcome. All seven database summaries match the unchanged saved JSON exactly and SQLite integrity passes. Guarded local verification completed **204 passed, one optional cached CPU integration skipped** (C5 70, C4 37, C3 78, model retry regressions 20). [Actual test evidence](evidence/commit-review-20261202T134038Z/summary.json). No provider evaluation was run; historical live results and outstanding human-review gates remain unchanged.
