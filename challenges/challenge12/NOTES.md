# Challenge 12 — Break It and learning

[Checklist](challenge12.md), [plan](IMPLEMENTATION_PLAN.md).

## Break It

Pending actual one-line lead-prompt perturbation, missed-finding role/step attribution and cost-by-role analysis. C11's truncated partial audit is retained in its own NOTES and cannot be reused as a full500-order timing baseline.

## Failures

Branch creation first encountered Git's branch/tag ambiguity for ch11; no changes lost. Created ch12 from fully qualified refs/heads/ch11. Future branch operations use exact refs.

## Initial live baseline failure

All500source orders processed,10pricing findings, independent5finding source sample passed.13settled requests/USD1.1750244. Final summary alone was truncated at2048output tokens; original run status remainspartial. Tightened summary to100words/two limitations; recover only summary against preserved compact reports. A fair speed claim must use measured audit-phase times or explicitly label reconstructed/recovered end-to-end timing, never silently inflate the serial baseline with failed-summary cost/time.

SDK1.4 legacy automatic tracing emitted a deprecation warning in ordinary refund chat (shared62still passed; C11 conversation2/3). Fixed lazy audit-engine import and disabled deprecated A2A legacy auto tracing; actual project OTel instrumentation is C13 work. Targeted test, not another whole historical-suite rerun.

## Break It — actual lead prompt perturbation

Changed exactly one lead instruction: `Prefer batches of50 orders.` -> `Prefer batches of25 orders.` Actual Kimi plan changed10contiguous batches to20, still exact500-order coverage. Only the lead step was rerun; full changed audit quality/wall time is **unknown**, rather than called better/worse from a feeling. That limitation is the experiment's finding. Actual additional lead costUSD0.0089023/609tokens. Source-level plan and role/request ledger identify where increased fanout originates.

Neither completed audit missed a planted pricing mismatch (10/10,0false positives), so there is no missed pricing error to attribute. Policy-violation recall cannot be measured without missing operational facts/human labels; do not turn0reported findings into perfect policy recall.

## Where the tokens/cost went

| Role | Requests | Reported tokens | USD |
|---|---:|---:|---:|
| Multi lead | 1 | 452 | 0.0054483 |
| Pricing specialists | 20 | 76600 | 0.4866675 |
| Policy specialists | 20 | 111553 | 0.8639565 |
| Independent verifier | 2 | 2109 | 0.0237941 |
| Customer summariser | 1 | 2349 | 0.0357478 |
| Separate baseline summary recovery | 1 | 2508 | 0.0411103 |
| One-line lead perturbation | 1 | 609 | 0.0089023 |

Multi total44requests/193063tokens/USD1.4156142. Repeated complete policy documents dominate input cost; each specialist uses one read call and one report call. Accepted-work token ratio1.12240x, not the several-times expectation. Original failed single summary remains charged in original13-request/USD1.1750244case. New recovery+multi+variant46requests/USD1.4656268; C12total59requests/USD2.6406512.

## Actual timing and scope

Measured500-order audit phases: sequential86.309411s, concurrent54.662835s,1.57894x. Concurrent complete lifecycle67.971375s also beats the sequential audit phase alone, supporting the speed conclusion without counting failed-summary overhead against it. Original sequential lifecycle97.517551s was partial solely at summary; targeted recovery took6.497369s. No clean continuous full-lifecycle baseline is invented. All pricing workers used actual A2A1.0/loopback HTTP; model contexts fresh, maxactive3.

The first source filter exposed a scope error: complete500-order seed spansJuly2025-June2026, while2025-Q3contains127orders. C11's original prompts labelled itQ3incorrectly. Source dates/period claims corrected, original observations retained, and exact quarter requests now fail rather than silently becoming a seed audit.

[Actual comparison/variant/role ledger](evidence/recovery-20261203T071640Z/comparison.json). Sampling5positive findings establishes only those independent checks; deterministic source checks validate all reported price values, not all possible business-policy violations. Runtime evidence stays ignored; reproducible code and these observed results are versioned.
