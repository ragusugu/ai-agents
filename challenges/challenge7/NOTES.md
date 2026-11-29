# Challenge 7 — Break It experiments

29 November 2026 (Asia/Calcutta). Only the three Challenge 7 PDF Break It prompts, actual experiment outputs and directly related learning belong here. General requirements, decisions, stages, model verification and tests are in [challenge7.md](challenge7.md). Source: [PDF extracted text, page10](../../documents/references/source-extracted.txt).

## 1. Give the order tools to an IDE teammate

**Source prompt:** “A teammate wants your order tools inside their IDE assistant. How do you give them that?”

**Observed boundary:** real local JSON-lines subprocess bridge/schema probes passed. **No actual IDE assistant was installed, configured or tested.** This is custom integration glue, not an MCP server/client or proof of IDE acceptance.

The [adapter](ide_adapter.py) exposes only four read-only schemas: `get_order`, `search_catalog`, `check_stock`, `list_orders`. It rejects write tools; no model/API call or global IDE setting change. A teammate would need to launch this process and implement tool-schema/call/result-ID/error mapping in their assistant-specific extension. An arbitrary IDE does not automatically understand this protocol.

Actual local subprocess arguments:

```json
[
  "C:\\Users\\suganeshwaran\\Desktop\\AI Agents\\.venv\\Scripts\\python.exe",
  "C:\\Users\\suganeshwaran\\Desktop\\AI Agents\\challenges\\challenge7\\ide_adapter.py",
  "--fixture",
  "C:\\Users\\suganeshwaran\\Desktop\\AI Agents\\data\\challenge7\\customer-workflow.fixture.json",
  "--trace",
  "C:\\Users\\suganeshwaran\\Desktop\\AI Agents\\challenges\\challenge7\\evidence\\break-it-20261129\\ide-tools.jsonl"
]
```

Actual stdin line:

```json
{
  "id": "ide-probe-1",
  "tool": "get_order",
  "arguments": {
    "order_id": "MS-10099"
  }
}
```

Actual stdout (exit0, correlated ID; synthetic fixture data):

```json
{
  "id": "ide-probe-1",
  "result": {
    "toolResult": {
      "toolUseId": "ide-probe-1",
      "status": "success",
      "content": [
        {
          "json": {
            "ok": true,
            "data": {
              "order": {
                "order_id": "MS-10099",
                "customer": "Alder Packaging LLC",
                "status": "Pending",
                "order_date": "2025-09-11T12:40:00Z",
                "ship_date": null,
                "delivered_date": null,
                "carrier": null,
                "total": "268.53"
              },
              "items": [
                {
                  "line_id": "OLI-000311",
                  "order_id": "MS-10099",
                  "sku": "MS-SAF-0210",
                  "quantity": 10,
                  "unit_price": "15.45",
                  "line_total": "154.50"
                },
                {
                  "line_id": "OLI-000312",
                  "order_id": "MS-10099",
                  "sku": "MS-LUB-0203",
                  "quantity": 1,
                  "unit_price": "41.50",
                  "line_total": "41.50"
                },
                {
                  "line_id": "OLI-000313",
                  "order_id": "MS-10099",
                  "sku": "MS-FST-0201",
                  "quantity": 1,
                  "unit_price": "11.96",
                  "line_total": "11.96"
                },
                {
                  "line_id": "OLI-000314",
                  "order_id": "MS-10099",
                  "sku": "MS-FST-0210",
                  "quantity": 3,
                  "unit_price": "20.19",
                  "line_total": "60.57"
                }
              ],
              "promised_delivery_at": "2026-07-25T12:00:00Z",
              "source": {
                "kind": "isolated synthetic test supplement",
                "file": "customer-workflow.fixture.json",
                "sha256": "b7051a355f87bf02894e928b8085153ddd8822f748604efe84ce863df6d50c78",
                "warning": "Promised dates and controlled stock are synthetic; not canonical/historical/live inventory."
              }
            }
          }
        }
      ]
    }
  }
}
```

Actual schema command adds `--describe`. Parsed actual stdout names (4 strict JSON-schema contracts):

```json
[
  "get_order",
  "search_catalog",
  "check_stock",
  "list_orders"
]
```

**Failure observed during the schema probe:** Windows subprocess output was CP1252 while the caller decoded UTF-8:

```text
UnicodeDecodeError: 'utf-8' codec can't decode byte 0x92 in position 3007: invalid start byte
TypeError: the JSON object must be str, bytes or bytearray, not NoneType
```

