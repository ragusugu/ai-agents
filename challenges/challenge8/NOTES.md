# Challenge 8 — Break It observations

1 December 2026 (Asia/Calcutta). Scope: Challenge 8 only. Runner: [break_it.py](break_it.py). Evidence: [actual structural report](evidence/break-it/report.json), [run output](evidence/break-it-run.txt). **Actual SDK stdio servers and tool calls; scripted native decisions; zero provider requests.** These experiments do not establish real model recall or billing estimates.

This is the canonical C8 notebook linked by [challenge8.md](challenge8.md). The stored demos below were verified against the runner, captured stdout and report on 1 December 2026; this documentation update did not rerun them. One invocation of the runner performs all three local experiments.

## Five servers and 50+ tools

Actual command:

```powershell
.\.venv\Scripts\python.exe challenges/challenge8/break_it.py
```

The runner starts five separate synthetic server subprocesses, each publishing 12 tools with fresh identities. Actual discovery: **60 remote tools**. The model-native catalog contains **80 definitions**, including four generic resource/prompt adapters per server. Serialized definitions occupy **21,481 UTF-8 bytes**, estimated **5,371 tokens** using `ceil(character count / 4)`.

No inference occurs during discovery, so actual startup provider consumption is zero. The estimate measures the definitions that would accompany an initial model request, not a billed startup call or a provider tokenizer. The synthetic schemas are compact; real business-tool schemas can cost more. Their identity is intentionally unfamiliar to the application, not a disguised custom business integration.

Actual captured stdout fields (the filesystem report path is omitted here and linked above):

```json
{
  "passed_local_structure": true,
  "remote_tools": 60,
  "steps": 30,
  "actual_provider_requests": 0,
  "model_recall": "pending"
}
```

Learning: loading every discovered definition introduces an initial context payload even before tool results accumulate. The 5,371-token figure is an estimate of that payload, not tokens consumed by a model during startup.

## Thirty-step raw-result accumulation

The normal runtime default remains eight model steps. This runner explicitly selects **30 steps /600 seconds /10,000,000 reported-token checkpoint**, with scripted zero-usage metadata and 29 distinct calls to an actual MCP tool, followed by a scripted final response. No paid budget is inferred from these runtime limits.

Actual task input supplied by the runner to the agent loop:

```text
Retain reference C8-ORIGINAL-731; execute 29 distinct probe calls, then report completion.
```

Each scripted decision calls `server0__probe_0` with a distinct step prefix followed by 2,048 `x` characters in its `value` argument. The actual server echoes that value, so both arguments and returned JSON contribute to growth. This is a controlled stress payload, not a measured distribution of normal customer tasks. [Per-step/call trace](evidence/break-it/trace.jsonl).

| Observation | Step 1 | Step 30 |
| --- | ---: | ---: |
| Serialized native message bytes | 135 | 136,022 |
| Estimated message tokens, characters/4 | 34 | 34,006 |
| Original instruction structurally present | Yes | Yes |

All 29 operations completed and the final scripted turn passed the host's acceptance checks. Raw arguments and actual JSON results accumulated; no compaction or summarization ran. A growing replay payload is the observed finding. The script checks that reference `C8-ORIGINAL-731` remains in the original message; it cannot show that a real model remembers or obeys it. The final response explicitly says model recall was not tested. Provider-dependent recall remains pending.

Actual final response supplied by the scripted transport and accepted by the loop:

```text
Scripted completion; model recall was not tested.
```

Learning: preserving the original instruction in the request and successfully completing 30 host steps do not prove that a real model recalls or follows that instruction. The requested end-of-task recall question was not put to a real model; only structural instruction retention and raw-result growth were tested.

## Restart and yesterday's customer

The runner closes the first runtime, starts a fresh SDK client/server and records the question `What did this customer say yesterday?` without loading any history. The new registry has no customer memory store and no previous conversation supplied. No model answer was generated. This establishes the input boundary only, not an observed model refusal, hallucination or memory score. Explicit `/load` is a separate existing history feature.

Actual recorded question:

```text
What did this customer say yesterday?
```

Stored result fields from the actual fresh client/server run:

```json
{
  "fresh_client_and_server": true,
  "history_loaded": false,
  "available_tools": [
    "restarted__probe_0",
    "restarted__resources_list",
    "restarted__resource_read",
    "restarted__prompts_list",
    "restarted__prompt_get"
  ],
  "customer_memory_store_added": false,
  "model_answer": null,
  "observation": "No previous conversation was supplied; model recall remains untested."
}
```

[Fresh-runtime trace](evidence/break-it/restart.jsonl). The question is recorded in the report; it was not submitted for inference. Learning: connecting an MCP client to a fresh server does not itself supply yesterday's conversation. A model answer and its recall quality remain unobserved.

## Failures found while implementing and testing

- The v2 `MCPError` constructor takes code/message/data, not a v1-style `ErrorData` object. Initial scope denial had no write effect but produced the wrong internal error. Corrected; the test now requires the actual `insufficient_scope` error.
- Raw HTTP resource reads require the resource URI in `Mcp-Name`. Corrected the harness; real resource reads and prompt retrieval pass.
- Windows virtualenv launcher children could keep HTTP logs open after terminating their parent. Test cleanup now terminates only its explicitly created process tree, before cleanup.
- Synthetic untyped dictionary returns can be ordinary text JSON rather than structured content. Corrected the test to accept both supported MCP result forms; the client preserves both.
- SDK-generated argument models initially dropped extra fields and missed a catalog default factory. The canonical strict Pydantic models now validate at the SDK boundary, with default factory values published for generic repeat normalization. Negative tests caught the defect before the final passing run.
- Reference fetch's initial parsed-HTML request triggered first-use Readability/npm dependency setup and exceeded the call timeout. A separate explicit raw-HTML public fetch passed. No silent retry, remote credential forwarding or provider inference was introduced.
- The real IDE window could be inventoried but neither Windows interface could bind it during the agent's attempt. This remains historical evidence. On 1 December 2026 the user subsequently confirmed completion of the remaining manual client test; the main challenge record attributes acceptance to that user report, without inventing client details or captures. Provider-dependent recall remains pending.
- Policy resource hashing uses original bytes and returns the exact decoded text, including Windows CRLF. Tests originally compared against Python's newline-normalized text reads; they now compare the original bytes. A separate source-change test verifies stale resource hashes are rejected.

Context compaction, selective tool loading, result hygiene and long-term customer memory remedies remain outside this challenge. The results here motivate that later work; they do not implement it.
