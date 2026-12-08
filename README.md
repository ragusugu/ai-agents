# Desk

Desk is a terminal application for finding orders, answering questions from policy documents, extracting structured requests from email, and tracking long-running work. The Windows terminal connects to Desk on Azure and uses your Microsoft Entra sign-in to open your authorized workspace.

## 1. Set up the terminal on Windows

You need Git, Python 3.13, and a Microsoft account with access to a Desk workspace. Run the following in **Windows Command Prompt (`cmd.exe`)**. Lines starting with `REM` are comments.

For a fresh checkout, run these commands once. If you already have the repository, open its folder and continue with the next block.

```bat
REM Clone the branch that contains the Azure Desk terminal.
git clone --branch ch15 https://github.com/ragusugu/ai-agents.git "AI Agents"
cd /d "AI Agents"
```

From the repository root, create the Python environment used by `desk.cmd` and install its dependencies.

```bat
REM On a machine with several Python versions, check that 3.13 is available.
py -3.13 --version

REM Create the environment once. Reuse it on subsequent runs.
py -3.13 -m venv .venv

REM Install the packages into Desk's environment.
".venv\Scripts\python.exe" -m pip install -r requirements.txt

REM Verify the launcher can start.
desk.cmd --help
```

If you already have a clean checkout on `ch15`, use `git pull --ff-only` from the repository root to get the latest terminal changes, then re-run the dependency installation command above. In **PowerShell**, use `Set-Location` to enter the repository and run `.\desk.cmd` in place of `desk.cmd`. The examples below use Command Prompt.

## 2. Connect to Azure and sign in

```bat
REM Set the deployed Azure URL for this Command Prompt window.
set "DESK_AZURE_URL=https://sugan-desk-c15.eastus.cloudapp.azure.com"

REM Optional. Check the service status before signing in.
curl.exe -fsS "%DESK_AZURE_URL%/health"

REM Start Microsoft sign-in for this Azure endpoint.
desk.cmd service login --endpoint "%DESK_AZURE_URL%"
```

1. Open the Microsoft verification page shown by Desk.
2. Enter the device code from your terminal and sign in with your authorized account.
3. Return to the terminal and look for `Signed in` and the workspace name.

If Desk asks you to choose a workspace, use the tenant UUID printed at sign-in in place of `YOUR_TENANT_ID`.

```bat
REM List the Desk workspaces you can access.
desk.cmd service tenants --endpoint "%DESK_AZURE_URL%"

REM Choose one of the tenant IDs from that list.
desk.cmd service tenant YOUR_TENANT_ID --endpoint "%DESK_AZURE_URL%"
```

## 3. Start your first conversation

```bat
REM Check both the service and your saved sign-in.
desk.cmd service status --endpoint "%DESK_AZURE_URL%"

REM Open the interactive Azure conversation.
desk.cmd chat --endpoint "%DESK_AZURE_URL%"
```

At the `You ›` prompt, type `hi` or try the sample order question below if your workspace has the demo orders. Sending a message can use the live Foundry model and incur usage charges.

```text
Where is order MS-10422 right now?
```

Desk streams the reply and may show **Tool** lines as it checks a source. After a completed turn, the **Usage** line shows input and output tokens, cache counts when present, service latency, and estimated model cost. **Session total** shows the running usage for accepted turns in the saved conversation. Keep the **Job** ID if you want to check the result later. Usage that the provider has yet to confirm is marked incomplete.

Use `/exit` to return to Command Prompt. If Desk has saved your Azure endpoint, you can reopen the conversation with `desk.cmd chat`. If you open a new Command Prompt and want to specify the endpoint explicitly, set `DESK_AZURE_URL` there again.

For a one-off question from Command Prompt, use:

```bat
REM Send one question without opening the interactive prompt.
desk.cmd ask "Where is order MS-10422 right now?" --endpoint "%DESK_AZURE_URL%"
```

## 4. Use the commands inside Desk

Type these commands at the **`You ›` prompt**. Enter `/` to see the menu.

