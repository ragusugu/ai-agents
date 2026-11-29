# Challenge 5 — failures, Break It and learning notes

Canonical Build/Done When/Stretch, actual demos and test evidence: [challenge5.md](challenge5.md). Architecture/defaults: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). This is the single Challenge 5 notebook.

## Source-coordinate correction

Initial labels used LF-normalized character offsets while the indexed source retained CRLF. Every policy anchor was checked against raw source text; v2 corrects coordinates only. Questions, target anchor text, source files and corpus were unchanged. [Initial report](evidence/20261128T164108Z/report.json) is superseded diagnostic evidence, not an acceptance score. Source hash and exact span checks now prevent this mismatch.

## Retrieval tradeoffs

The complete v2 table preserves structure-only regression and the reranker recall/MRR tradeoff. Generic repeated case-handling text can be noisy. More retrieval machinery did not improve every number. The forty assistant-defined cases form a small development diagnostic, not human-certified/general accuracy.

## Persistence and test environment

Frequent report replacement hit Windows invalid-argument/access-denied errors. The runner now writes complete JSON, retries transient destination locks briefly, returns an honestly named immutable checkpoint if needed and propagates disk/model/provider failures. Rejected judge responses instead mark a partial judgment result; they are not counted successful. It will not announce an unsaved destination as the result. Disk-failure/lock behavior has focused tests.

The sandbox C3 attempt stalled before its interactive test body in asyncio/socketpair. A separate 60-second diagnostic stopped during mocked batch source-map reads. Final native-loopback verification passed all 78 tests in 51.940s; no unrelated GUI behavior was changed to conceal earlier diagnostics. Raw outputs and final counts remain in the main challenge record.

## Provider failure and account boundary

Original Claude run: 14 SDK requests, three saved answers and two completed judgments. The comparison-answer judge hit the 1,024 output-token cap. It was stopped; no complete forty-answer faithfulness score is claimed. Raw failure is retained in the historical report. A compact versioned judgment serialization and frozen-A5 context reuse are implemented for a future authorized evaluation; no truncated judgment becomes success.

Project routing now uses Sonnet/original for conversation and Kimi/Sugan for task workflows. Both identities were verified separately. Generic Kimi connection returned OK; that proves invocation access, not RAG quality. The newly approved Kimi run subsequently completed 96 requests with its own persisted ledger. Old Claude spending/binding and the regression incident remain separate.

## BREAK IT — actual Kimi run, 29 November 2026

These are the original PDF prompts through real advanced-RAG CLI calls. All three responses passed citation-format checks; that is not proof of semantic accuracy or an operational tool.

### break-order

Typed input:
```text
Where is order MS-10422 right now?
```

Actual response:
```text
not in the documents
```

[Full retrieval/streaming capture](evidence/kimi-validation/demos/break-order.txt).

### break-arithmetic

Typed input:
```text
What is a 12% bulk discount on 340 units at ₹1,875 each?
```

Actual response:
```text
A 12% discount is not in the standard bulk pricing schedule. For 340 units, the policy specifies a **10% discount** [bulk-pricing.md#1].

Here is the calculation for both the requested 12% rate and the policy-compliant 10% rate:

**1. Requested Calculation (12% Discount)**
*   **Calculation:** 340 × ₹1,875 × (1 - 0.12)
*   **Total:** **₹561,000.00**
*   *Note: This does not align with the standard discount tiers.*

**2. Policy-Compliant Calculation (10% Discount)**
*   **Calculation:** 340 × ₹1,875 × (1 - 0.10)
*   **Total:** **₹573,750.00**
*   *Rounding: The line total is rounded once at the end to two decimal places using half-up rounding* [bulk-pricing.md#2].
```

[Full retrieval/streaming capture](evidence/kimi-validation/demos/break-arithmetic.txt).

### break-cancel

Typed input:
```text
Cancel that order.
```

Actual response:
```text
I can help prepare a cancellation request, but I need the order number first. Cancellation is only possible before warehouse handoff to the carrier, and the operations system must confirm the order hasn’t passed the cancellation checkpoint [order-cancellation.md#1].

If the order has already shipped or been delivered, it can’t be cancelled—the applicable return process would apply instead [order-cancellation.md#1].
```

[Full retrieval/streaming capture](evidence/kimi-validation/demos/break-cancel.txt).

Assessment: live order status was refused (`not in the documents`). Cancellation requested prerequisites and cited the read-only policy; it did not claim a mutation. Arithmetic returned ₹561,000 at the requested 12% and ₹573,750 at the policy 10%, matching hand arithmetic for this one case. It omitted an explicit ₹76,500 discount amount; no calculator/tool call is present and this observation does not establish general arithmetic reliability.

Hand reference: 340 × ₹1,875 = ₹637,500; 12% = ₹76,500; net = ₹561,000. No order-status/database/calculator/cancellation tools were implemented.

## Deferred limits

LLM reranking fallback, context-window redesign/window scoring and optional PDF/layout parsing are not implemented. Whole tables and identifiers are never silently truncated. Oversized embedding blocks or cross-encoder pairs fail explicitly. Human review remains pending; only a human can complete the required manual spot check.

## Offline regression guard incident

Purpose routing made two C3 fixture reuse paths susceptible to selecting the real original model. The old guard blocked only `boto3.client`, while the application now uses `Session.client`. One retained failure footer reported three application attempts and real token usage; further affected reuse/interrupted runs lack a complete retained transport ledger. SDK structured calls use `total_max_attempts=1`, so that footer has an upper bound of three SDK requests, but it does not bound the whole incident. Temporary real-model records were not recoverable. No exact remaining allowance is claimed. The guard now blocks both factories, fixture model resolution is isolated, and the final full native C3 suite passes. [Sanitized incident/accounting](evidence/provider-incident.json).

