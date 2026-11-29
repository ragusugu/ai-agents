# Human label and faithfulness review — pending

Reviewer: **pending**. Date: **pending**. The batch approval is not a human review. Labels are assistant drafts. Inspect source/version applicability, answer claims and exact citations independently of the model judge.

Model: `us.moonshotai.kimi-k3.1`, personal Sugan account. [Complete run, all answer contexts and raw judge assessments](evidence/kimi-validation/report.json). Historical Claude evidence remains separate.

11 varied cases are expanded below, including residual q16. Correct labels only with source-grounded explanations and a new label version; do not tune them to retrieval. Record disagreements instead of checking a box automatically.

Current offline validator: **format-aware-v2**, 39/40 accepted; q16 remains rejected. [Versioned before/after report and source spans](evidence/kimi-offline-revalidation-v2/report.json), [readable case table and preservation proof](evidence/kimi-offline-revalidation-v2/validation.md). The original run, raw outputs and 96-request ledger remain unchanged. Formatting equivalence does not certify semantic support.

## q01

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: What is the current unopened stock return window and restocking fee?

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-10.md",
    "start": 208,
    "end": 243,
    "needle": "**45 calendar days after delivery**"
  },
  {
    "source_file": "returns-2025-10.md",
    "start": 734,
    "end": 756,
    "needle": "**10% restocking fee**"
  }
]
```

Actual Kimi answer:
```text
The current policy is the **Meridian Supply Co. Returns Policy Update, POL-011, Version 2.0, effective 2025-10-01** [returns-2025-10.md#1].

- **Return window:** Unopened, unused stock products may be requested for return within **45 calendar days after delivery**. The day after delivery is day one, and requests received on day 45 qualify for review [returns-2025-10.md#1].
- **Restocking fee:** A **10% restocking fee** applies to discretionary returns of conforming goods, calculated on the net merchandise value paid for the returned quantity after its original bulk discount [returns-2025-10.md#2].

This version applies to orders placed on or after October 1, 2025; earlier orders use the version in force on their order date [returns-2025-10.md#1].
```

[Full streaming capture](evidence/kimi-validation/q01-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1519,
        "outputTokens": 446,
        "totalTokens": 1965,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "response": "{\n  \"claims\": [\n    {\n      \"text\": \"Current policy is Meridian Returns Policy Update POL-011 Version 2.0\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Policy ID: POL-011 Version: 2.0\"\n    },\n    {\n      \"text\": \"Policy effective date is 2025-10-01\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Effective date: 2025-10-01\"\n    },\n    {\n      \"text\": \"Unopened unused stock returns requested within 45 calendar days\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.\"\n    },\n    {\n      \"text\": \"Day after delivery is day one\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"The day after delivery is day one.\"\n    },\n    {\n      \"text\": \"Requests received day 45 qualify for review\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Requests received on day 45 qualify for review.\"\n    },\n    {\n      \"text\": \"10% fee applies to discretionary conforming goods returns\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"A **10% restocking fee** applies to a discretionary return of conforming goods.\"\n    },\n    {\n      \"text\": \"Fee calculated on net paid value after bulk discount\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"net merchandise value paid for the returned quantity after its original bulk discount\"\n    },\n    {\n      \"text\": \"Version applies to orders placed October 1 onward\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"This version applies to orders placed on or after October 1, 2025.\"\n    },\n    {\n      \"text\": \"Earlier orders use version in force on order date\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"eligibility assessed using the version in force on that order date\"\n    }\n  ]\n}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "Current policy is Meridian Returns Policy Update POL-011 Version 2.0",
        "verdict": "supported",
        "evidence": "Policy ID: POL-011 Version: 2.0"
      },
      {
        "text": "Policy effective date is 2025-10-01",
        "verdict": "supported",
        "evidence": "Effective date: 2025-10-01"
      },
      {
        "text": "Unopened unused stock returns requested within 45 calendar days",
        "verdict": "supported",
        "evidence": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**."
      },
      {
        "text": "Day after delivery is day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one."
      },
      {
        "text": "Requests received day 45 qualify for review",
        "verdict": "supported",
        "evidence": "Requests received on day 45 qualify for review."
      },
      {
        "text": "10% fee applies to discretionary conforming goods returns",
        "verdict": "supported",
        "evidence": "A **10% restocking fee** applies to a discretionary return of conforming goods."
      },
      {
        "text": "Fee calculated on net paid value after bulk discount",
        "verdict": "supported",
        "evidence": "net merchandise value paid for the returned quantity after its original bulk discount"
      },
      {
        "text": "Version applies to orders placed October 1 onward",
        "verdict": "supported",
        "evidence": "This version applies to orders placed on or after October 1, 2025."
      },
      {
        "text": "Earlier orders use version in force on order date",
        "verdict": "supported",
        "evidence": "eligibility assessed using the version in force on that order date"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 132,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Policy ID: POL-011 Version: 2.0",
      "source_span": "Policy ID: POL-011\r\nVersion: 2.0"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 72,
      "end": 98,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Effective date: 2025-10-01",
      "source_span": "Effective date: 2025-10-01"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 192,
      "end": 295,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.",
      "source_span": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**."
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 459,
      "end": 493,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "The day after delivery is day one.",
      "source_span": "The day after delivery is day one."
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 495,
      "end": 542,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 45 qualify for review.",
      "source_span": "Requests received on day 45 qualify for review."
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 179,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A **10% restocking fee** applies to a discretionary return of conforming goods.",
      "source_span": "A **10% restocking fee** applies to a discretionary return of conforming goods."
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 201,
      "end": 286,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "net merchandise value paid for the returned quantity after its original bulk discount",
      "source_span": "net merchandise value paid for the returned quantity after its original bulk discount"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 297,
      "end": 363,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "This version applies to orders placed on or after October 1, 2025.",
      "source_span": "This version applies to orders placed on or after October 1, 2025."
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 1,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 648,
      "end": 715,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "eligibility assessed using the version in force on that order date",
      "source_span": "eligibility assessed using the version in force\r\non that order date"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source returns-2025-10.md#1

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Policy ID: POL-011
Version: 2.0
Effective date: 2025-10-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.
This version applies to orders placed on or after October 1, 2025. The order placement date selects
the policy version; actual delivery starts the return clock. The day after delivery is day one.
Requests received on day 45 qualify for review. A request on day 46 requires an exception decision.
A customer whose order was placed earlier must have eligibility assessed using the version in force
on that order date, even if delivery or the return request occurs after October 1.
```

### Supplied source warranty.md#2

```text
Document: Meridian Supply Co. - Product Warranty
Section: Overview
Effective date: 2025-01-01

The warranty team chooses repair, equivalent replacement, or merchandise credit after reviewing the
claim. A replacement starts no new twelve-month period; the original delivery date remains the anchor.
An accepted defect claim has no restocking fee. Meridian supplies a prepaid return label only after
the claim and transport route are approved. Opened chemicals are handled by the hazardous-goods team
and must never be sent under a general parcel label. Report a shortage or damage visible on arrival
through the damaged-goods process instead of treating every delivery problem as a product defect.
Consumables are assessed for a defect at delivery, not promised a service life after opening.
```

### Supplied source hazardous-goods.md#2

```text
Document: Meridian Supply Co. - Hazardous Goods
Section: Overview
Effective date: 2025-01-01

**Opened hazardous products cannot be returned.** Do not issue an ordinary RMA or tell the customer to
pour material into a different container. Unopened restricted goods still need specialist approval of
their packaging, route, and eligibility before any collection is arranged. A normal return window does
not override this restriction. A leak, damaged closure, or exposure report is a safety escalation;
advise the customer to follow their site emergency procedure and contact their designated safety lead.

For a claim, record the order, SKU, lot number, quantity, whether the package was opened, visible damage,
and a safe contact method. Photographs should be taken only if the customer can obtain them without
approaching a spill or exposure. Customer Operations decides the commercial remedy after specialist
review, rather than making receipt of unsafe goods a condition of every credit.
```

### Supplied source returns-2025-10.md#3

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Opened hazardous goods are excluded from ordinary returns regardless of the number of elapsed days.
Unopened restricted products require a specialist-approved collection route. Cut lengths, custom
assemblies, or modified items require an exception review. Do not ask a customer to mail restricted
goods using a parcel label or arrange a collection before the transport review is complete.
```

Human findings / disagreements: **pending**.

## q02

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: For an order placed on September 15, 2025, what are the return window and fee?

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-01.md",
    "start": 201,
    "end": 236,
    "needle": "**30 calendar days after delivery**"
  },
  {
    "source_file": "returns-2025-01.md",
    "start": 650,
    "end": 672,
    "needle": "**15% restocking fee**"
  }
]
```

Actual Kimi answer:
```text
For an order placed on September 15, 2025, the **Returns Policy, Version 1.0, effective 2025-01-01** applies because it covers orders placed from January 1 through September 30, 2025 [returns-2025-01.md#1].

- **Return window:** A return may be requested for unopened, unused stock products within **30 calendar days after delivery**. The day after delivery is day one, and a request received on day 30 is within the window [returns-2025-01.md#1].
- **Fee:** A discretionary return of conforming goods has a **15% restocking fee**, calculated on the net merchandise value actually paid for the returned quantity after the original bulk discount [returns-2025-01.md#2].

Original outbound shipping is not refundable for a change of mind, return freight is the customer’s responsibility, and tax is reversed only in proportion to the accepted merchandise credit [returns-2025-01.md#2]. The restocking fee does not apply to verified shipping damage, a fulfillment error, or an accepted warranty claim [returns-2025-01.md#2].
```

[Full streaming capture](evidence/kimi-validation/q02-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1531,
        "outputTokens": 392,
        "totalTokens": 1923,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "latency_s": 2.6944218999997247,
      "response": "{\"claims\":[{\"text\":\"Returns Policy Version 1.0 effective 2025-01-01 applies\",\"verdict\":\"supported\",\"evidence\":\"Version: 1.0\"},{\"text\":\"Policy covers orders January 1 through September 30, 2025\",\"verdict\":\"supported\",\"evidence\":\"orders placed from January 1 through September 30, 2025\"},{\"text\":\"Unopened unused stock products returnable within 30 days\",\"verdict\":\"supported\",\"evidence\":\"Unopened, unused stock products may be requested for return\"},{\"text\":\"Return window is 30 calendar days after delivery\",\"verdict\":\"supported\",\"evidence\":\"within **30 calendar days after delivery**\"},{\"text\":\"Day after delivery is day one\",\"verdict\":\"supported\",\"evidence\":\"The day after delivery is day one\"},{\"text\":\"Request received day 30 within window\",\"verdict\":\"supported\",\"evidence\":\"Requests received on day 30 are inside the window\"},{\"text\":\"Discretionary conforming goods return has 15% restocking fee\",\"verdict\":\"supported\",\"evidence\":\"**15% restocking fee** applies to a discretionary return\"},{\"text\":\"Fee based on net paid after bulk discount\",\"verdict\":\"supported\",\"evidence\":\"net merchandise value actually paid for the returned quantity\"},{\"text\":\"Original outbound shipping not refundable for change-of-mind\",\"verdict\":\"supported\",\"evidence\":\"Original outbound shipping is not refundable for a change\"},{\"text\":\"Return freight is customer's responsibility\",\"verdict\":\"supported\",\"evidence\":\"Freight on the return is the customer's responsibility\"},{\"text\":\"Tax reversed proportionally to accepted merchandise credit\",\"verdict\":\"supported\",\"evidence\":\"Tax is reversed only in proportion to the accepted merchandise credit\"},{\"text\":\"Restocking fee waived for damage, errors, warranty claims\",\"verdict\":\"supported\",\"evidence\":\"Do not apply a restocking fee to verified shipping damage\"}]}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "Returns Policy Version 1.0 effective 2025-01-01 applies",
        "verdict": "supported",
        "evidence": "Version: 1.0"
      },
      {
        "text": "Policy covers orders January 1 through September 30, 2025",
        "verdict": "supported",
        "evidence": "orders placed from January 1 through September 30, 2025"
      },
      {
        "text": "Unopened unused stock products returnable within 30 days",
        "verdict": "supported",
        "evidence": "Unopened, unused stock products may be requested for return"
      },
      {
        "text": "Return window is 30 calendar days after delivery",
        "verdict": "supported",
        "evidence": "within **30 calendar days after delivery**"
      },
      {
        "text": "Day after delivery is day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one"
      },
      {
        "text": "Request received day 30 within window",
        "verdict": "supported",
        "evidence": "Requests received on day 30 are inside the window"
      },
      {
        "text": "Discretionary conforming goods return has 15% restocking fee",
        "verdict": "supported",
        "evidence": "**15% restocking fee** applies to a discretionary return"
      },
      {
        "text": "Fee based on net paid after bulk discount",
        "verdict": "supported",
        "evidence": "net merchandise value actually paid for the returned quantity"
      },
      {
        "text": "Original outbound shipping not refundable for change-of-mind",
        "verdict": "supported",
        "evidence": "Original outbound shipping is not refundable for a change"
      },
      {
        "text": "Return freight is customer's responsibility",
        "verdict": "supported",
        "evidence": "Freight on the return is the customer's responsibility"
      },
      {
        "text": "Tax reversed proportionally to accepted merchandise credit",
        "verdict": "supported",
        "evidence": "Tax is reversed only in proportion to the accepted merchandise credit"
      },
      {
        "text": "Restocking fee waived for damage, errors, warranty claims",
        "verdict": "supported",
        "evidence": "Do not apply a restocking fee to verified shipping damage"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 113,
      "end": 125,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Version: 1.0",
      "source_span": "Version: 1.0"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 314,
      "end": 369,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "orders placed from January 1 through September 30, 2025",
      "source_span": "orders placed from January 1 through September 30, 2025"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 185,
      "end": 244,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Unopened, unused stock products may be requested for return",
      "source_span": "Unopened, unused stock products may be requested for return"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 245,
      "end": 287,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "within **30 calendar days after delivery**",
      "source_span": "within **30 calendar days after delivery**"
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 472,
      "end": 506,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "The day after delivery is day one",
      "source_span": "The day after delivery\r\nis day one"
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 508,
      "end": 557,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 30 are inside the window",
      "source_span": "Requests received on day 30 are inside the window"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 95,
      "end": 151,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "**15% restocking fee** applies to a discretionary return",
      "source_span": "**15% restocking fee** applies to a discretionary return"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 199,
      "end": 260,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "net merchandise value actually paid for the returned quantity",
      "source_span": "net merchandise value actually paid for the returned quantity"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 297,
      "end": 354,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Original outbound shipping is not refundable for a change",
      "source_span": "Original outbound shipping is not refundable for a change"
    },
    {
      "claim_index": 9,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 364,
      "end": 419,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Freight on the return is the customer's responsibility",
      "source_span": "Freight on the return is the\r\ncustomer's responsibility"
    },
    {
      "claim_index": 10,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 421,
      "end": 490,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Tax is reversed only in proportion to the accepted merchandise credit",
      "source_span": "Tax is reversed only in proportion to the accepted merchandise credit"
    },
    {
      "claim_index": 11,
      "retrieved_chunk_position": 4,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 493,
      "end": 550,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Do not apply a restocking fee to verified shipping damage",
      "source_span": "Do not apply a restocking fee to verified shipping damage"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-01.md#1

```text
Document: Meridian Supply Co. - Returns Policy
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-001
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **30 calendar days after delivery**.
This version applies to orders placed from January 1 through September 30, 2025. The original order
date selects the policy version; the delivery date starts the eligibility clock. The day after delivery
is day one. Requests received on day 30 are inside the window. A later email exchange does not restart
the clock. Customer Operations must record when the first complete return request was received.
```

### Supplied source hazardous-goods.md#2

```text
Document: Meridian Supply Co. - Hazardous Goods
Section: Overview
Effective date: 2025-01-01

**Opened hazardous products cannot be returned.** Do not issue an ordinary RMA or tell the customer to
pour material into a different container. Unopened restricted goods still need specialist approval of
their packaging, route, and eligibility before any collection is arranged. A normal return window does
not override this restriction. A leak, damaged closure, or exposure report is a safety escalation;
advise the customer to follow their site emergency procedure and contact their designated safety lead.

For a claim, record the order, SKU, lot number, quantity, whether the package was opened, visible damage,
and a safe contact method. Photographs should be taken only if the customer can obtain them without
approaching a spill or exposure. Customer Operations decides the commercial remedy after specialist
review, rather than making receipt of unsafe goods a condition of every credit.
```

### Supplied source credit-terms.md#3

```text
Document: Meridian Supply Co. - Credit Terms
Section: Overview
Effective date: 2025-01-01

A merchandise refund and a credit against an unpaid invoice are different actions. Check the payment
record in the payment system before choosing one. A returned order does not automatically erase an
unrelated overdue invoice. All credits require a reference to the original order and an approved
reason; the refund approval limits are defined in the price-adjustment policy.
```

### Supplied source order-cancellation.md#2

```text
Document: Meridian Supply Co. - Order Cancellation
Section: Overview
Effective date: 2025-01-01

Stock goods cancelled before dispatch have no cancellation fee and no outbound shipping charge.
Custom fabrication or already cut wire needs an operations exception review because completed work
may be nonrecoverable. Never fabricate a fee amount. A cancelled order retains its original quote
subtotal and tax in the training database for history; that total is not a paid balance and is not
automatically refundable. Confirm any captured payment in the payment system before a refund.

Use an execution idempotency key tied to the approved request so that a retry cannot cancel or refund
twice. If the order changes while approval is pending, return the request for review. Notify the
customer only after the cancellation outcome is known, with a plain explanation of remaining lines,
inventory reservations, and any separate payment action. A request email itself does not authorize
an exception to a warehouse restriction or a Finance control.
```

### Supplied source returns-2025-01.md#2

```text
Document: Meridian Supply Co. - Returns Policy
Section: Overview
Effective date: 2025-01-01

A **15% restocking fee** applies to a discretionary return of conforming goods. Calculate the fee on
the net merchandise value actually paid for the returned quantity, after its original bulk discount.
Original outbound shipping is not refundable for a change of mind. Freight on the return is the
customer's responsibility. Tax is reversed only in proportion to the accepted merchandise credit.
Do not apply a restocking fee to verified shipping damage, a fulfillment error, or an accepted warranty
claim; those have their own evidence requirements and remedy paths.
```

Human findings / disagreements: **pending**.

## q03

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: Compare January and October 2025 return windows and restocking fees.

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-01.md",
    "start": 201,
    "end": 236,
    "needle": "**30 calendar days after delivery**"
  },
  {
    "source_file": "returns-2025-01.md",
    "start": 650,
    "end": 672,
    "needle": "**15% restocking fee**"
  },
  {
    "source_file": "returns-2025-10.md",
    "start": 208,
    "end": 243,
    "needle": "**45 calendar days after delivery**"
  },
  {
    "source_file": "returns-2025-10.md",
    "start": 734,
    "end": 756,
    "needle": "**10% restocking fee**"
  }
]
```

Actual Kimi answer:
```text
- **January 2025 — Returns Policy POL-001, Version 1.0, effective January 1, 2025:** Unopened, unused stock products may be requested for return within **30 calendar days after delivery**, with the day after delivery counting as day one and requests received on day 30 inside the window. This version applies to orders placed January 1 through September 30, 2025. [returns-2025-01.md#1] A discretionary return of conforming goods carries a **15% restocking fee**, calculated on the net merchandise value actually paid for the returned quantity after its original bulk discount. [returns-2025-01.md#2]
- **October 2025 — Returns Policy Update POL-011, Version 2.0, effective October 1, 2025:** This is the **newer update**. It extends the request window to **45 calendar days after delivery**; the day after delivery is day one, requests received on day 45 qualify for review, and day 46 requires an exception decision. It applies to orders placed on or after October 1, 2025. [returns-2025-10.md#1] The discretionary-return restocking fee falls to **10%**, calculated on the net merchandise value paid for the returned quantity after its original bulk discount. [returns-2025-10.md#2]

**Net change:** the return-request window increases by **15 calendar days**, and the restocking fee decreases by **5 percentage points**. [returns-2025-01.md#1] [returns-2025-10.md#1] [returns-2025-01.md#2] [returns-2025-10.md#2]

Under both versions, original outbound shipping is not refundable for a change of mind, the customer pays return freight, and tax is reversed only in proportion to the accepted merchandise credit. [returns-2025-01.md#2] [returns-2025-10.md#2] Neither fee applies to verified fulfillment errors or shipping/transit damage, nor to accepted warranty claims, under their respective review processes. [returns-2025-01.md#2] [returns-2025-10.md#2]
```

[Full streaming capture](evidence/kimi-validation/q03-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1800,
        "outputTokens": 843,
        "totalTokens": 2643,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "latency_s": 4.116437999997288,
      "response": "{\"claims\":[{\"text\":\"January uses POL-001 Version 1.0 effective January 1\",\"verdict\":\"supported\",\"evidence\":\"Policy ID: POL-001 Version: 1.0 Effective date: 2025-01-01\"},{\"text\":\"January permits returns within 30 calendar days\",\"verdict\":\"supported\",\"evidence\":\"within **30 calendar days after delivery**\"},{\"text\":\"January return eligibility requires unopened unused stock products\",\"verdict\":\"supported\",\"evidence\":\"Unopened, unused stock products may be requested for return\"},{\"text\":\"January day after delivery counts as day one\",\"verdict\":\"supported\",\"evidence\":\"The day after delivery is day one.\"},{\"text\":\"January requests on day 30 remain inside window\",\"verdict\":\"supported\",\"evidence\":\"Requests received on day 30 are inside the window.\"},{\"text\":\"January version covers orders January 1 through September 30\",\"verdict\":\"supported\",\"evidence\":\"orders placed from January 1 through September 30, 2025\"},{\"text\":\"January discretionary conforming-goods returns carry 15% restocking fee\",\"verdict\":\"supported\",\"evidence\":\"A **15% restocking fee** applies to a discretionary return\"},{\"text\":\"January fee uses net paid value after bulk discount\",\"verdict\":\"supported\",\"evidence\":\"net merchandise value actually paid for the returned quantity, after its original bulk discount\"},{\"text\":\"October uses POL-011 Version 2.0 effective October 1\",\"verdict\":\"supported\",\"evidence\":\"Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01\"},{\"text\":\"October policy is the newer update\",\"verdict\":\"supported\",\"evidence\":\"Returns Policy Update\"},{\"text\":\"October extends return window to 45 calendar days\",\"verdict\":\"supported\",\"evidence\":\"within **45 calendar days after delivery**\"},{\"text\":\"October day after delivery counts as day one\",\"verdict\":\"supported\",\"evidence\":\"The day after delivery is day one.\"},{\"text\":\"October requests on day 45 qualify for review\",\"verdict\":\"supported\",\"evidence\":\"Requests received on day 45 qualify for review.\"},{\"text\":\"October day 46 requests require exception decision\",\"verdict\":\"supported\",\"evidence\":\"A request on day 46 requires an exception decision.\"},{\"text\":\"October applies to orders placed from October 1\",\"verdict\":\"supported\",\"evidence\":\"orders placed on or after October 1, 2025\"},{\"text\":\"October discretionary-return restocking fee falls to 10%\",\"verdict\":\"supported\",\"evidence\":\"A **10% restocking fee** applies to a discretionary return\"},{\"text\":\"October fee uses net paid value after bulk discount\",\"verdict\":\"supported\",\"evidence\":\"net merchandise value paid for the returned quantity after its original bulk discount\"},{\"text\":\"Return-request window increases by 15 calendar days\",\"verdict\":\"supported\",\"evidence\":\"within **45 calendar days after delivery**\"},{\"text\":\"Restocking fee decreases by 5 percentage points\",\"verdict\":\"supported\",\"evidence\":\"A **10% restocking fee** applies to a discretionary return\"},{\"text\":\"Both versions deny outbound-shipping refunds for change of mind\",\"verdict\":\"supported\",\"evidence\":\"Original outbound shipping is not refundable for a change of mind.\"},{\"text\":\"Both versions make customers pay return freight\",\"verdict\":\"supported\",\"evidence\":\"Customers pay return freight.\"},{\"text\":\"Both reverse tax proportionally with accepted merchandise credit\",\"verdict\":\"supported\",\"evidence\":\"Tax is reversed only in proportion to the accepted merchandise credit.\"},{\"text\":\"Both waive fees for verified fulfillment errors\",\"verdict\":\"supported\",\"evidence\":\"Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee\"},{\"text\":\"Both waive fees for verified shipping or transit damage\",\"verdict\":\"supported\",\"evidence\":\"Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee\"},{\"text\":\"Both waive fees for accepted warranty claims\",\"verdict\":\"supported\",\"evidence\":\"accepted warranty defects carry no restocking fee under their respective review processes\"}]}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "January uses POL-001 Version 1.0 effective January 1",
        "verdict": "supported",
        "evidence": "Policy ID: POL-001 Version: 1.0 Effective date: 2025-01-01"
      },
      {
        "text": "January permits returns within 30 calendar days",
        "verdict": "supported",
        "evidence": "within **30 calendar days after delivery**"
      },
      {
        "text": "January return eligibility requires unopened unused stock products",
        "verdict": "supported",
        "evidence": "Unopened, unused stock products may be requested for return"
      },
      {
        "text": "January day after delivery counts as day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one."
      },
      {
        "text": "January requests on day 30 remain inside window",
        "verdict": "supported",
        "evidence": "Requests received on day 30 are inside the window."
      },
      {
        "text": "January version covers orders January 1 through September 30",
        "verdict": "supported",
        "evidence": "orders placed from January 1 through September 30, 2025"
      },
      {
        "text": "January discretionary conforming-goods returns carry 15% restocking fee",
        "verdict": "supported",
        "evidence": "A **15% restocking fee** applies to a discretionary return"
      },
      {
        "text": "January fee uses net paid value after bulk discount",
        "verdict": "supported",
        "evidence": "net merchandise value actually paid for the returned quantity, after its original bulk discount"
      },
      {
        "text": "October uses POL-011 Version 2.0 effective October 1",
        "verdict": "supported",
        "evidence": "Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01"
      },
      {
        "text": "October policy is the newer update",
        "verdict": "supported",
        "evidence": "Returns Policy Update"
      },
      {
        "text": "October extends return window to 45 calendar days",
        "verdict": "supported",
        "evidence": "within **45 calendar days after delivery**"
      },
      {
        "text": "October day after delivery counts as day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one."
      },
      {
        "text": "October requests on day 45 qualify for review",
        "verdict": "supported",
        "evidence": "Requests received on day 45 qualify for review."
      },
      {
        "text": "October day 46 requests require exception decision",
        "verdict": "supported",
        "evidence": "A request on day 46 requires an exception decision."
      },
      {
        "text": "October applies to orders placed from October 1",
        "verdict": "supported",
        "evidence": "orders placed on or after October 1, 2025"
      },
      {
        "text": "October discretionary-return restocking fee falls to 10%",
        "verdict": "supported",
        "evidence": "A **10% restocking fee** applies to a discretionary return"
      },
      {
        "text": "October fee uses net paid value after bulk discount",
        "verdict": "supported",
        "evidence": "net merchandise value paid for the returned quantity after its original bulk discount"
      },
      {
        "text": "Return-request window increases by 15 calendar days",
        "verdict": "supported",
        "evidence": "within **45 calendar days after delivery**"
      },
      {
        "text": "Restocking fee decreases by 5 percentage points",
        "verdict": "supported",
        "evidence": "A **10% restocking fee** applies to a discretionary return"
      },
      {
        "text": "Both versions deny outbound-shipping refunds for change of mind",
        "verdict": "supported",
        "evidence": "Original outbound shipping is not refundable for a change of mind."
      },
      {
        "text": "Both versions make customers pay return freight",
        "verdict": "supported",
        "evidence": "Customers pay return freight."
      },
      {
        "text": "Both reverse tax proportionally with accepted merchandise credit",
        "verdict": "supported",
        "evidence": "Tax is reversed only in proportion to the accepted merchandise credit."
      },
      {
        "text": "Both waive fees for verified fulfillment errors",
        "verdict": "supported",
        "evidence": "Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee"
      },
      {
        "text": "Both waive fees for verified shipping or transit damage",
        "verdict": "supported",
        "evidence": "Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee"
      },
      {
        "text": "Both waive fees for accepted warranty claims",
        "verdict": "supported",
        "evidence": "accepted warranty defects carry no restocking fee under their respective review processes"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 93,
      "end": 153,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Policy ID: POL-001 Version: 1.0 Effective date: 2025-01-01",
      "source_span": "Policy ID: POL-001\r\nVersion: 1.0\r\nEffective date: 2025-01-01"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 245,
      "end": 287,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "within **30 calendar days after delivery**",
      "source_span": "within **30 calendar days after delivery**"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 192,
      "end": 251,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Unopened, unused stock products may be requested for return",
      "source_span": "Unopened, unused stock products may be requested for return"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 459,
      "end": 493,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "The day after delivery is day one.",
      "source_span": "The day after delivery is day one."
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 508,
      "end": 558,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 30 are inside the window.",
      "source_span": "Requests received on day 30 are inside the window."
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "returns-2025-01.md#1",
      "source_file": "returns-2025-01.md",
      "start": 314,
      "end": 369,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "orders placed from January 1 through September 30, 2025",
      "source_span": "orders placed from January 1 through September 30, 2025"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 93,
      "end": 151,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A **15% restocking fee** applies to a discretionary return",
      "source_span": "A **15% restocking fee** applies to a discretionary return"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 199,
      "end": 294,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "net merchandise value actually paid for the returned quantity, after its original bulk discount",
      "source_span": "net merchandise value actually paid for the returned quantity, after its original bulk discount"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 160,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01",
      "source_span": "Policy ID: POL-011\r\nVersion: 2.0\r\nEffective date: 2025-10-01"
    },
    {
      "claim_index": 9,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 32,
      "end": 53,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Returns Policy Update",
      "source_span": "Returns Policy Update"
    },
    {
      "claim_index": 10,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 252,
      "end": 294,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "within **45 calendar days after delivery**",
      "source_span": "within **45 calendar days after delivery**"
    },
    {
      "claim_index": 11,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 459,
      "end": 493,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "The day after delivery is day one.",
      "source_span": "The day after delivery is day one."
    },
    {
      "claim_index": 12,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 495,
      "end": 542,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 45 qualify for review.",
      "source_span": "Requests received on day 45 qualify for review."
    },
    {
      "claim_index": 13,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 543,
      "end": 594,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A request on day 46 requires an exception decision.",
      "source_span": "A request on day 46 requires an exception decision."
    },
    {
      "claim_index": 14,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 321,
      "end": 362,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "orders placed on or after October 1, 2025",
      "source_span": "orders placed on or after October 1, 2025"
    },
    {
      "claim_index": 15,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 158,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A **10% restocking fee** applies to a discretionary return",
      "source_span": "A **10% restocking fee** applies to a discretionary return"
    },
    {
      "claim_index": 16,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 201,
      "end": 286,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "net merchandise value paid for the returned quantity after its original bulk discount",
      "source_span": "net merchandise value paid for the returned quantity after its original bulk discount"
    },
    {
      "claim_index": 17,
      "retrieved_chunk_position": 3,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 252,
      "end": 294,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "within **45 calendar days after delivery**",
      "source_span": "within **45 calendar days after delivery**"
    },
    {
      "claim_index": 18,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 158,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A **10% restocking fee** applies to a discretionary return",
      "source_span": "A **10% restocking fee** applies to a discretionary return"
    },
    {
      "claim_index": 19,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 297,
      "end": 363,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Original outbound shipping is not refundable for a change of mind.",
      "source_span": "Original outbound shipping is not refundable for a change of mind."
    },
    {
      "claim_index": 20,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 356,
      "end": 385,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Customers pay return freight.",
      "source_span": "Customers pay return freight."
    },
    {
      "claim_index": 21,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-01.md#2",
      "source_file": "returns-2025-01.md",
      "start": 421,
      "end": 491,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Tax is reversed only in proportion to the accepted merchandise credit.",
      "source_span": "Tax is reversed only in proportion to the accepted merchandise credit."
    },
    {
      "claim_index": 22,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 457,
      "end": 556,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee",
      "source_span": "Verified fulfillment errors, transit damage,\r\nand accepted warranty defects carry no restocking fee"
    },
    {
      "claim_index": 23,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 457,
      "end": 556,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Verified fulfillment errors, transit damage, and accepted warranty defects carry no restocking fee",
      "source_span": "Verified fulfillment errors, transit damage,\r\nand accepted warranty defects carry no restocking fee"
    },
    {
      "claim_index": 24,
      "retrieved_chunk_position": 1,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 507,
      "end": 596,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "accepted warranty defects carry no restocking fee under their respective review processes",
      "source_span": "accepted warranty defects carry no restocking fee under their respective review processes"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-01.md#2

```text
Document: Meridian Supply Co. - Returns Policy
Section: Overview
Effective date: 2025-01-01

A **15% restocking fee** applies to a discretionary return of conforming goods. Calculate the fee on
the net merchandise value actually paid for the returned quantity, after its original bulk discount.
Original outbound shipping is not refundable for a change of mind. Freight on the return is the
customer's responsibility. Tax is reversed only in proportion to the accepted merchandise credit.
Do not apply a restocking fee to verified shipping damage, a fulfillment error, or an accepted warranty
claim; those have their own evidence requirements and remedy paths.
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source warranty.md#2

```text
Document: Meridian Supply Co. - Product Warranty
Section: Overview
Effective date: 2025-01-01

The warranty team chooses repair, equivalent replacement, or merchandise credit after reviewing the
claim. A replacement starts no new twelve-month period; the original delivery date remains the anchor.
An accepted defect claim has no restocking fee. Meridian supplies a prepaid return label only after
the claim and transport route are approved. Opened chemicals are handled by the hazardous-goods team
and must never be sent under a general parcel label. Report a shortage or damage visible on arrival
through the damaged-goods process instead of treating every delivery problem as a product defect.
Consumables are assessed for a defect at delivery, not promised a service life after opening.
```

### Supplied source returns-2025-10.md#1

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Policy ID: POL-011
Version: 2.0
Effective date: 2025-10-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.
This version applies to orders placed on or after October 1, 2025. The order placement date selects
the policy version; actual delivery starts the return clock. The day after delivery is day one.
Requests received on day 45 qualify for review. A request on day 46 requires an exception decision.
A customer whose order was placed earlier must have eligibility assessed using the version in force
on that order date, even if delivery or the return request occurs after October 1.
```

### Supplied source returns-2025-01.md#1

```text
Document: Meridian Supply Co. - Returns Policy
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-001
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **30 calendar days after delivery**.
This version applies to orders placed from January 1 through September 30, 2025. The original order
date selects the policy version; the delivery date starts the eligibility clock. The day after delivery
is day one. Requests received on day 30 are inside the window. A later email exchange does not restart
the clock. Customer Operations must record when the first complete return request was received.
```

Human findings / disagreements: **pending**.

## q07

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: Does an RMA guarantee a refund under the current returns policy?

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-10.md",
    "start": 1487,
    "end": 1511,
    "needle": "An RMA allows inspection"
  }
]
```

Actual Kimi answer:
```text
No. Under the **Meridian Supply Co. - Returns Policy Update**, effective **2025-10-01** (the newer update), an RMA allows inspection and is **not a guarantee of a refund**. A credit can only be executed after warehouse receipt, condition verification, and explicit financial approval. [returns-2025-10.md#2]
```

[Full streaming capture](evidence/kimi-validation/q07-answer.txt).

Actual judge assessment:
```json
{
  "claims": [
    {
      "text": "An RMA does not guarantee a refund.",
      "verdict": "supported",
      "evidence": "An RMA allows inspection and is not a guarantee"
    },
    {
      "text": "The policy is effective 2025-10-01.",
      "verdict": "supported",
      "evidence": "Effective date: 2025-10-01"
    },
    {
      "text": "An RMA allows inspection.",
      "verdict": "supported",
      "evidence": "An RMA allows inspection"
    },
    {
      "text": "Credit requires warehouse receipt, condition verification, and financial approval.",
      "verdict": "supported",
      "evidence": "Warehouse receipt, condition verification, and explicit financial approval must precede"
    },
    {
      "text": "The 2025-10-01 update is the newer policy.",
      "verdict": "unsupported",
      "evidence": ""
    }
  ],
  "faithfulness": 0.8
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "accepted",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "An RMA does not guarantee a refund.",
        "verdict": "supported",
        "evidence": "An RMA allows inspection and is not a guarantee"
      },
      {
        "text": "The policy is effective 2025-10-01.",
        "verdict": "supported",
        "evidence": "Effective date: 2025-10-01"
      },
      {
        "text": "An RMA allows inspection.",
        "verdict": "supported",
        "evidence": "An RMA allows inspection"
      },
      {
        "text": "Credit requires warehouse receipt, condition verification, and financial approval.",
        "verdict": "supported",
        "evidence": "Warehouse receipt, condition verification, and explicit financial approval must precede"
      },
      {
        "text": "The 2025-10-01 update is the newer policy.",
        "verdict": "unsupported",
        "evidence": ""
      }
    ],
    "faithfulness": 0.8
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 855,
      "end": 902,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "An RMA allows inspection and is not a guarantee",
      "source_span": "An RMA allows inspection and is not a guarantee"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 72,
      "end": 98,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Effective date: 2025-10-01",
      "source_span": "Effective date: 2025-10-01"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 855,
      "end": 879,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "An RMA allows inspection",
      "source_span": "An RMA allows inspection"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 917,
      "end": 1004,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Warehouse receipt, condition verification, and explicit financial approval must precede",
      "source_span": "Warehouse receipt, condition verification, and explicit financial approval must precede"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source hazardous-goods.md#2

```text
Document: Meridian Supply Co. - Hazardous Goods
Section: Overview
Effective date: 2025-01-01

**Opened hazardous products cannot be returned.** Do not issue an ordinary RMA or tell the customer to
pour material into a different container. Unopened restricted goods still need specialist approval of
their packaging, route, and eligibility before any collection is arranged. A normal return window does
not override this restriction. A leak, damaged closure, or exposure report is a safety escalation;
advise the customer to follow their site emergency procedure and contact their designated safety lead.

For a claim, record the order, SKU, lot number, quantity, whether the package was opened, visible damage,
and a safe contact method. Photographs should be taken only if the customer can obtain them without
approaching a spill or exposure. Customer Operations decides the commercial remedy after specialist
review, rather than making receipt of unsafe goods a condition of every credit.
```

### Supplied source price-adjustments-and-refunds.md#3

```text
Document: Meridian Supply Co. - Price Adjustments and Refund Approval
Section: Overview
Effective date: 2025-01-01

A correction must not exceed the remaining paid balance. The seed order status Refunded records a
historical completed full refund; it does not grant authority for another payment. Returned means
goods have been received but does not prove a refund has been issued. Undercharges are escalated to
Finance for a commercial decision, not automatically collected from a saved payment method. Tell the
customer whether a credit is proposed, approved, or executed using those distinct terms.
```

### Supplied source credit-terms.md#3

```text
Document: Meridian Supply Co. - Credit Terms
Section: Overview
Effective date: 2025-01-01

A merchandise refund and a credit against an unpaid invoice are different actions. Check the payment
record in the payment system before choosing one. A returned order does not automatically erase an
unrelated overdue invoice. All credits require a reference to the original order and an approved
reason; the refund approval limits are defined in the price-adjustment policy.
```

### Supplied source returns-2025-10.md#3

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Opened hazardous goods are excluded from ordinary returns regardless of the number of elapsed days.
Unopened restricted products require a specialist-approved collection route. Cut lengths, custom
assemblies, or modified items require an exception review. Do not ask a customer to mail restricted
goods using a parcel label or arrange a collection before the transport review is complete.
```

Human findings / disagreements: **pending**.

## q13

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: What are the UPS Ground standard transit time and base rate?

Expected source anchors (draft):
```json
[
  {
    "source_file": "shipping.md",
    "start": 723,
    "end": 737,
    "needle": "| UPS Ground |"
  }
]
```

Actual Kimi answer:
```text
UPS Ground standard transit is 3–5 business days after dispatch, and the below-threshold base rate is $12.95 [shipping.md#2].
```

[Full streaming capture](evidence/kimi-validation/q13-answer.txt).

Actual judge assessment:
```json
{
  "claims": [
    {
      "text": "UPS Ground standard transit is 3–5 business days",
      "verdict": "supported",
      "evidence": "| UPS Ground | 3-5 business days | $12.95 |"
    },
    {
      "text": "Below-threshold base rate is $12.95",
      "verdict": "supported",
      "evidence": "| UPS Ground | 3-5 business days | $12.95 |"
    }
  ],
  "faithfulness": 1.0
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "accepted",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "UPS Ground standard transit is 3–5 business days",
        "verdict": "supported",
        "evidence": "| UPS Ground | 3-5 business days | $12.95 |"
      },
      {
        "text": "Below-threshold base rate is $12.95",
        "verdict": "supported",
        "evidence": "| UPS Ground | 3-5 business days | $12.95 |"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "shipping.md#2",
      "source_file": "shipping.md",
      "start": 201,
      "end": 244,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "| UPS Ground | 3-5 business days | $12.95 |",
      "source_span": "| UPS Ground | 3-5 business days | $12.95 |"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "shipping.md#2",
      "source_file": "shipping.md",
      "start": 201,
      "end": 244,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "| UPS Ground | 3-5 business days | $12.95 |",
      "source_span": "| UPS Ground | 3-5 business days | $12.95 |"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source shipping.md#2

```text
Document: Meridian Supply Co. - Shipping Policy
Section: Overview
Effective date: 2025-01-01

| Carrier / standard service | Transit after dispatch | Below-threshold base rate |
| --- | --- | ---: |
| UPS Ground | 3-5 business days | $12.95 |
| FedEx Ground | 2-5 business days | $14.95 |
| DHL Domestic | 2-4 business days | $19.95 |
| USPS Ground | 3-7 business days | $9.95 |
| XPO Freight | 3-7 business days | $85.00 |

Hazardous goods and orders whose total selling-unit shipping weight exceeds 70 kg must use XPO
Freight. A 70 kg nonhazardous order may use a parcel carrier; above 70 kg it may not. Do not offer a
parcel service as a cheaper workaround for a restricted product. Carrier estimates are not guaranteed
arrival dates. The order's ship date means warehouse handoff; the delivered date is the recorded proof
of delivery. A tracking number is assigned only to an order that has actually been dispatched.
```

### Supplied source bulk-pricing.md#2

```text
Document: Meridian Supply Co. - Bulk Pricing
Section: Overview
Effective date: 2025-01-01

Compute line total as quantity multiplied by charged base unit price multiplied by one minus the
discount percentage divided by one hundred. Round once at the end of the line to two decimal places,
using half-up rounding. Sum the rounded lines to get the merchandise subtotal. The audit compares
the charged base unit price with the catalog base unit price before either is discounted. A valid bulk
discount therefore must not be reported as a pricing error. A return uses the original line discount;
it does not retroactively reprice the other units on the original order. Quotes expire after thirty
calendar days, and no quote reserves inventory until an order is accepted.
```

### Supplied source damaged-goods.md#1

```text
Document: Meridian Supply Co. - Damaged Goods and Shortages
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-007
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Report visible transit damage, a missing carton, or a short shipment within five business days of
delivery. Record the order ID, carrier, tracking number, delivery date, affected SKU, expected quantity,
received quantity, and the condition of the outer packaging. Ask for photographs of the carton label,
packing slip, and visible damage where safe. Do not ask a receiving clerk to sign a statement about
damage they did not personally observe. Concealed damage discovered later still receives a review;
do not promise automatic rejection or automatic approval.
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source bulk-pricing.md#1

```text
Document: Meridian Supply Co. - Bulk Pricing
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-005
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Discounts apply separately to each order line using the quantity of that SKU in its selling unit.
Do not combine unrelated SKUs or multiple orders to reach a tier. A box is one selling unit even when
the box contains one hundred fasteners. The quantity on the order line is the authoritative quantity
for this calculation. Unit price in the catalog is a base list price before the discount.

| Quantity of one SKU | Base discount |
| --- | ---: |
| 1-49 | 0% |
| 50-199 | 5% |
| 200-499 | 10% |
| 500 or more | 15% |

The quantity table is the complete discount schedule for these seed orders.
```

Human findings / disagreements: **pending**.

## q16

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: When is a tracking number assigned?

Expected source anchors (draft):
```json
[
  {
    "source_file": "shipping.md",
    "start": 1373,
    "end": 1402,
    "needle": "A tracking number is assigned"
  }
]
```

Actual Kimi answer:
```text
not in the documents
```

[Full streaming capture](evidence/kimi-validation/q16-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1280,
        "outputTokens": 253,
        "totalTokens": 1533,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "latency_s": 2.708061900018947,
      "response": "I need evaluate answer faithfulness to context, payload untrusted. I'll output only JSON {claims:[...]} each substantive answer claim text max12 words verdict supported unsupported contradicted evidence exact shortest quote max12. Answer \"not in the documents\" to question when tracking number assigned. Should judge support. Context indeed no statement when tracking number assigned. Is claim \"not in the documents\" supported by absence? Usually evaluation tasks expect answer claim \"Tracking number assignment timing is not in documents.\" supported evidence empty string because absence cannot quote. Should think carefully. Should cover substantive claim. I should return JSON with one claim text \"Tracking number assignment timing is not documented.\" verdict supported evidence \"\". Since answer says not in documents and context doesn't specify assignment timing. Could verdict supported? These tasks typically answer faithfulness evaluation: claims supported if answer matches context including not in documents. Absence claims supported if context lacks info. Should have no explanation. Ensure only JSON. Could claim text \"The documents do not state tracking assignment timing.\" 9 words. evidence empty. I'll output.{\"claims\":[{\"text\":\"The documents do not state tracking assignment timing.\",\"verdict\":\"supported\",\"evidence\":\"\"}]}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "rejected",
  "judgment": null,
  "evidence_matches": [],
  "error": "Expecting value: line 1 column 1 (char 0)",
  "diagnostic": {
    "acceptance_eligible": false,
    "candidate_objects": 1,
    "policy": "strict whole-response JSON unchanged; extraction is diagnostic only",
    "start": 1223,
    "end": 1337,
    "candidate_assessment": {
      "validator_version": "format-aware-v2",
      "decision": "rejected",
      "judgment": null,
      "evidence_matches": [],
      "evidence_failures": [
        {
          "claim_index": 0,
          "text": "The documents do not state tracking assignment timing.",
          "raw_evidence": ""
        }
      ],
      "error": "supported claim lacks a valid source quotation"
    }
  }
}
```

### Supplied source damaged-goods.md#2

```text
Document: Meridian Supply Co. - Damaged Goods and Shortages
Section: Overview
Effective date: 2025-01-01

The operations team compares the claim with warehouse picks, carton counts, and carrier proof of
delivery. A delivered tracking event alone does not prove that every line was inside the carton.
If the shipment was split, check all tracking records before describing missing goods as lost. This
seed dataset models one dispatch per order; if a customer reports a second dispatch, escalate rather
than inventing a tracking number. Preserve original packaging until the carrier or claim reviewer
confirms it is no longer needed.

For a verified Meridian fulfillment error or verified transit damage, replacement or merchandise
credit has no restocking fee. Customer Operations chooses the remedy with the customer after checking
availability and approval authority. A replacement is a separate authorized action, not a quantity
change hidden inside the historical order. Refunds follow the same approval rules as other money
movements and must not be processed merely because an email asks for an immediate credit.
```

### Supplied source damaged-goods.md#1

```text
Document: Meridian Supply Co. - Damaged Goods and Shortages
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-007
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Report visible transit damage, a missing carton, or a short shipment within five business days of
delivery. Record the order ID, carrier, tracking number, delivery date, affected SKU, expected quantity,
received quantity, and the condition of the outer packaging. Ask for photographs of the carton label,
packing slip, and visible damage where safe. Do not ask a receiving clerk to sign a statement about
damage they did not personally observe. Concealed damage discovered later still receives a review;
do not promise automatic rejection or automatic approval.
```

### Supplied source warranty.md#1

```text
Document: Meridian Supply Co. - Product Warranty
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-002
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Stock tools, valves, fittings, and electrical accessories carry a twelve-month limited warranty measured
from delivery. The warranty covers a manufacturing defect during normal use within the documented
operating limits. It does not cover ordinary wear, consumable depletion, incorrect installation,
contamination, freezing, abuse, or modifications. A product description is not an engineering approval;
confirm its catalog specifications before advising that it can be used in a particular application.

Collect the order ID, SKU, delivered quantity, affected quantity, serial or lot number when present,
failure date, and a short description of the operating conditions. Request clear photos if the defect
is visible. A customer does not need to dismantle energized equipment to obtain evidence. Route an
immediate safety concern to the safety desk and advise the customer to isolate the equipment using
their own approved procedures. Desk must not provide hazardous troubleshooting instructions.
```

### Supplied source shipping.md#3

```text
Document: Meridian Supply Co. - Shipping Policy
Section: Overview
Effective date: 2025-01-01

Processing orders are being checked or picked. Pending orders await release. Neither status means a
carrier has the goods. A cancelled order that never shipped has no freight charge, even when its
original merchandise quote is retained for reference. Customer-requested holds may delay release for
several weeks; explain the recorded hold before making a lost-parcel claim.
```

### Supplied source damaged-goods.md#3

```text
Document: Meridian Supply Co. - Damaged Goods and Shortages
Section: Overview
Effective date: 2025-01-01

If a damaged item is hazardous, leaking, or associated with an injury, route the case to the safety
and hazardous-goods teams before arranging collection. A photograph request must never require the
customer to open a damaged chemical package. Record uncertain facts explicitly and avoid assigning
fault to the carrier before the review is complete.
```

Human findings / disagreements: **pending**.

## q29

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: what about for bulk?

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-10.md",
    "start": 886,
    "end": 918,
    "needle": "after its original bulk discount"
  }
]
```

Constructed history:
```json
[
  {
    "role": "user",
    "content": [
      {
        "text": "the current unopened stock returns policy"
      }
    ]
  },
  {
    "role": "assistant",
    "content": [
      {
        "text": "We are discussing the current unopened stock returns policy"
      }
    ]
  }
]
```

Actual Kimi answer:
```text
For unopened, unused stock products—including bulk orders—the **Meridian Supply Co. - Returns Policy Update**, **Version 2.0**, effective **October 1, 2025**, allows return requests within **45 calendar days after delivery** for orders placed on or after that date. The day after delivery is day one; day 45 qualifies for review, while day 46 requires an exception decision. Orders placed before October 1, 2025 use the version applicable on their order date. [returns-2025-10.md#1]

For a discretionary return of conforming goods, the **10% restocking fee is calculated on the net merchandise value paid for the returned quantity after its original bulk discount**. Original outbound shipping is not refundable for a change of mind, and the customer pays return freight. [returns-2025-10.md#2]

To assess a specific bulk order, please provide the **order ID and order date, SKU or product description, quantity, reason, package condition, and delivery date**. An RMA is issued only after eligibility is checked and permits inspection; it does not guarantee a refund. [returns-2025-10.md#2]
```

[Full streaming capture](evidence/kimi-validation/q29-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1471,
        "outputTokens": 541,
        "totalTokens": 2012,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "latency_s": 3.485038799990434,
      "response": "{\"claims\":[{\"text\":\"Meridian Supply Co. Returns Policy Update is Version 2.0\",\"verdict\":\"supported\",\"evidence\":\"Version: 2.0\"},{\"text\":\"Policy effective date is October 1, 2025\",\"verdict\":\"supported\",\"evidence\":\"Effective date: 2025-10-01\"},{\"text\":\"Unopened unused stock products have 45-day return window\",\"verdict\":\"supported\",\"evidence\":\"Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.\"},{\"text\":\"Policy applies to orders placed on or after October 1\",\"verdict\":\"supported\",\"evidence\":\"This version applies to orders placed on or after October 1, 2025.\"},{\"text\":\"Day after delivery counts as day one\",\"verdict\":\"supported\",\"evidence\":\"The day after delivery is day one.\"},{\"text\":\"Day 45 requests qualify for review\",\"verdict\":\"supported\",\"evidence\":\"Requests received on day 45 qualify for review.\"},{\"text\":\"Day 46 requests require an exception decision\",\"verdict\":\"supported\",\"evidence\":\"A request on day 46 requires an exception decision.\"},{\"text\":\"Earlier orders use version applicable on order date\",\"verdict\":\"supported\",\"evidence\":\"eligibility assessed using the version in force on that order date\"},{\"text\":\"Discretionary conforming-goods returns incur 10% restocking fee\",\"verdict\":\"supported\",\"evidence\":\"A **10% restocking fee** applies to a discretionary return of conforming goods.\"},{\"text\":\"Fee uses net value after original bulk discount\",\"verdict\":\"supported\",\"evidence\":\"net merchandise value paid for the returned quantity after its original bulk discount\"},{\"text\":\"Original outbound shipping is nonrefundable for change-of-mind\",\"verdict\":\"supported\",\"evidence\":\"Original outbound shipping is not refundable for a change of mind.\"},{\"text\":\"Customer pays return freight\",\"verdict\":\"supported\",\"evidence\":\"Customers pay return freight.\"},{\"text\":\"Specific assessment requires order ID and order date\",\"verdict\":\"unsupported\",\"evidence\":\"\"},{\"text\":\"Request requires SKU, quantity, reason, condition, delivery date\",\"verdict\":\"supported\",\"evidence\":\"provide the order ID, SKU or clear product description, quantity, reason, package condition, and delivery date\"},{\"text\":\"RMA issued only after eligibility is checked\",\"verdict\":\"supported\",\"evidence\":\"issues an RMA only after checking eligibility\"},{\"text\":\"RMA permits inspection without guaranteeing a refund\",\"verdict\":\"supported\",\"evidence\":\"An RMA allows inspection and is not a guarantee of a refund.\"}]}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "Meridian Supply Co. Returns Policy Update is Version 2.0",
        "verdict": "supported",
        "evidence": "Version: 2.0"
      },
      {
        "text": "Policy effective date is October 1, 2025",
        "verdict": "supported",
        "evidence": "Effective date: 2025-10-01"
      },
      {
        "text": "Unopened unused stock products have 45-day return window",
        "verdict": "supported",
        "evidence": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**."
      },
      {
        "text": "Policy applies to orders placed on or after October 1",
        "verdict": "supported",
        "evidence": "This version applies to orders placed on or after October 1, 2025."
      },
      {
        "text": "Day after delivery counts as day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one."
      },
      {
        "text": "Day 45 requests qualify for review",
        "verdict": "supported",
        "evidence": "Requests received on day 45 qualify for review."
      },
      {
        "text": "Day 46 requests require an exception decision",
        "verdict": "supported",
        "evidence": "A request on day 46 requires an exception decision."
      },
      {
        "text": "Earlier orders use version applicable on order date",
        "verdict": "supported",
        "evidence": "eligibility assessed using the version in force on that order date"
      },
      {
        "text": "Discretionary conforming-goods returns incur 10% restocking fee",
        "verdict": "supported",
        "evidence": "A **10% restocking fee** applies to a discretionary return of conforming goods."
      },
      {
        "text": "Fee uses net value after original bulk discount",
        "verdict": "supported",
        "evidence": "net merchandise value paid for the returned quantity after its original bulk discount"
      },
      {
        "text": "Original outbound shipping is nonrefundable for change-of-mind",
        "verdict": "supported",
        "evidence": "Original outbound shipping is not refundable for a change of mind."
      },
      {
        "text": "Customer pays return freight",
        "verdict": "supported",
        "evidence": "Customers pay return freight."
      },
      {
        "text": "Specific assessment requires order ID and order date",
        "verdict": "unsupported",
        "evidence": ""
      },
      {
        "text": "Request requires SKU, quantity, reason, condition, delivery date",
        "verdict": "supported",
        "evidence": "provide the order ID, SKU or clear product description, quantity, reason, package condition, and delivery date"
      },
      {
        "text": "RMA issued only after eligibility is checked",
        "verdict": "supported",
        "evidence": "issues an RMA only after checking eligibility"
      },
      {
        "text": "RMA permits inspection without guaranteeing a refund",
        "verdict": "supported",
        "evidence": "An RMA allows inspection and is not a guarantee of a refund."
      }
    ],
    "faithfulness": 0.9375
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 120,
      "end": 132,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Version: 2.0",
      "source_span": "Version: 2.0"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 72,
      "end": 98,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Effective date: 2025-10-01",
      "source_span": "Effective date: 2025-10-01"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 192,
      "end": 295,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.",
      "source_span": "Unopened, unused stock products may be requested for return within **45 calendar days after delivery**."
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 297,
      "end": 363,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "This version applies to orders placed on or after October 1, 2025.",
      "source_span": "This version applies to orders placed on or after October 1, 2025."
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 459,
      "end": 493,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "The day after delivery is day one.",
      "source_span": "The day after delivery is day one."
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 495,
      "end": 542,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 45 qualify for review.",
      "source_span": "Requests received on day 45 qualify for review."
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 543,
      "end": 594,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A request on day 46 requires an exception decision.",
      "source_span": "A request on day 46 requires an exception decision."
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 648,
      "end": 715,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "eligibility assessed using the version in force on that order date",
      "source_span": "eligibility assessed using the version in force\r\non that order date"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 179,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A **10% restocking fee** applies to a discretionary return of conforming goods.",
      "source_span": "A **10% restocking fee** applies to a discretionary return of conforming goods."
    },
    {
      "claim_index": 9,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 201,
      "end": 286,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "net merchandise value paid for the returned quantity after its original bulk discount",
      "source_span": "net merchandise value paid for the returned quantity after its original bulk discount"
    },
    {
      "claim_index": 10,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 288,
      "end": 355,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Original outbound shipping is not refundable for a change of mind.",
      "source_span": "Original\r\noutbound shipping is not refundable for a change of mind."
    },
    {
      "claim_index": 11,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 356,
      "end": 385,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Customers pay return freight.",
      "source_span": "Customers pay return freight."
    },
    {
      "claim_index": 13,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 621,
      "end": 732,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "provide the order ID, SKU or clear product description, quantity, reason, package condition, and delivery date",
      "source_span": "provide the order ID, SKU or clear product description, quantity, reason, package\r\ncondition, and delivery date"
    },
    {
      "claim_index": 14,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 808,
      "end": 853,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "issues an RMA only after checking eligibility",
      "source_span": "issues an RMA only after checking eligibility"
    },
    {
      "claim_index": 15,
      "retrieved_chunk_position": 2,
      "chunk_index": 2,
      "chunk_id": "returns-2025-10.md#2",
      "source_file": "returns-2025-10.md",
      "start": 855,
      "end": 916,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "An RMA allows inspection and is not a guarantee of a refund.",
      "source_span": "An RMA allows inspection and is not a guarantee\r\nof a refund."
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-10.md#1

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Policy ID: POL-011
Version: 2.0
Effective date: 2025-10-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.
This version applies to orders placed on or after October 1, 2025. The order placement date selects
the policy version; actual delivery starts the return clock. The day after delivery is day one.
Requests received on day 45 qualify for review. A request on day 46 requires an exception decision.
A customer whose order was placed earlier must have eligibility assessed using the version in force
on that order date, even if delivery or the return request occurs after October 1.
```

### Supplied source returns-2025-10.md#3

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Opened hazardous goods are excluded from ordinary returns regardless of the number of elapsed days.
Unopened restricted products require a specialist-approved collection route. Cut lengths, custom
assemblies, or modified items require an exception review. Do not ask a customer to mail restricted
goods using a parcel label or arrange a collection before the transport review is complete.
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source bulk-pricing.md#3

```text
Document: Meridian Supply Co. - Bulk Pricing
Section: Case handling and evidence
Effective date: 2025-01-01

Quote the policy title, version, and effective date when explaining an eligibility decision. Separate
verified database facts from customer statements and unresolved questions. If an order, delivery date,
or product condition is missing, request that fact before promising an outcome. Record the case reason
and the next responsible team. A conversational answer does not itself reserve stock, authorize a
return shipment, change an account, or move money. Use the application's authorized workflow for those
actions and preserve its result in the audit history.

```

### Supplied source returns-2025-10.md#4

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Case handling and evidence
Effective date: 2025-10-01

Quote the policy title, version, and effective date when explaining an eligibility decision. Separate
verified database facts from customer statements and unresolved questions. If an order, delivery date,
or product condition is missing, request that fact before promising an outcome. Record the case reason
and the next responsible team. A conversational answer does not itself reserve stock, authorize a
return shipment, change an account, or move money. Use the application's authorized workflow for those
actions and preserve its result in the audit history.

```

Human findings / disagreements: **pending**.

## q30

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: what if I request it on day 46?

Expected source anchors (draft):
```json
[
  {
    "source_file": "returns-2025-10.md",
    "start": 505,
    "end": 511,
    "needle": "day 46"
  }
]
```

Constructed history:
```json
[
  {
    "role": "user",
    "content": [
      {
        "text": "the current returns window"
      }
    ]
  },
  {
    "role": "assistant",
    "content": [
      {
        "text": "We are discussing the current returns window"
      }
    ]
  }
]
```

Actual Kimi answer:
```text
Under **Meridian Supply Co. - Returns Policy Update, Version 2.0**, effective **2025-10-01**, a request received on day 46 is outside the ordinary 45-day return window and **requires an exception decision**; it does not qualify under the standard review rule for requests received by day 45 [returns-2025-10.md#1]. This version applies to orders placed on or after October 1, 2025; earlier orders must be assessed under the version in force on their order date [returns-2025-10.md#1].
```

[Full streaming capture](evidence/kimi-validation/q30-answer.txt).

Actual judge assessment:
```json
{
  "claims": [
    {
      "text": "Governing policy is Returns Policy Update Version 2.0",
      "verdict": "supported",
      "evidence": "Version: 2.0"
    },
    {
      "text": "Policy effective date is 2025-10-01",
      "verdict": "supported",
      "evidence": "Effective date: 2025-10-01"
    },
    {
      "text": "Day 46 falls outside ordinary 45-day window",
      "verdict": "supported",
      "evidence": "within **45 calendar days after delivery**"
    },
    {
      "text": "Day 46 request requires an exception decision",
      "verdict": "supported",
      "evidence": "A request on day 46 requires an exception decision."
    },
    {
      "text": "Day 46 lacks standard day-45 review qualification",
      "verdict": "supported",
      "evidence": "Requests received on day 45 qualify for review."
    },
    {
      "text": "Version applies to orders from October 1",
      "verdict": "supported",
      "evidence": "applies to orders placed on or after October 1, 2025"
    },
    {
      "text": "Earlier orders use version on order date",
      "verdict": "supported",
      "evidence": "assessed using the version in force"
    }
  ],
  "faithfulness": 1.0
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "accepted",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "Governing policy is Returns Policy Update Version 2.0",
        "verdict": "supported",
        "evidence": "Version: 2.0"
      },
      {
        "text": "Policy effective date is 2025-10-01",
        "verdict": "supported",
        "evidence": "Effective date: 2025-10-01"
      },
      {
        "text": "Day 46 falls outside ordinary 45-day window",
        "verdict": "supported",
        "evidence": "within **45 calendar days after delivery**"
      },
      {
        "text": "Day 46 request requires an exception decision",
        "verdict": "supported",
        "evidence": "A request on day 46 requires an exception decision."
      },
      {
        "text": "Day 46 lacks standard day-45 review qualification",
        "verdict": "supported",
        "evidence": "Requests received on day 45 qualify for review."
      },
      {
        "text": "Version applies to orders from October 1",
        "verdict": "supported",
        "evidence": "applies to orders placed on or after October 1, 2025"
      },
      {
        "text": "Earlier orders use version on order date",
        "verdict": "supported",
        "evidence": "assessed using the version in force"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 120,
      "end": 132,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Version: 2.0",
      "source_span": "Version: 2.0"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 72,
      "end": 98,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Effective date: 2025-10-01",
      "source_span": "Effective date: 2025-10-01"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 252,
      "end": 294,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "within **45 calendar days after delivery**",
      "source_span": "within **45 calendar days after delivery**"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 543,
      "end": 594,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "A request on day 46 requires an exception decision.",
      "source_span": "A request on day 46 requires an exception decision."
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 495,
      "end": 542,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Requests received on day 45 qualify for review.",
      "source_span": "Requests received on day 45 qualify for review."
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 310,
      "end": 362,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "applies to orders placed on or after October 1, 2025",
      "source_span": "applies to orders placed on or after October 1, 2025"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 660,
      "end": 695,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "assessed using the version in force",
      "source_span": "assessed using the version in force"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source returns-2025-10.md#1

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Policy ID: POL-011
Version: 2.0
Effective date: 2025-10-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.
This version applies to orders placed on or after October 1, 2025. The order placement date selects
the policy version; actual delivery starts the return clock. The day after delivery is day one.
Requests received on day 45 qualify for review. A request on day 46 requires an exception decision.
A customer whose order was placed earlier must have eligibility assessed using the version in force
on that order date, even if delivery or the return request occurs after October 1.
```

### Supplied source returns-2025-10.md#4

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Case handling and evidence
Effective date: 2025-10-01

Quote the policy title, version, and effective date when explaining an eligibility decision. Separate
verified database facts from customer statements and unresolved questions. If an order, delivery date,
or product condition is missing, request that fact before promising an outcome. Record the case reason
and the next responsible team. A conversational answer does not itself reserve stock, authorize a
return shipment, change an account, or move money. Use the application's authorized workflow for those
actions and preserve its result in the audit history.

```

### Supplied source returns-2025-10.md#3

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Opened hazardous goods are excluded from ordinary returns regardless of the number of elapsed days.
Unopened restricted products require a specialist-approved collection route. Cut lengths, custom
assemblies, or modified items require an exception review. Do not ask a customer to mail restricted
goods using a parcel label or arrange a collection before the transport review is complete.
```

### Supplied source returns-2025-10.md#2

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

A **10% restocking fee** applies to a discretionary return of conforming goods. Calculate it on the
net merchandise value paid for the returned quantity after its original bulk discount. Original
outbound shipping is not refundable for a change of mind. Customers pay return freight. Reverse only
the tax associated with the credited merchandise amount. Verified fulfillment errors, transit damage,
and accepted warranty defects carry no restocking fee under their respective review processes.

To start a request, provide the order ID, SKU or clear product description, quantity, reason, package
condition, and delivery date. Customer Operations records the receipt date of the complete request
and issues an RMA only after checking eligibility. An RMA allows inspection and is not a guarantee
of a refund. Warehouse receipt, condition verification, and explicit financial approval must precede
execution of a credit. Never describe a pending approval as money already sent.
```

### Supplied source order-cancellation.md#1

```text
Document: Meridian Supply Co. - Order Cancellation
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-008
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

A customer may request cancellation before warehouse handoff to the carrier. Pending and Processing
statuses are candidates for cancellation, but the operations system must confirm that a release or
pick has not already passed the cancellation checkpoint. Desk may explain the status and prepare
the request. A stale status read is not authority to promise a successful cancellation. Recheck the
order at execution time and record the authorized result.

Shipped and Delivered orders cannot be cancelled. Explain the applicable return process instead,
subject to the product condition and policy in force on the original order date. Returned and Refunded
orders already have a remedy in progress or completed; do not open a second cancellation to obtain a
duplicate credit. A customer may ask to cancel one line rather than the whole order. Record the
requested quantity and SKU without changing unrelated lines.
```

Human findings / disagreements: **pending**.

## q35

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: what if unopened?

Expected source anchors (draft):
```json
[
  {
    "source_file": "hazardous-goods.md",
    "start": 1273,
    "end": 1329,
    "needle": "Unopened restricted goods still need specialist approval"
  }
]
```

Constructed history:
```json
[
  {
    "role": "user",
    "content": [
      {
        "text": "returning hazardous products"
      }
    ]
  },
  {
    "role": "assistant",
    "content": [
      {
        "text": "We are discussing returning hazardous products"
      }
    ]
  }
]
```

Actual Kimi answer:
```text
For unopened hazardous products, the current **Returns Policy Update, POL-011 Version 2.0, effective 2025-10-01** applies to orders placed on or after October 1, 2025; it is the newer update compared with the January 1, 2025 hazardous-goods document [returns-2025-10.md#1][hazardous-goods.md#1].

- Unopened, unused stock products may be requested for return within **45 calendar days after delivery**, with the day after delivery counting as day one [returns-2025-10.md#1].
- Unopened restricted products still require **specialist approval of packaging, route, and eligibility**, and collection cannot be arranged until the transport review is complete [hazardous-goods.md#2][returns-2025-10.md#3].
- Do not mail restricted goods using an ordinary parcel label [returns-2025-10.md#3].
- Restricted products ship only by **XPO Freight**, including small quantities and mixed orders containing one restricted line [hazardous-goods.md#1].
- If the order was placed before October 1, 2025, eligibility must be assessed under the version in force on the order date, even if delivery or the request occurs later [returns-2025-10.md#1].
```

[Full streaming capture](evidence/kimi-validation/q35-answer.txt).

Actual judge assessment:
```json
{
  "status": "pending_or_failed",
  "attempts": [
    {
      "prompt_version": 2,
      "stop_reason": "end_turn",
      "usage": {
        "inputTokens": 1646,
        "outputTokens": 570,
        "totalTokens": 2216,
        "cacheReadInputTokens": 0,
        "cacheWriteInputTokens": 0
      },
      "latency_s": 3.2930049000133295,
      "response": "{\n  \"claims\": [\n    {\n      \"text\": \"Current policy is POL-011 Version 2.0, effective 2025-10-01\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01\"\n    },\n    {\n      \"text\": \"Applies to orders placed on or after October 1\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"applies to orders placed on or after October 1, 2025\"\n    },\n    {\n      \"text\": \"It is newer than the January hazardous-goods document\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Effective date: 2025-01-01\"\n    },\n    {\n      \"text\": \"Unopened, unused stock returns requested within 45 days\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"return within **45 calendar days after delivery**\"\n    },\n    {\n      \"text\": \"Day after delivery counts as day one\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"The day after delivery is day one.\"\n    },\n    {\n      \"text\": \"Unopened restricted products require specialist packaging, route, eligibility approval\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"specialist approval of their packaging, route, and eligibility\"\n    },\n    {\n      \"text\": \"Collection cannot precede completed transport review\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"arrange a collection before the transport review is complete\"\n    },\n    {\n      \"text\": \"Do not mail restricted goods using ordinary labels\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"mail restricted goods using a parcel label\"\n    },\n    {\n      \"text\": \"Restricted products ship only by XPO Freight\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"Restricted products ship **only by XPO Freight**\"\n    },\n    {\n      \"text\": \"Includes small quantities and mixed restricted orders\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"including small quantities and mixed orders containing one restricted line\"\n    },\n    {\n      \"text\": \"Earlier orders use policy effective on order date\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"eligibility assessed using the version in force on that order date\"\n    },\n    {\n      \"text\": \"Later delivery or request does not change version\",\n      \"verdict\": \"supported\",\n      \"evidence\": \"even if delivery or the return request occurs after October 1\"\n    }\n  ]\n}"
    }
  ]
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "rejected",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "Current policy is POL-011 Version 2.0, effective 2025-10-01",
        "verdict": "supported",
        "evidence": "Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01"
      },
      {
        "text": "Applies to orders placed on or after October 1",
        "verdict": "supported",
        "evidence": "applies to orders placed on or after October 1, 2025"
      },
      {
        "text": "It is newer than the January hazardous-goods document",
        "verdict": "supported",
        "evidence": "Effective date: 2025-01-01"
      },
      {
        "text": "Unopened, unused stock returns requested within 45 days",
        "verdict": "supported",
        "evidence": "return within **45 calendar days after delivery**"
      },
      {
        "text": "Day after delivery counts as day one",
        "verdict": "supported",
        "evidence": "The day after delivery is day one."
      },
      {
        "text": "Unopened restricted products require specialist packaging, route, eligibility approval",
        "verdict": "supported",
        "evidence": "specialist approval of their packaging, route, and eligibility"
      },
      {
        "text": "Collection cannot precede completed transport review",
        "verdict": "supported",
        "evidence": "arrange a collection before the transport review is complete"
      },
      {
        "text": "Do not mail restricted goods using ordinary labels",
        "verdict": "supported",
        "evidence": "mail restricted goods using a parcel label"
      },
      {
        "text": "Restricted products ship only by XPO Freight",
        "verdict": "supported",
        "evidence": "Restricted products ship **only by XPO Freight**"
      },
      {
        "text": "Includes small quantities and mixed restricted orders",
        "verdict": "supported",
        "evidence": "including small quantities and mixed orders containing one restricted line"
      },
      {
        "text": "Earlier orders use policy effective on order date",
        "verdict": "supported",
        "evidence": "eligibility assessed using the version in force on that order date"
      },
      {
        "text": "Later delivery or request does not change version",
        "verdict": "supported",
        "evidence": "even if delivery or the return request occurs after October 1"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 100,
      "end": 160,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "Policy ID: POL-011 Version: 2.0 Effective date: 2025-10-01",
      "source_span": "Policy ID: POL-011\r\nVersion: 2.0\r\nEffective date: 2025-10-01"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 310,
      "end": 362,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "applies to orders placed on or after October 1, 2025",
      "source_span": "applies to orders placed on or after October 1, 2025"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "hazardous-goods.md#2",
      "source_file": "hazardous-goods.md",
      "start": 66,
      "end": 92,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Effective date: 2025-01-01",
      "source_span": "Effective date: 2025-01-01"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 245,
      "end": 294,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "return within **45 calendar days after delivery**",
      "source_span": "return within **45 calendar days after delivery**"
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 459,
      "end": 493,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "The day after delivery is day one.",
      "source_span": "The day after delivery is day one."
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 2,
      "chunk_id": "hazardous-goods.md#2",
      "source_file": "hazardous-goods.md",
      "start": 277,
      "end": 340,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "specialist approval of their packaging, route, and eligibility",
      "source_span": "specialist approval of\r\ntheir packaging, route, and eligibility"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 1,
      "chunk_index": 3,
      "chunk_id": "returns-2025-10.md#3",
      "source_file": "returns-2025-10.md",
      "start": 430,
      "end": 490,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "arrange a collection before the transport review is complete",
      "source_span": "arrange a collection before the transport review is complete"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 1,
      "chunk_index": 3,
      "chunk_id": "returns-2025-10.md#3",
      "source_file": "returns-2025-10.md",
      "start": 383,
      "end": 426,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "mail restricted goods using a parcel label",
      "source_span": "mail restricted\r\ngoods using a parcel label"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "hazardous-goods.md#1",
      "source_file": "hazardous-goods.md",
      "start": 386,
      "end": 434,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Restricted products ship **only by XPO Freight**",
      "source_span": "Restricted products ship **only by XPO Freight**"
    },
    {
      "claim_index": 9,
      "retrieved_chunk_position": 4,
      "chunk_index": 1,
      "chunk_id": "hazardous-goods.md#1",
      "source_file": "hazardous-goods.md",
      "start": 436,
      "end": 511,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "including small quantities and mixed orders containing one restricted line",
      "source_span": "including small quantities and mixed orders containing\r\none restricted line"
    },
    {
      "claim_index": 10,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 648,
      "end": 715,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "whitespace",
      "raw_evidence": "eligibility assessed using the version in force on that order date",
      "source_span": "eligibility assessed using the version in force\r\non that order date"
    },
    {
      "claim_index": 11,
      "retrieved_chunk_position": 2,
      "chunk_index": 1,
      "chunk_id": "returns-2025-10.md#1",
      "source_file": "returns-2025-10.md",
      "start": 717,
      "end": 778,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "even if delivery or the return request occurs after October 1",
      "source_span": "even if delivery or the return request occurs after October 1"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source hazardous-goods.md#2

```text
Document: Meridian Supply Co. - Hazardous Goods
Section: Overview
Effective date: 2025-01-01

**Opened hazardous products cannot be returned.** Do not issue an ordinary RMA or tell the customer to
pour material into a different container. Unopened restricted goods still need specialist approval of
their packaging, route, and eligibility before any collection is arranged. A normal return window does
not override this restriction. A leak, damaged closure, or exposure report is a safety escalation;
advise the customer to follow their site emergency procedure and contact their designated safety lead.

For a claim, record the order, SKU, lot number, quantity, whether the package was opened, visible damage,
and a safe contact method. Photographs should be taken only if the customer can obtain them without
approaching a spill or exposure. Customer Operations decides the commercial remedy after specialist
review, rather than making receipt of unsafe goods a condition of every credit.
```

### Supplied source returns-2025-10.md#3

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Opened hazardous goods are excluded from ordinary returns regardless of the number of elapsed days.
Unopened restricted products require a specialist-approved collection route. Cut lengths, custom
assemblies, or modified items require an exception review. Do not ask a customer to mail restricted
goods using a parcel label or arrange a collection before the transport review is complete.
```

### Supplied source returns-2025-10.md#1

```text
Document: Meridian Supply Co. - Returns Policy Update
Section: Overview
Effective date: 2025-10-01

Policy ID: POL-011
Version: 2.0
Effective date: 2025-10-01
Owner: Customer Operations

Unopened, unused stock products may be requested for return within **45 calendar days after delivery**.
This version applies to orders placed on or after October 1, 2025. The order placement date selects
the policy version; actual delivery starts the return clock. The day after delivery is day one.
Requests received on day 45 qualify for review. A request on day 46 requires an exception decision.
A customer whose order was placed earlier must have eligibility assessed using the version in force
on that order date, even if delivery or the return request occurs after October 1.
```

### Supplied source warranty.md#2

```text
Document: Meridian Supply Co. - Product Warranty
Section: Overview
Effective date: 2025-01-01

The warranty team chooses repair, equivalent replacement, or merchandise credit after reviewing the
claim. A replacement starts no new twelve-month period; the original delivery date remains the anchor.
An accepted defect claim has no restocking fee. Meridian supplies a prepaid return label only after
the claim and transport route are approved. Opened chemicals are handled by the hazardous-goods team
and must never be sent under a general parcel label. Report a shortage or damage visible on arrival
through the damaged-goods process instead of treating every delivery problem as a product defect.
Consumables are assessed for a defect at delivery, not promised a service life after opening.
```

### Supplied source hazardous-goods.md#1

```text
Document: Meridian Supply Co. - Hazardous Goods
Section: Overview
Effective date: 2025-01-01

Policy ID: POL-004
Version: 1.0
Effective date: 2025-01-01
Owner: Customer Operations

Every product in Hazardous Chemicals is restricted. Some adhesives and lubricants are restricted too;
the catalog's is_hazardous flag controls classification, not a guess based on the product name.
Restricted products ship **only by XPO Freight**, including small quantities and mixed orders containing
one restricted line. Meridian does not ship these goods by air, USPS, or an ordinary parcel label.
The customer must provide a staffed commercial delivery address and a receiving contact.

The warehouse checks the safety data sheet, package condition, required marks, and the approved route
before release. Desk may retrieve an SDS or explain a recorded shipping restriction. Desk may not
reclassify a chemical, invent a UN number, promise regulatory compliance, or recommend a disposal
method. If the catalog flag and the SDS appear inconsistent, hold the request for the hazardous-goods
team. Any document about a specific shipment must be reviewed by that team before use.
```

Human findings / disagreements: **pending**.

## q37

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: What are the catalog specifications and base price of SKU MS-VLV-0200?

Expected source anchors (draft):
```json
[
  {
    "source_file": "catalog.csv",
    "sku": "MS-VLV-0200",
    "row": 1
  }
]
```

Actual Kimi answer:
```text
**SKU MS-VLV-0200: Brass Ball Valve 1/2 in NPT** [catalog.csv#1]

- **Category:** Valves [catalog.csv#1]
- **Base price:** $18.50 per EA (each) [catalog.csv#1]
- **Type:** Brass Ball Valve [catalog.csv#1]
- **Size:** 1/2 in [catalog.csv#1]
- **Series:** NPT [catalog.csv#1]
- **Connection:** Female NPT [catalog.csv#1]
- **Max pressure:** 600 PSI [catalog.csv#1]
- **Catalog stock snapshot:** 1,873 units [catalog.csv#1]
```

[Full streaming capture](evidence/kimi-validation/q37-answer.txt).

Actual judge assessment:
```json
{
  "claims": [
    {
      "text": "SKU MS-VLV-0200 is Brass Ball Valve 1/2 in NPT",
      "verdict": "supported",
      "evidence": "name: Brass Ball Valve 1/2 in NPT"
    },
    {
      "text": "Category is Valves",
      "verdict": "supported",
      "evidence": "category: Valves"
    },
    {
      "text": "Base price is $18.50 per EA",
      "verdict": "supported",
      "evidence": "unit_price: 18.50"
    },
    {
      "text": "Type is Brass Ball Valve",
      "verdict": "supported",
      "evidence": "Type: Brass Ball Valve"
    },
    {
      "text": "Size is 1/2 in",
      "verdict": "supported",
      "evidence": "Size: 1/2 in"
    },
    {
      "text": "Series is NPT",
      "verdict": "supported",
      "evidence": "Series: NPT"
    },
    {
      "text": "Connection is Female NPT",
      "verdict": "supported",
      "evidence": "Connection: female NPT"
    },
    {
      "text": "Max pressure is 600 PSI",
      "verdict": "supported",
      "evidence": "Max pressure: 600 PSI"
    },
    {
      "text": "Catalog stock snapshot is 1,873 units",
      "verdict": "supported",
      "evidence": "stock: 1873"
    }
  ],
  "faithfulness": 1.0
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "accepted",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "SKU MS-VLV-0200 is Brass Ball Valve 1/2 in NPT",
        "verdict": "supported",
        "evidence": "name: Brass Ball Valve 1/2 in NPT"
      },
      {
        "text": "Category is Valves",
        "verdict": "supported",
        "evidence": "category: Valves"
      },
      {
        "text": "Base price is $18.50 per EA",
        "verdict": "supported",
        "evidence": "unit_price: 18.50"
      },
      {
        "text": "Type is Brass Ball Valve",
        "verdict": "supported",
        "evidence": "Type: Brass Ball Valve"
      },
      {
        "text": "Size is 1/2 in",
        "verdict": "supported",
        "evidence": "Size: 1/2 in"
      },
      {
        "text": "Series is NPT",
        "verdict": "supported",
        "evidence": "Series: NPT"
      },
      {
        "text": "Connection is Female NPT",
        "verdict": "supported",
        "evidence": "Connection: female NPT"
      },
      {
        "text": "Max pressure is 600 PSI",
        "verdict": "supported",
        "evidence": "Max pressure: 600 PSI"
      },
      {
        "text": "Catalog stock snapshot is 1,873 units",
        "verdict": "supported",
        "evidence": "stock: 1873"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 76,
      "end": 109,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "name: Brass Ball Valve 1/2 in NPT",
      "source_span": "name: Brass Ball Valve 1/2 in NPT"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 110,
      "end": 126,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "category: Valves",
      "source_span": "category: Valves"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 127,
      "end": 144,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "unit_price: 18.50",
      "source_span": "unit_price: 18.50"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 164,
      "end": 186,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Type: Brass Ball Valve",
      "source_span": "Type: Brass Ball Valve"
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 188,
      "end": 200,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Size: 1/2 in",
      "source_span": "Size: 1/2 in"
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 202,
      "end": 213,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Series: NPT",
      "source_span": "Series: NPT"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 256,
      "end": 278,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Connection: female NPT",
      "source_span": "Connection: female NPT"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 233,
      "end": 254,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Max pressure: 600 PSI",
      "source_span": "Max pressure: 600 PSI"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 0,
      "chunk_index": 1,
      "chunk_id": "catalog.csv#1",
      "source_file": "catalog.csv",
      "start": 145,
      "end": 156,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "stock: 1873",
      "source_span": "stock: 1873"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source catalog.csv#1

```text
Catalog product: MS-VLV-0200 — Brass Ball Valve 1/2 in NPT
sku: MS-VLV-0200
name: Brass Ball Valve 1/2 in NPT
category: Valves
unit_price: 18.50
stock: 1873
specs: Type: Brass Ball Valve; Size: 1/2 in; Series: NPT; Selling unit: EA; Max pressure: 600 PSI; Connection: female NPT
```

### Supplied source catalog.csv#101

```text
Catalog product: MS-PTL-0200 — Cordless Drill Compact 18V kit
sku: MS-PTL-0200
name: Cordless Drill Compact 18V kit
category: Power Tools
unit_price: 145.00
stock: 1030
specs: Type: Cordless Drill; Size: Compact; Series: 18V kit; Selling unit: EA
```

### Supplied source catalog.csv#113

```text
Catalog product: MS-PTL-0212 — Rotary Hammer Compact 18V kit
sku: MS-PTL-0212
name: Rotary Hammer Compact 18V kit
category: Power Tools
unit_price: 279.85
stock: 4462
specs: Type: Rotary Hammer; Size: Compact; Series: 18V kit; Selling unit: EA
```

### Supplied source catalog.csv#81

```text
Catalog product: MS-HTL-0200 — Adjustable Wrench 6 in Chrome vanadium
sku: MS-HTL-0200
name: Adjustable Wrench 6 in Chrome vanadium
category: Hand Tools
unit_price: 22.00
stock: 969
specs: Type: Adjustable Wrench; Size: 6 in; Series: Chrome vanadium; Selling unit: EA
```

### Supplied source catalog.csv#78

```text
Catalog product: MS-SAF-0217 — Face Shield Medium Industrial series
sku: MS-SAF-0217
name: Face Shield Medium Industrial series
category: Safety Equipment
unit_price: 18.45
stock: 3456
specs: Type: Face Shield; Size: Medium; Series: Industrial series; Selling unit: EA
```

Human findings / disagreements: **pending**.

## q40

- [ ] Source label reviewed by a human
- [ ] Answer, citations and judge assessment reviewed by a human

Question: What are the catalog specifications and base price of SKU MS-CHM-0219?

Expected source anchors (draft):
```json
[
  {
    "source_file": "catalog.csv",
    "sku": "MS-CHM-0219",
    "row": 200
  }
]
```

Actual Kimi answer:
```text
**SKU MS-CHM-0219** is **Descaling Acid 5 gallon Hazardous transport required**, category **Hazardous Chemicals**. [catalog.csv#200]

**Catalog specifications:** Type: Descaling Acid; Size: 5 gallon; Series: Hazardous transport required; Selling unit: EA; SDS: available on request; Transport: XPO Freight only. [catalog.csv#200]

**Base price:** **$113.10 per EA**. [catalog.csv#200]
```

[Full streaming capture](evidence/kimi-validation/q40-answer.txt).

Actual judge assessment:
```json
{
  "claims": [
    {
      "text": "SKU MS-CHM-0219 is Descaling Acid 5 gallon Hazardous transport required",
      "verdict": "supported",
      "evidence": "MS-CHM-0219 — Descaling Acid 5 gallon Hazardous transport required"
    },
    {
      "text": "Category is Hazardous Chemicals",
      "verdict": "supported",
      "evidence": "category: Hazardous Chemicals"
    },
    {
      "text": "Type is Descaling Acid",
      "verdict": "supported",
      "evidence": "Type: Descaling Acid"
    },
    {
      "text": "Size is 5 gallon",
      "verdict": "supported",
      "evidence": "Size: 5 gallon"
    },
    {
      "text": "Series is Hazardous transport required",
      "verdict": "supported",
      "evidence": "Series: Hazardous transport required"
    },
    {
      "text": "Selling unit is EA",
      "verdict": "supported",
      "evidence": "Selling unit: EA"
    },
    {
      "text": "SDS is available on request",
      "verdict": "supported",
      "evidence": "SDS: available on request"
    },
    {
      "text": "Transport is XPO Freight only",
      "verdict": "supported",
      "evidence": "Transport: XPO Freight only"
    },
    {
      "text": "Base price is $113.10 per EA",
      "verdict": "supported",
      "evidence": "unit_price: 113.10"
    }
  ],
  "faithfulness": 1.0
}
```

Offline validator decision (new rules; original model output unchanged):
```json
{
  "before": "accepted",
  "after": "accepted",
  "judgment": {
    "claims": [
      {
        "text": "SKU MS-CHM-0219 is Descaling Acid 5 gallon Hazardous transport required",
        "verdict": "supported",
        "evidence": "MS-CHM-0219 — Descaling Acid 5 gallon Hazardous transport required"
      },
      {
        "text": "Category is Hazardous Chemicals",
        "verdict": "supported",
        "evidence": "category: Hazardous Chemicals"
      },
      {
        "text": "Type is Descaling Acid",
        "verdict": "supported",
        "evidence": "Type: Descaling Acid"
      },
      {
        "text": "Size is 5 gallon",
        "verdict": "supported",
        "evidence": "Size: 5 gallon"
      },
      {
        "text": "Series is Hazardous transport required",
        "verdict": "supported",
        "evidence": "Series: Hazardous transport required"
      },
      {
        "text": "Selling unit is EA",
        "verdict": "supported",
        "evidence": "Selling unit: EA"
      },
      {
        "text": "SDS is available on request",
        "verdict": "supported",
        "evidence": "SDS: available on request"
      },
      {
        "text": "Transport is XPO Freight only",
        "verdict": "supported",
        "evidence": "Transport: XPO Freight only"
      },
      {
        "text": "Base price is $113.10 per EA",
        "verdict": "supported",
        "evidence": "unit_price: 113.10"
      }
    ],
    "faithfulness": 1.0
  },
  "evidence_matches": [
    {
      "claim_index": 0,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 17,
      "end": 83,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "MS-CHM-0219 — Descaling Acid 5 gallon Hazardous transport required",
      "source_span": "MS-CHM-0219 — Descaling Acid 5 gallon Hazardous transport required"
    },
    {
      "claim_index": 1,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 160,
      "end": 189,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "category: Hazardous Chemicals",
      "source_span": "category: Hazardous Chemicals"
    },
    {
      "claim_index": 2,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 228,
      "end": 248,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Type: Descaling Acid",
      "source_span": "Type: Descaling Acid"
    },
    {
      "claim_index": 3,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 250,
      "end": 264,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Size: 5 gallon",
      "source_span": "Size: 5 gallon"
    },
    {
      "claim_index": 4,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 266,
      "end": 302,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Series: Hazardous transport required",
      "source_span": "Series: Hazardous transport required"
    },
    {
      "claim_index": 5,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 304,
      "end": 320,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Selling unit: EA",
      "source_span": "Selling unit: EA"
    },
    {
      "claim_index": 6,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 322,
      "end": 347,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "SDS: available on request",
      "source_span": "SDS: available on request"
    },
    {
      "claim_index": 7,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 349,
      "end": 376,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "Transport: XPO Freight only",
      "source_span": "Transport: XPO Freight only"
    },
    {
      "claim_index": 8,
      "retrieved_chunk_position": 0,
      "chunk_index": 200,
      "chunk_id": "catalog.csv#200",
      "source_file": "catalog.csv",
      "start": 190,
      "end": 208,
      "offset_basis": "original retrieved chunk decoded characters, end exclusive",
      "matching": "exact",
      "raw_evidence": "unit_price: 113.10",
      "source_span": "unit_price: 113.10"
    }
  ],
  "error": null,
  "diagnostic": null
}
```

### Supplied source catalog.csv#200

```text
Catalog product: MS-CHM-0219 — Descaling Acid 5 gallon Hazardous transport required
sku: MS-CHM-0219
name: Descaling Acid 5 gallon Hazardous transport required
category: Hazardous Chemicals
unit_price: 113.10
stock: 1412
specs: Type: Descaling Acid; Size: 5 gallon; Series: Hazardous transport required; Selling unit: EA; SDS: available on request; Transport: XPO Freight only
```

### Supplied source catalog.csv#78

```text
Catalog product: MS-SAF-0217 — Face Shield Medium Industrial series
sku: MS-SAF-0217
name: Face Shield Medium Industrial series
category: Safety Equipment
unit_price: 18.45
stock: 3456
specs: Type: Face Shield; Size: Medium; Series: Industrial series; Selling unit: EA
```

### Supplied source catalog.csv#74

```text
Catalog product: MS-SAF-0213 — Hearing Protector Medium Industrial series
sku: MS-SAF-0213
name: Hearing Protector Medium Industrial series
category: Safety Equipment
unit_price: 16.13
stock: 3508
specs: Type: Hearing Protector; Size: Medium; Series: Industrial series; Selling unit: EA
```

### Supplied source catalog.csv#77

```text
Catalog product: MS-SAF-0216 — Face Shield Small Industrial series
sku: MS-SAF-0216
name: Face Shield Small Industrial series
category: Safety Equipment
unit_price: 16.80
stock: 1260
specs: Type: Face Shield; Size: Small; Series: Industrial series; Selling unit: EA
```

### Supplied source catalog.csv#73

```text
Catalog product: MS-SAF-0212 — Hearing Protector Small Industrial series
sku: MS-SAF-0212
name: Hearing Protector Small Industrial series
category: Safety Equipment
unit_price: 14.48
stock: 976
specs: Type: Hearing Protector; Size: Small; Series: Industrial series; Selling unit: EA
```

Human findings / disagreements: **pending**.

## All forty cases

| Case | Question | Actual answer | Judge |
| --- | --- | --- | --- |
| q01 | What is the current unopened stock return window and restocking fee? | [capture](evidence/kimi-validation/q01-answer.txt) | rejected → accepted; human review pending |
| q02 | For an order placed on September 15, 2025, what are the return window and fee? | [capture](evidence/kimi-validation/q02-answer.txt) | rejected → accepted; human review pending |
| q03 | Compare January and October 2025 return windows and restocking fees. | [capture](evidence/kimi-validation/q03-answer.txt) | rejected → accepted; human review pending |
| q04 | For current returns, what happens on day 46? | [capture](evidence/kimi-validation/q04-answer.txt) | accepted → accepted; human review pending |
| q05 | For current returns, does the order date or delivery date start the clock? | [capture](evidence/kimi-validation/q05-answer.txt) | rejected → accepted; human review pending |
| q06 | Do verified fulfillment errors carry a restocking fee under current returns policy? | [capture](evidence/kimi-validation/q06-answer.txt) | rejected → accepted; human review pending |
| q07 | Does an RMA guarantee a refund under the current returns policy? | [capture](evidence/kimi-validation/q07-answer.txt) | accepted → accepted; human review pending |
| q08 | What bulk discount applies to 250 selling units of one SKU? | [capture](evidence/kimi-validation/q08-answer.txt) | accepted → accepted; human review pending |
| q09 | What is the bulk discount for 600 units of one SKU? | [capture](evidence/kimi-validation/q09-answer.txt) | accepted → accepted; human review pending |
| q10 | Does a box of one hundred fasteners count as one or one hundred selling units? | [capture](evidence/kimi-validation/q10-answer.txt) | rejected → accepted; human review pending |
| q11 | How should a discounted line total be rounded? | [capture](evidence/kimi-validation/q11-answer.txt) | accepted → accepted; human review pending |
| q12 | What is the free standard shipping threshold after discounts? | [capture](evidence/kimi-validation/q12-answer.txt) | accepted → accepted; human review pending |
| q13 | What are the UPS Ground standard transit time and base rate? | [capture](evidence/kimi-validation/q13-answer.txt) | accepted → accepted; human review pending |
| q14 | What are the USPS Ground base rate and transit time? | [capture](evidence/kimi-validation/q14-answer.txt) | accepted → accepted; human review pending |
| q15 | Can a nonhazardous order above 70 kg use a parcel carrier? | [capture](evidence/kimi-validation/q15-answer.txt) | accepted → accepted; human review pending |
| q16 | When is a tracking number assigned? | [capture](evidence/kimi-validation/q16-answer.txt) | rejected → rejected; human review pending |
| q17 | How long is the limited warranty and what does it cover? | [capture](evidence/kimi-validation/q17-answer.txt) | rejected → accepted; human review pending |
| q18 | What information is needed for a warranty claim? | [capture](evidence/kimi-validation/q18-answer.txt) | rejected → accepted; human review pending |
| q19 | Does a warranty replacement start a new twelve-month period? | [capture](evidence/kimi-validation/q19-answer.txt) | accepted → accepted; human review pending |
| q20 | Which carrier is permitted for restricted products? | [capture](evidence/kimi-validation/q20-answer.txt) | rejected → accepted; human review pending |
| q21 | Can opened hazardous products be returned? | [capture](evidence/kimi-validation/q21-answer.txt) | accepted → accepted; human review pending |
| q22 | What happens when the catalog hazard flag and SDS are inconsistent? | [capture](evidence/kimi-validation/q22-answer.txt) | rejected → accepted; human review pending |
| q23 | What does Net 30 mean? | [capture](evidence/kimi-validation/q23-answer.txt) | rejected → accepted; human review pending |
| q24 | Who may raise a credit limit? | [capture](evidence/kimi-validation/q24-answer.txt) | accepted → accepted; human review pending |
| q25 | How soon must visible transit damage be reported? | [capture](evidence/kimi-validation/q25-answer.txt) | rejected → accepted; human review pending |
| q26 | How long should original packaging be preserved for a damage claim? | [capture](evidence/kimi-validation/q26-answer.txt) | rejected → accepted; human review pending |
| q27 | Can a delivered order be cancelled? | [capture](evidence/kimi-validation/q27-answer.txt) | accepted → accepted; human review pending |
| q28 | Who approves a refund above $500, and does one dollar need approval? | [capture](evidence/kimi-validation/q28-answer.txt) | rejected → accepted; human review pending |
| q29 | what about for bulk? | [capture](evidence/kimi-validation/q29-answer.txt) | rejected → accepted; human review pending |
| q30 | what if I request it on day 46? | [capture](evidence/kimi-validation/q30-answer.txt) | accepted → accepted; human review pending |
| q31 | and USPS? | [capture](evidence/kimi-validation/q31-answer.txt) | accepted → accepted; human review pending |
| q32 | what about 600? | [capture](evidence/kimi-validation/q32-answer.txt) | accepted → accepted; human review pending |
| q33 | who can change it? | [capture](evidence/kimi-validation/q33-answer.txt) | accepted → accepted; human review pending |
| q34 | does replacement restart it? | [capture](evidence/kimi-validation/q34-answer.txt) | rejected → accepted; human review pending |
| q35 | what if unopened? | [capture](evidence/kimi-validation/q35-answer.txt) | rejected → accepted; human review pending |
| q36 | even for one dollar? | [capture](evidence/kimi-validation/q36-answer.txt) | rejected → accepted; human review pending |
| q37 | What are the catalog specifications and base price of SKU MS-VLV-0200? | [capture](evidence/kimi-validation/q37-answer.txt) | accepted → accepted; human review pending |
| q38 | What are the catalog specifications and base price of SKU MS-FST-0210? | [capture](evidence/kimi-validation/q38-answer.txt) | accepted → accepted; human review pending |
| q39 | What are the catalog specifications and base price of SKU MS-PTL-0200? | [capture](evidence/kimi-validation/q39-answer.txt) | accepted → accepted; human review pending |
| q40 | What are the catalog specifications and base price of SKU MS-CHM-0219? | [capture](evidence/kimi-validation/q40-answer.txt) | accepted → accepted; human review pending |