| Command | What it does |
| --- | --- |
| `/ask QUESTION` | Ask a question from within the current conversation. |
| `/chat [MESSAGE]` | Continue the conversation. Enter `/chat` on its own to see job and report options. |
| `/save NAME` | Save a name for the current hosted conversation. |
| `/reset` | Start a fresh conversation. |
| `/load NAME` | Return to a named conversation for the same signed-in account and workspace. |
| `/ingest PATH` | Index a UTF-8 Markdown file or folder in the current workspace. |
| `/structured-output PATH` | Extract and validate structured requests from an email file or folder. |
| `/exit` | Close this terminal conversation. |

For example, to save a conversation, start another, and then return to the first:

```text
/save order-review
/reset
/load order-review
```

### Ask questions about your documents

Replace the sample path with a UTF-8 `.md` file or a flat folder of Markdown policies. Use double quotes around paths with spaces. This uploads the selected files to your current workspace.

```text
/ingest "C:\Desk Demo\policies"
What is the return window? Cite the policy that supports the answer.
```

For the advanced index, use `/ingest "C:\Desk Demo\policies" --rag-mode advanced`. Desk can use the indexed policy and catalog sources when they are available in the workspace. A policy answer should cite the relevant source and say when the information is absent.

### Extract structured information from emails

Replace the sample path with a `.txt` or `.eml` file, or a folder containing those files.

```text
/structured-output "C:\Desk Demo\emails"
```

Desk submits the selected emails for validation and shows progress and a summary. It processes every email in the selected folder and shows at most 15 sample outputs by default. The job ID lets you inspect the final result.

### Follow jobs and respond to approvals

Use the exact IDs shown by Desk in place of `JOB_ID` and `REQUEST_ID`. When a workflow asks for approval, follow that workflow's job to see the pending request. Record a decision only after reviewing the request and if your account has approval permission.

| Command | What it does |
| --- | --- |
| `/chat --job JOB_ID` | Show the job's current state and any saved result. |
| `/chat --follow JOB_ID` | Replay saved events and watch for the result. |
| `/chat --reconnect` | Recover an interrupted request in the current terminal state. |
| `/chat --decision JOB_ID REQUEST_ID approve` | Approve the pending request and follow the workflow. |
| `/chat --decision JOB_ID REQUEST_ID reject` | Reject the pending request and follow the workflow. |
| `/chat --decision JOB_ID REQUEST_ID edit 450.25` | Record a permitted edited amount and follow the workflow. |

When your workspace has the data and permissions, you can request an order audit for explicit dates or a mock refund from ordinary chat. Keep any workflow job ID separate from the job ID for its originating conversation turn.

Here are two read-only prompts to try in separate turns. Adjust the audit dates to match the orders in your workspace.

```text
Calculate a 12% discount on 340 units priced at 1,875 each.
Audit orders from 2026-12-01 through 2026-12-07 for pricing discrepancies. Give me the job ID.
```

### View usage reports and submit feedback

| Command | What it does |
| --- | --- |
| `/chat --metrics` | Show workspace job timings, success rates, tool errors, and alerts. |
| `/chat --costs` | Show the workspace's recorded provider usage and estimated cost. |
| `/chat --eval-candidates` | Show items queued for evaluation review. Requires the tenant's reviewer scope. |
| `/chat --feedback JOB_ID pass Checked against the source.` | Save feedback for review. Use `fail` for an incorrect result. |

The three report commands default to the last 24 hours. To select a period, give both timestamps, with UTC offsets. The service accepts a window of up to 31 days.

```text
/chat --costs 2026-12-01T00:00:00Z 2026-12-08T00:00:00Z
```

## 5. Troubleshoot or sign out

| What you see | What to check |
| --- | --- |
| `desk.cmd` cannot start the Python executable | Run the environment setup from the repository root. Confirm that `.venv\Scripts\python.exe` exists. |
| Sign-in fails or the device code expires | Run the Azure sign-in command again and use the device code shown by that run. |
| Desk asks for a tenant | Run `desk.cmd service tenants` and select an authorized UUID. |
| A report or approval is denied | Check the selected workspace and your permissions for the action. |
| A reply disconnects or the status is uncertain | Use `/chat --reconnect` or check the saved job ID before re-submitting work. |
| The terminal is missing the new usage or report features | Update the `ch15` checkout, close the old Desk process, and open a new one. |

When you want to sign out of this Windows terminal:

```bat
REM Clear the saved sign-in for this Azure endpoint.
desk.cmd service logout --endpoint "%DESK_AZURE_URL%"
```
