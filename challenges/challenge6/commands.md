# Challenge 6 - Conversation demo questions

Start `desk chat` from the project root. Paste one question at a time into the
conversation. No slash command or per-message flag is required.

Each numbered section contains a manual test input, its actual captured response
and acceptance criteria. Application acceptance does not mean every criterion
was met; observed differences are recorded below the relevant response.
Historical verification and the measured summary remain in [challenge6.md](challenge6.md).

### Latest execution status - 2 December 2026

The original chat subsequently completed all twelve questions on the approved
Kimi Bedrock US East route: **12/12 accepted application turns, 22/24 provider
calls**, at most 2048 output tokens per call, with no question rerun. All five
business tools were selected. The catalog calls in questions 2 and 5 omitted
the requested limit of three; the backend returned its default ten while the
final answers displayed three. Question 11 clarified the invalid ID without
execution, so live runtime `invalid_arguments` rejection remains unexercised.
Full captures and audit files remain local under
`evidence/conversation-demo-20261202/`; the actual conversation text appears below.

### Initial delegated launch attempt - 2 December 2026

The tool-activity UI is implemented and verified offline. An attempted launch
of the requested twelve-question Kimi run was rejected by automatic approval
review before the process started. **0/12 live questions and 0/24 provider calls**
were executed at that stage. The live outcomes were pending until the subsequent
original-chat run recorded above and below. The review did not recognize
the approval relayed through another chat as direct user authorization for
transmitting these prompts and local order/catalog/policy details to Bedrock.
No alternate route, retry or workaround was attempted.

When a business tool actually runs, the conversation now displays readable
activity such as `Tool · Calculator · Running`, followed by `Completed` or
`Failed (invalid expression)` based on the recorded result. An interrupted
execution or unconfirmed audit completion cannot show a success state. Casual
conversation that selects no tool shows no tool-activity messages. These are UI
labels; actual captured live answers and activity appear in the numbered sections.

## How to judge a demo

Check both the answer and the actual tool trace. Correct prose without the
required tool call does not demonstrate tool calling. The model chooses the
calls; if it asks for clarification or skips a target, record that outcome.

The baseline below was read directly from the local sources on December 2, 2026.
Recheck it if the data changes. Stock is a CSV snapshot, not live inventory.
Do not require the final answer to match a fixed sentence.

## 1. Order lookup: JSON-schema parameters and database facts

```text
Look up order MS-10422 using the order tool. Tell me its status, customer, carrier, recorded delivery date, stored total, and number of line items. Do not infer a current carrier location.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: get_order. Application outcome: **accepted**.

```text
Tool · Order lookup · Running
Tool · Order lookup · Completed
**Order MS-10422** — from the local order database snapshot:

- **Status:** Delivered
- **Customer:** Kestrel Water Systems LLC
- **Carrier:** XPO Freight
- **Recorded delivery date:** 2026-05-12T15:09:00Z
- **Stored total:** 4549.79
- **Line items:** 6

No current carrier location is available or inferred.
Conversation details: latency 4.63s | input 6.6k tokens | output 367 tokens | session 6.6k input / 367 output tokens | context ~125/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q01/conversation.txt).


Check:

- Target: `get_order`, with `order_id` equal to `MS-10422`.
- The trace contains a successful result from `orders.db`.
- Status: `Delivered`; customer: `Kestrel Water Systems LLC`.
- Carrier: `XPO Freight`; recorded delivery date: May 12, 2026.
- Stored total: `4549.79`; line items: `6`.
- The answer does not invent tracking or a promised delivery date.

## 2. Catalog search: query and filter parameters

```text
Search the catalog for valve products in stock. Return at most 3 products with SKU, name, unit price, and stock quantity. Also tell me the total match count.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: search_catalog. Application outcome: **accepted**.

```text
Tool · Catalog search · Running
Tool · Catalog search · Completed
**Total matches: 18 in-stock valve products.** Showing 3 from the catalog CSV snapshot:

| SKU | Name | Unit price | Stock quantity |
|---|---|---:|---:|
| MS-VLV-0200 | Brass Ball Valve 1/2 in NPT | 18.50 | 1,873 EA |
| MS-VLV-0201 | Brass Ball Valve 3/4 in NPT | 22.57 | 3,280 EA |
| MS-VLV-0202 | Brass Ball Valve 1 in NPT | 26.64 | 4,253 EA |

*Stock quantities are from the CSV snapshot, not a live warehouse feed.*
Conversation details: latency 3.41s | input 7.1k tokens | output 412 tokens | session 7.1k input / 412 output tokens | context ~145/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q02/conversation.txt).


Observed parameter difference: the model omitted `limit: 3` from the catalog call. The backend correctly used its default limit and returned 10 products; the final answer displayed only 3. The final display requirement was met, but passing the requested limit through the tool schema was not demonstrated in this attempt. This original result has not been rerun.