The bridge now explicitly configures stdin/stdout/stderr as UTF-8; real order and schema probes then passed. A regression executes the actual schema subprocess with both SDK client factories blocked. Learning: packaging a Python function is insufficient; a consumer-specific protocol, schema exposure, correlation, encoding and error behavior are additional work. MCP interoperability belongs to Challenge8.

## 2. Add one third-party capability; count the glue

**Source prompt:** “Add a third-party capability (a shipping-carrier API, Slack, GitHub). Count the lines of custom glue.”

Chosen experiment: unauthenticated **public GitHub repository metadata**, `python/cpython`. [GitHub's official repository endpoint](https://docs.github.com/en/rest/repos/repos#get-a-repository) supplies a fixed-host GET. The [adapter](../../src/agent_loop/github_experiment.py) validates owner/repo, rejects arbitrary URLs/path traversal and redirects, caps the response, uses a10-second timeout and one attempt, and returns structured errors. It neither reads GitHub credentials nor exposes writes/private resources. `--agent-github` opts in for C7 only; ordinary chats do not gain it.

Actual executed runner:

```powershell
.\.venv\Scripts\python.exe challenges/challenge7/break_it.py
```

Actual capability call: `get_public_repository(owner="python", repo="cpython")`.

Actual returned metadata (a time-specific public snapshot, not current forever):

```json
{
  "full_name": "python/cpython",
  "html_url": "https://github.com/python/cpython",
  "description": "The Python programming language",
  "language": "Python",
  "default_branch": "main",
  "stargazers_count": 78421,
  "forks_count": 36473,
  "open_issues_count": 9384,
  "archived": false,
  "updated_at": "2026-11-29T16:01:06Z",
  "source": {
    "url": "https://api.github.com/repos/python/cpython",
    "method": "GET",
    "api_version": "2026-03-10",
    "read_at": "2026-11-29T16:17:10.635842+00:00",
    "authenticated": false,
    "response_bytes": 5974
  }
}
```

Observed **1 HTTP request**, GET only, no authentication/redirect/retry/provider call. Later `--refresh-local` runs repeated only local bridge/schema probes and source counting; the original HTTP result/log was preserved. This tests the actual HTTP adapter; **native LLM selection of the optional GitHub tool was not separately tested**, and no real IDE consumer was connected.

Reproducible counting rule: nonblank, non-comment physical Python lines, excluding AST-identified module/class/function docstrings. Imports/configuration/string-literal continuations count. Only third-party adapter, IDE bridge and explicitly selected shared wiring count toward integration glue. Runner/tests are reported separately; generated artifacts and the unrelated core engine are excluded.

| Category | File | Count |
| --- | --- | ---: |
| third_party_adapter | `src/agent_loop/github_experiment.py` | 58 |
| ide_protocol_bridge | `challenges/challenge7/ide_adapter.py` | 39 |
| Shared CLI/schema/engine wiring | Explicit line lists below | 12 |
| **Integration total** | Unique included source lines | **109** |
| experiment_runner (separate, excluded from integration total) | `challenges/challenge7/break_it.py` | 75 |
| focused_tests (separate, excluded from integration total) | `challenges/challenge7/test_experiments.py` | 94 |

Actual shared-file line lists at this revision:

```json
{
  "src/desk.py": [
    281,
    282,
    283,
    284,
    285,
    288,
    289,
    290,
    1023
  ],
  "src/agent_loop/engine.py": [
    129
  ],
  "src/agent_loop/tools.py": [
    32,
    35
  ]
}
```

[Saved report/source hashes](evidence/break-it-20261129/report.json), [actual HTTP request/result log](evidence/break-it-20261129/http.jsonl), [actual local tool log](evidence/break-it-20261129/ide-tools.jsonl). Counts describe this revision and rule, not a universal effort/quality measure. To recount without another network request, run `break_it.py --refresh-local`.

Learning: even one small API requires validation, transport/status/timeout/bounds handling, provenance, schema publishing, optional routing and tests. The IDE bridge adds another consumer protocol. Direct function reuse does not eliminate integration glue.

## 3. Five agents and ten systems

**Source prompt:** “Imagine 5 agents and 10 systems. How many integrations is that?”

Assessment using the actual custom adapters above: the naive full-mesh case has **5 ×10 =50 potential agent-system pairings**. This is a conceptual count, not50 measured/built integrations. Only one external public capability was implemented; zero actual IDE assistants were tested. Some transport/schema/auth code can be shared, but every consumer still needs a compatible contract and error/provenance handling. The experiment motivates a standard interface in Challenge8; it does not implement MCP prematurely.
