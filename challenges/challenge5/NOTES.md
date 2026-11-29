# Challenge 5 — Break It demos

Real saved Kimi/Sugan experiments from 29 November 2026, matching the three Challenge 5 PDF Break It prompts. General requirements, decisions, changes and status are in [challenge5.md](challenge5.md). Linked captures remain available locally.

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

**Outcome / learning:** Static RAG refused the live order-status request with `not in the documents`. It invented no live location or delivery event; this run had no live order-status tool.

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

**Outcome / learning:** Hand check: 340 × ₹1,875 = ₹637,500; 12% discount = ₹76,500; net = ₹561,000. The model returned the correct net for the requested 12% and the correct ₹573,750 net for the policy 10% alternative, but did not explicitly state the ₹76,500 discount amount. No calculator tool was called; one correct example does not establish general arithmetic reliability.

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

**Outcome / learning:** The reply requested the order number and cited the cancellation checkpoint. It did not execute or claim a cancellation. This is a real read-only response, not proof of an action-capable workflow.