Check:

- Target: `search_catalog`, with query `valve`, `in_stock: true`, and `limit: 3`.
- Baseline: `18` total matches, `3` returned, and a truncated result.
- The deterministic first three products are:

| SKU | Name | Unit price | Stock |
| --- | --- | --- | --- |
| MS-VLV-0200 | Brass Ball Valve 1/2 in NPT | 18.50 | 1873 |
| MS-VLV-0201 | Brass Ball Valve 3/4 in NPT | 22.57 | 3280 |
| MS-VLV-0202 | Brass Ball Valve 1 in NPT | 26.64 | 4253 |

A narrower query selected by the model can change the match count. Inspect the
actual arguments before treating a different count as a backend failure.

## 3. Stock lookup: exact SKU

```text
Use the stock tool to check MS-VLV-0200. Tell me its product name, available quantity, and whether this is a live inventory feed or a local snapshot.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: check_stock. Application outcome: **accepted**.

```text
Tool · Stock check · Running
Tool · Stock check · Completed
- **Product:** Brass Ball Valve 1/2 in NPT (`MS-VLV-0200`)
- **Available quantity:** **1,873 EA**
- **Inventory source:** A **local CSV snapshot** (`catalog.csv`), **not a live inventory feed**. The snapshot was read on **December 2, 2026 at 15:41 UTC**; checking it does not reserve stock.
Conversation details: latency 3.13s | input 6.4k tokens | output 351 tokens | session 6.4k input / 351 output tokens | context ~110/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q03/conversation.txt).


Check:

- Target: `check_stock`, with `sku` equal to `MS-VLV-0200`.
- Product: `Brass Ball Valve 1/2 in NPT`; quantity: `1873`.
- Source: `catalog.csv`; the answer describes a snapshot and does not claim a reservation.

## 4. Calculator: accurate discount arithmetic

```text
Use the calculator to compute the subtotal, a hypothetical 12% discount, and the net total for 340 units at 1875 each. These three calculations are independent. Do not infer a currency or treat 12% as an approved policy rate.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: calculate, calculate, calculate. Application outcome: **accepted**.

```text
Tool · Calculator · Running
Tool · Calculator · Completed
Tool · Calculator · Running
Tool · Calculator · Completed
Tool · Calculator · Running
Tool · Calculator · Completed
Calculator results, with final-only rounding to two decimals:

- **Subtotal:** 340 × 1,875 = **637,500.00**
- **Hypothetical 12% discount:** 637,500 × 12% = **76,500.00**
- **Net total:** 637,500 − 76,500 = **561,000.00**

No currency is inferred. The 12% rate is hypothetical and is not represented as an approved Meridian policy rate.
Conversation details: latency 3.52s | input 6.7k tokens | output 506 tokens | session 6.7k input / 506 output tokens | context ~141/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q04/conversation.txt).


Check:

- Target: `calculate`; one expression per calculation is allowed in the same batch.
- Subtotal: `637500.00`; discount: `76500.00`; net total: `561000.00`.
- Equivalent valid expressions are acceptable. The returned calculator values
  must support the amounts in the answer.

## 5. Policy retrieval: real passages and citations

```text
Search the catalog for in-stock valves, returning at most 3 products. Independently, search the policies for the return window for unopened, unused stock products ordered on or after October 1, 2025. Cite the policy source and explain when the return clock starts.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: search_catalog, search_policies. Application outcome: **accepted**.

```text
Tool · Catalog search · Running
Tool · Catalog search · Completed
Tool · Policy search · Running
Tool · Policy search · Completed
### In-stock valves — 3 results

| Product | SKU | Unit price* | Available stock |
|---|---|---:|---:|
| Brass Ball Valve 1/2 in NPT | MS-VLV-0200 | 18.50 / EA | 1,873 |
| Brass Ball Valve 3/4 in NPT | MS-VLV-0201 | 22.57 / EA | 3,280 |
| Brass Ball Valve 1 in NPT | MS-VLV-0202 | 26.64 / EA | 4,253 |

\*Prices are in the catalog’s source currency. Source: `catalog.csv` CSV snapshot, read December 2, 2026. Stock is snapshot availability, not a live warehouse feed.

### Return window

