---
name: delay-apology
description: Create a local apology draft for one supplied real order reference; never send email.
---

Use this capability when the user requests a delay apology draft and has supplied
an order reference and recipient. Read actual order/policy evidence first; ask
for missing facts. Make no delivery-date or stock promise without source evidence.

Run the folder script through `skill_run` with `order_id`, `recipient`, and
`body`. The body must include the exact order ID. It writes only `/work/draft-apology.json`
inside the configured sandbox work directory; no email is sent. It does not
infer refunds or approve business actions. Run `harness_verify` afterward; the
host validator checks the draft against operator-configured real references.
