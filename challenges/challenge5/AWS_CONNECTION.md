# Two project-local AWS accounts

**Verified 29 November 2026.** Both accounts are preserved and selectable. **Default routing: conversational chat uses original/Sonnet; task/workflow calls use Sugan/Kimi.** No global AWS defaults/profiles, keys or IAM resources were changed.

## Select an account in `.env`

Keep the existing original credential fields and provider settings. Start a new Desk command/chat process after editing selectors:

```dotenv
# Existing original values remain unchanged; do not replace their secrets.
AWS_REGION=us-east-1
DESK_MODEL=global.anthropic.claude-sonnet-5-5
DESK_AWS_ACCOUNT=auto
DESK_CHAT_ACCOUNT=original
DESK_TASK_ACCOUNT=sugan

# Separate personal-account configuration; references existing credentials.
DESK_SUGAN_AWS_PROFILE=default
DESK_SUGAN_AWS_REGION=us-east-1
DESK_SUGAN_MODEL=us.moonshotai.kimi-k3.1
```

- `DESK_AWS_ACCOUNT=original`: original project credentials, original region and Claude model; account **682…1256** verified by STS.
- `DESK_AWS_ACCOUNT=sugan`: existing `default` credential profile for personal Sugan account **299…6474**, with the verified US Kimi K3.1 inference profile. STS verified this is the same account referenced by the separately named `sugan` login profile.

With `auto`, normal `/chat` and ordinary chat turns resolve **chat → original/Sonnet**; ask/RAG, rewriting, structured extraction and judges resolve **task → Sugan/Kimi**. A workflow invoked inside chat keeps the task route and does not inherit Sonnet. Local ingestion/save/load/reset do not create an LLM client.

For an explicit all-operation override, set `DESK_AWS_ACCOUNT=original` or `sugan`; otherwise keep `auto`. A CLI `--model` overrides only that operation’s model on its routed account, never guesses a billing-account switch. Explicit API/connection-script `--account` overrides purpose selection.

These are actual SDK selections, not unused labels. Shared `src/configuration.py` selects account/region/profile/model. The original branch explicitly uses preserved project credentials; the Sugan branch uses an explicit named Session so the original AWS_* variables cannot override it. Desk ask/chat/workflows and advanced rewriting resolve their model through the shared selection.

Focused mocked integration tests exercise a plain Sonnet chat followed by a Kimi `/ask` workflow in the same session, model override precedence, and static-credential isolation. The connection script shares the application’s account/session helper and also accepts `--purpose chat|task`.

The existing global profile named `default` belongs to Sugan; it is **different from the original project account**. No global default is switched. The separately named `sugan` login session is expired/revoked, but the verified working `default` credentials access the same personal account, so no sign-in is required for this configuration.

## What was restored and preserved

An internal value comparison against the original ignored backup proved `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` were unchanged; no original credential field was removed. All original field values are now preserved. `DESK_MODEL` was restored to its original value. The temporary `DESK_AWS_PROFILE` selector added during the single-account setup was removed and replaced by the explicit dual-account selector above. Recoverable backups remain under ignored `.desk/config-backups/`; never publish their contents. Sanitized comparison: [audit](../../.desk/dual-account-config-audit.json).

`awscrt==0.38.0` was installed only into project `.venv` because the installed botocore login provider requires that exact extra dependency. No local generative model was installed.

## Connection script and actual outcomes

Script: [`scripts/check_aws_connection.py`](../../scripts/check_aws_connection.py), the project connection helper; the broader scripts folder remains ignored and this specific reviewed helper is included with the task. It never prints secrets/tokens/full account IDs or writes global configuration. Either account can be tested without editing `.env`:

```powershell
.\.venv\Scripts\python.exe scripts/check_aws_connection.py --account original --output .desk/aws-dual-original.json
.\.venv\Scripts\python.exe scripts/check_aws_connection.py --account sugan --output .desk/aws-dual-sugan.json
.\.venv\Scripts\python.exe scripts/check_aws_connection.py --account sugan --probe --reasoning-effort none --output .desk/aws-personal-kimi-ok.json
```

Actual STS outcomes after the correction:

| Selection | Model selection | STS | Credential source |
| --- | --- | --- | --- |
| original | global.anthropic.claude-sonnet-5-5 | success, 682…1256 | preserved project credentials, explicit SDK Session |
| sugan | us.moonshotai.kimi-k3.1 | success, 299…6474 | existing named `default` credentials |

Personal Bedrock discovery returned `moonshotai.kimi-k3.1` plus ACTIVE US/global profiles. The US profile was tested with only this generic prompt:

```text
Endpoint: https://bedrock-runtime.us-east-1.amazonaws.com
Prompt: Reply with exactly OK.
Response: OK
Stop reason: end_turn
Input tokens: 23; output tokens: 10
```

Two tiny personal-account probes were made. The initial 32-token call was accepted but returned no final text before reaching its output allowance; the second used `reasoning_effort=none` **for the probe only** and returned OK. No project-wide reasoning default was changed. [AWS's Kimi model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-moonshot-ai-kimi-k3-1-highspeed.html) documents default reasoning and Converse limitations; actual output is the connection evidence.

Raw sanitized records: [original STS](../../.desk/aws-dual-original.json), [Sugan STS](../../.desk/aws-dual-sugan.json), [Kimi discovery](../../.desk/aws-personal-kimi-discovery.json), [successful Kimi probe](../../.desk/aws-personal-kimi-ok.json).

## Evaluation boundary and new authorization

The original Claude report remains separate: 14 counted evaluation requests against its prior 104 cap, plus the separately documented [offline-regression incident](evidence/provider-incident.json) with incomplete historical transport accounting. No exact old-budget remainder is asserted. Original credential assignment bytes remain identical to the saved backup.

After the earlier automatic approval rejection, the user explicitly authorized a NEW 96-additional-request Kimi validation with the frozen synthetic questions/history and retrieved policy/catalog snippets, <=1,024 output tokens, validation-only `reasoning_effort=none`. That run completed exactly **96 requests** on Sugan/default/us-east-1/`us.moonshotai.kimi-k3.1`: 88 evaluation + eight demos, no transport retries. The [single persisted ledger](evidence/kimi-validation/ledger.json) binds the endpoint/account/model/corpus/prompt settings and is exhausted. No new generic probe was made.

[Read-only verification](evidence/kimi-validation/verification.json) records all 96 unique SDK response IDs and usage. Exact SKU/newer-policy/follow-up/save-reset-load demos passed; 21/40 faithfulness judgments validated and 19 were rejected. Full-40 faithfulness and human review remain pending. Pricing is not configured, so monetary cost is unknown. Further inference requires a new explicit cap. Ordinary project purpose routing remains chat→original/Sonnet and tasks→Sugan/Kimi; validation-only reasoning did not alter the general project default.

Offline validator follow-up: the original 21/40 exact-v1 snapshot remains unchanged. A separate `format-aware-v2` report validates 39/40 saved judgments (213/215 supported claims); q16 and human review remain pending. The [offline proof](evidence/kimi-offline-revalidation-v2/validation.md) confirms protected originals unchanged and zero additional requests. The ledger still contains exactly96; account configuration and model routing were not changed.

Final local verification uses SDK guards and controlled clients; no new STS/inference probe was sent. Both credential/model assignment bytes remain preserved. Resume/demo checks now reject a replacement or missing report-bound ledger before client construction; the original96-request ledger is unchanged.