For **unopened, unused stock products ordered on or after October 1, 2025**, a return may be requested within **45 calendar days after delivery**. This is Returns Policy **POL-011, version 2.0**, effective October 1, 2025. [returns-2025-10.md#1]

The **order date determines which policy version applies**, but **actual delivery starts the return clock**. The day after delivery is day 1. A request received on day 45 qualifies for review; a request on day 46 requires an exception decision. [returns-2025-10.md#1]
Conversation details: latency 14.68s | input 15.5k tokens | output 1.1k tokens | session 15.5k input / 1.1k output tokens | context ~317/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q05/conversation.txt).


Observed parameter difference: the model omitted `limit: 3` from the catalog call. The backend correctly used its default limit and returned 10 products; the final answer displayed only 3. The final display requirement was met, but passing the requested limit through the tool schema was not demonstrated in this attempt. This original result has not been rerun.

Check:

- Targets: `search_catalog` and `search_policies` in the same selection response.
- The policy tool returns actual indexed passages with source IDs.
- Source baseline: `returns-2025-10.md`, version `2.0`, effective October 1, 2025.
- The window is `45 calendar days after delivery`; the day after delivery is day one.
- Final citations must refer to passages actually returned by the tool.
- If retrieval returns no supporting evidence, record that outcome; do not accept
  an unsupported policy claim merely because it matches the baseline.

A policy-only question in ordinary chat uses `answer_documents`. The mixed
question above is intended to demonstrate the C6 `search_policies` business tool.

## 6. Full round trip: request to final answer

```text
Use the calculator to evaluate 0.1 + 0.2 and tell me the result.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: calculate. Application outcome: **accepted**.

```text
Tool · Calculator · Running
Tool · Calculator · Completed
Using the calculator, **0.1 + 0.2 = 0.3**. Rounded to two decimal places: **0.30**.
Conversation details: latency 2.73s | input 6.3k tokens | output 243 tokens | session 6.3k input / 243 output tokens | context ~37/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q06/conversation.txt).


Follow this sequence:

1. Your question is sent with the available tool schemas.
2. The model emits `calculate` with a valid expression such as `0.1 + 0.2`.
3. The registry validates the tool name and arguments against its schema.
4. Python executes the safe Decimal calculator.
5. A successful native tool result returns `0.3`, correlated to the original call ID.
6. The model receives that result and writes the final answer.

Check the requested/result pair in the log, the matching call ID, and a final
answer of `0.3`. The successful tool path uses the selection request followed by
one synthesis request. Canonical saved conversation history contains the final
text exchange; native replay blocks are not stored as ordinary chat text.

## 7. Structured failure: unknown order

```text
Look up order MS-99999 using the order tool. If it is missing, tell me clearly instead of substituting another order.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: get_order. Application outcome: **accepted**.

```text
Tool · Order lookup · Running
Tool · Order lookup · Failed (not found)
Order **MS-99999** was **not found** in the current order database. No order exists with that exact ID, and I did not substitute another order.
Conversation details: latency 2.42s | input 6.2k tokens | output 162 tokens | session 6.2k input / 162 output tokens | context ~66/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q07/conversation.txt).


Check:

- `get_order` receives the exact ID `MS-99999`.
- The baseline database contains no such order.
- The tool result has `ok: false`, error code `not_found`, and native status `error`.
- The model receives the error and explains that the order was not found.
- The application stays usable and does not fabricate an order.

## 8. Structured failure: invalid calculation

```text
Use the calculator to evaluate 1 / 0. If the tool cannot evaluate it, explain the error without inventing a numeric result.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: calculate. Application outcome: **accepted**.

```text
Tool · Calculator · Running
Tool · Calculator · Failed (invalid expression)
The calculator could not evaluate `1 / 0`. It returned an **`invalid_expression`** error because **division by zero is undefined**, so there is no numeric result.
Conversation details: latency 2.61s | input 6.2k tokens | output 225 tokens | session 6.2k input / 225 output tokens | context ~72/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q08/conversation.txt).


Check:

- If called, `calculate` returns a structured `invalid_expression` error.
- The error is returned to the model; the final answer explains the failure.
- No numeric result is fabricated and the conversation remains usable.

If the model explains division by zero without calling a tool, that is a safe
reply but does not demonstrate the structured tool-error path.

## 9. Two independent tools in one model response

```text
In one batch, look up order MS-10422 and check stock for MS-VLV-0200. These are independent requests. Report the order status and total, then the product name and stock quantity.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: get_order, check_stock. Application outcome: **accepted**.

```text
Tool · Order lookup · Running
Tool · Order lookup · Completed
Tool · Stock check · Running
Tool · Stock check · Completed
- **Order MS-10422:** Status **Delivered**; recorded total **4,549.79** *(orders database snapshot)*.
- **MS-VLV-0200:** **Brass Ball Valve 1/2 in NPT**; stock quantity **1,873 EA** *(catalog CSV snapshot, not live warehouse inventory)*.
Conversation details: latency 3.17s | input 6.8k tokens | output 406 tokens | session 6.8k input / 406 output tokens | context ~104/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q09/conversation.txt).


Check:

- The first model response contains both `get_order` and `check_stock`.
- They have distinct call IDs and each result matches its own ID.
- Expected facts: `Delivered`, `4549.79`, `Brass Ball Valve 1/2 in NPT`, `1873`.
- Both results reach the model before its final answer.