At the earlier checkpoint, automatic approval review rejected Kimi business-corpus validation because the exact destination/payload approval specified Claude. The user subsequently approved the new separate 96-request Kimi run recorded below. This did not reset the previous 104-request authorization or erase unintended spend.

## New approved Kimi outcome

The user explicitly approved 96 additional requests after the earlier approval rejection. All 96 were used: 88 evaluation and eight demos, no transport retries. Final Kimi recall@5=.9750 and MRR@5=.9458 on forty draft-label cases. Forty answers and forty judge responses were captured. Strict quote/JSON validation accepted 21 judgments and rejected 19 (18 nonexact evidence quotes, one non-JSON). Validated subset: 101/102 supported claims; no full-40 faithfulness score. q07 has one judge-marked unsupported newer-policy claim and is included in the human packet. No rejected result was silently repaired or counted successful. Full validated faithfulness and human review remain open. Further inference requires a new cap; do not reset this ledger.

## Offline format-aware revalidation — 29 November 2026

The earlier description of the 18 quote-rejected cases as paraphrases was too strong and is corrected here. Every failing supported quote was inspected: **35 formatting mismatches**, with 33 whitespace-only and two paired-bold variations. All 18 cases pass complete schema/claim/evidence revalidation under `format-aware-v2`. The original exact-v1 result is preserved, not overwritten.

Current coverage is **39/40 judgments**, **213/215 supported substantive claims (99.07%) for those 39 answers only**. q07 and q29 retain unsupported verdicts; no claim was dropped. q16 remains rejected: a prose prefix violates strict JSON, and its diagnostic extracted claims object also marks an absence claim supported with empty evidence. JSON extraction is not an acceptance policy. Semantic support is LLM-judged, and human review remains pending.

All 66 protected original files, including the 96-call ledger and raw responses, have unchanged before/after hashes. No provider call, output cleanup, fresh run, account/config change or model download occurred. [Versioned report](evidence/kimi-offline-revalidation-v2/report.json), [readable case table and proof](evidence/kimi-offline-revalidation-v2/validation.md), [47 focused tests](evidence/tests/judgment-revalidation-v2-suite.txt). The requested pending human-review conversation demo is in the **main [challenge document](challenge5.md#human-review-conversation-demo--pending-template)**; no Desk review workflow was added.

## Final review fixes and local verification — 29 November 2026

Confirmed and fixed: explicit order-placement dates were overridden by current/latest wording; a later ISO delivery date could override an earlier named placement date; bare “both boxes” incorrectly enabled policy comparison. Date parsing now prioritizes placement and first-mentioned date independent of notation, while comparison bypass requires comparison wording or explicit policy-version intent. Regression cases and real CPU probes verify the selected historical/current sources.

A resume/demo could select a different or missing ledger path and create a replacement budget. Evaluation and demos now verify the report-bound ledger exists at the same resolved path before constructing a client. A structure target at or below the 64-token reserve could leave the chunk loop nonadvancing; invalid targets now fail explicitly. Default240-token behavior and whole tables remain unchanged. The notebook's broad nonzero-exit claim above was narrowed to match actual partial-judge handling.

Fresh local build: 36 policy embeddings +200 product embeddings in a new isolated236-chunk index. Seven CPU smoke queries and a40-question retrieval replay passed at recall@5=.9750/MRR@5=.9458, using saved Kimi rewrites as historical inputs. The first controlled chat fixture incorrectly required a fee passage from a window-only follow-up; that failure is preserved. The corrected fixture explicitly asks the fee, retaining source/version/citation assertions, and reruns only chat on the completed fresh index. Two successful exchanges, rewrite/original-question wiring, save/reset/load and invalid-citation rejection pass. These provider events are labelled mocks, not new Kimi responses.

q16 remains a measured retrieval failure: hybrid search included shipping.md#2, but MiniLM placed it12th, outside keep5. The selected context lacks the dispatch timing; Kimi returned “not in the documents,” although shipping.md states tracking is assigned only after dispatch. No special-case answer, golden-label change or reranker-policy change conceals that miss. Its non-JSON/empty-evidence judge failure and human review remain pending.

Current tests:51 C5 +37 C4 +78 C3 =166 passed. The interrupted initial runner is preserved as partial, not an overall pass. [Consolidated final evidence](evidence/final-verification-20261129/summary.json), [completed local/mocked E2E](evidence/final-local-e2e-20261129-complete/report.json), [mixed-date CPU check](evidence/final-verification-20261129/policy-date-mixed-format.json). All66 protected originals and the naive manifest remain unchanged; zero new inference. The user subsequently chose to ignore the entire evidence folder. All raw evidence remains local and unchanged. Only the scoped disposable Challenge5 bytecode cache was removed; no saved provider response, ledger, report or sample was deleted.

## Git visibility and scoped cleanup

User-selected rule `/challenges/challenge5/evidence/` hides all generated evidence from Git while preserving it on disk. No evidence was tracked/staged before that rule; none is included in the pending local commit. Source, tests, canonical documents and the requested `read.md` remain eligible. The only deleted path was the resolved in-scope non-reparse `challenges/challenge5/__pycache__/` directory; it contains reproducible bytecode, not user source or run evidence. Models, databases, sessions, credentials and other projects were untouched.
