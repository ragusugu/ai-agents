---
name: monthly-order-report
description: Summarize explicitly supplied monthly order rows using exact decimal totals in a local report.
---

Use when a user requests a monthly report and the relevant source rows have
already been retrieved. Supply `month` as YYYY-MM and `orders` as a list of
`id`, `date` (YYYY-MM-DD), `currency`, and exact decimal-string `total`.
Ask for missing dates; never infer the month from an unknown date. Keep totals
separate by currency; do not convert or sum different currencies.

Run `skill_run` after loading this body. The sandbox script writes
`/work/monthly-report.json` and returns exact counts/totals; it cannot read the
canonical order database. Inputs and source provenance remain the caller's
responsibility. Run `harness_verify` before finishing; no refund or email action
is part of this skill.