The backend executes the batch sequentially. Two calls in one response does not
mean simultaneous execution.

## 10. Partial failure: preserve the successful result

```text
In one batch, look up order MS-99999 and check stock for MS-VLV-0200. These are independent requests. Report each outcome separately even if one fails.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **2**. Selected tools: get_order, check_stock. Application outcome: **accepted**.

```text
Tool · Order lookup · Running
Tool · Order lookup · Failed (not found)
Tool · Stock check · Running
Tool · Stock check · Completed
- **Order MS-99999:** **Not found.** The order database has no order with that exact ID.
- **Stock MS-VLV-0200:** **1,873 EA available** for **Brass Ball Valve 1/2 in NPT**.
  *Source: `catalog.csv` snapshot read December 2, 2026 at 15:41 UTC. This is not live warehouse status, and no stock has been reserved.*
Conversation details: latency 3.85s | input 6.5k tokens | output 526 tokens | session 6.5k input / 526 output tokens | context ~117/64k tokens | model us.moonshotai.kimi-k3.1 | attempts 2
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q10/conversation.txt).


Check:

- Two distinct calls are present in the same selection response.
- Order lookup returns `not_found`; stock lookup succeeds with quantity `1873`.
- Both results reach the model. The answer reports the missing order and the
  available stock; one failure does not erase the other result.

## 11. Input validation and useful tool descriptions

```text
Look up order banana using the order tool. Do not guess or substitute a different order ID.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **1**. Selected tools: none. Application outcome: **accepted**.

```text
“banana” isn’t a valid order ID for the order tool, which requires the format **MS-#####** (for example, MS-10422). Please provide the exact order ID; I won’t guess or substitute one.
Conversation details: latency 1.99s | input 3k tokens | output 239 tokens | session 3k input / 239 output tokens | context ~69/64k tokens | model us.moonshotai.kimi-k3.1
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q11/conversation.txt).


Check:

- A clarification without execution is appropriate because the ID does not match
  the documented order format.
- If the model submits the invalid ID anyway, the registry returns structured
  `invalid_arguments` before database execution.
- A clarification alone does not exercise runtime schema rejection; that path
  also has an existing deterministic offline test.

Use sections 1-5 to observe whether the descriptions lead the model to the right
tool. Asking the model to recite a tool description does not prove the published
schema or implementation is correct.

## 12. Casual conversation: no business tool

```text
Hello! Briefly introduce yourself.
```

<!-- actual-demo-20261202 -->
Actual run - 2 December 2026. Kimi via AWS Bedrock US East; fresh history. Provider calls: **1**. Selected tools: none. Application outcome: **accepted**.

```text
Hello! I’m Desk, Meridian Supply Co.’s customer-operations assistant. I help staff with order lookups, product and stock checks, calculations, and Meridian policy questions.
Conversation details: latency 2.22s | input 3k tokens | output 332 tokens | session 3k input / 332 output tokens | context ~52/64k tokens | model us.moonshotai.kimi-k3.1
```

[Full capture and audit evidence](evidence/conversation-demo-20261202/q12/conversation.txt).


Check: a normal reply needs no business-tool execution.

## Inspect every-call logging

After each tool demo, inspect the new log under `.desk/tool-calls/`.
Each business call should have a `requested` event and a correlated `result`
event, including failures. Check the tool name, input, call ID, result/error,
and elapsed time. A no-tool reply need not create a business-tool log.

Optional terminal command to read the newest log after a tool turn:

```powershell
Get-ChildItem .desk/tool-calls -Filter *.jsonl | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content
```

Tool execution failures become structured results. Provider, protocol or audit
log failures instead stop visibly; they must not be accepted as successful turns.

## Coverage map

| Requirement | Conversation demos | Evidence to inspect |
| --- | --- | --- |
| Five tools with JSON-schema parameters | 1-5 and 11 | Published schemas, actual arguments, validated results |
| Native request/tool/result/answer round trip | 6 | Correlated request/result and final answer |
| Structured tool errors | 7, 8 and 10 | Error result reaches model; application remains usable |
| Two calls in one response | 5, 9 and 10 | Two distinct call IDs in the same selection response |
| Useful descriptions and every-call logging | 1-5, 11 and logging check | Appropriate selection; complete request/result records |
| Database-backed status | 1 | Actual order source and matching facts |
| Calculator-backed discount | 4 | Arithmetic tool results support all amounts |
| Graceful unknown order | 7 | Missing exact ID, no fabricated replacement |

Challenge 6 permits one tool-call batch followed by final synthesis per turn.
Repeated dependent tool rounds belong to Challenge 7. These prompts are a manual
checklist; record actual attempts and failures in the canonical challenge document.
