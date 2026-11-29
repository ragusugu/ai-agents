# Challenge 6 — Break It

## Apex dependent task — actual Sonnet conversation, 29 November 2026

Typed at the ordinary Desk chat prompt, using the original-account Sonnet route:

```text
> For every Apex Industries order delayed more than 5 days, check whether the items are back in stock and draft an apology quoting the right policy clause.
```

Actual provider response:

```text
I can't do this as asked, because I have no way to list or search orders by customer. I can only look up an exact order ID, so I can't find every Apex Industries order that's delayed.

To continue, I need:
- **The Apex Industries order IDs** (format MS-12345). You can pull them from your order system or the customer's emails.

Once I have them, I will:
1. Look up each order for its status, recorded dates and line items. I'll flag any that are more than 5 days late. I only see recorded dates, not promised delivery dates, so please tell me the promised date if you have it.
2. Check the current CSV stock snapshot for each SKU. This isn't a live warehouse feed.
3. Search the policies for the delay or apology clause and cite it exactly.
4. Draft the apology for you to review. I can't send it.

If the delays are described in an email file or folder, send me the path and I can run the extraction on it.
```

**Observed tool activity:** no tool call. The model answered in one native request and did not enumerate orders, check stock, retrieve a clause, draft an apology or send anything. [Complete real terminal capture](evidence/live-validation-20261129/break-it.txt).

**Outcome / learning:** the requested end-to-end task did not complete. The model correctly identified that it cannot search/list orders by customer; `get_order` requires an exact ID. Its proposed later sequence needs results from earlier steps to discover SKUs and policy context. That sequence cannot execute in this Challenge 6 one-round build. The response describes future steps; those steps were not actually run.

Read-only source inspection separately found zero `Apex Industries` rows, no promised-delivery field and no stock history. The model did not discover that zero-row fact through a tool, and carrier transit estimates do not establish a promised date. No fixture, additional tool, dependent loop or apology send was introduced. This saved observation exposes data/tool limitations as well as the intended multi-round dependency limit; it does not prove a populated Apex workflow was tested. [Source checks](evidence/live-validation-20261129/verification.json).
