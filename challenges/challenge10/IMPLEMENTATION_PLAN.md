# Challenge 10 implementation plan — harness

Prepared on `ch10`, 1 December 2026, before application edits. Start checkpoint: final C9 `e9993a3c164081de2b5d1e09b4bb54edc7f11ffc`, clean and remote-verified. Source: actual PDF pages 2/13; [main checklist](challenge10.md), canonical [Break It notes](NOTES.md), [root log](../../PROGRESS_LOG.md). Only C10 is active; C11 has no branch/plan.

## Research gate

Local observations: the C7 native loop owns budgets, replay, tool IDs and accepted-turn decisions; C8 validates discovered MCP schemas/evidence/receipts before C9 reduces results. C9 provides paging/compaction and customer memory, but no durable native execution resume or per-tool approval layer. Existing MCP audit is fsynced append-only JSONL; its argument hashes are insufficient alone to resume a pending native response. Eight slash commands remain unchanged. Project `AGENTS.md` is currently guidance for development, not loaded into an agent run.

No `graphify-out/graph.json` exists, so direct source inspection was used. Repo virtualenv lacks pypdf; bundled PDF runtime successfully extracted both complete source pages. Docker/Podman were not found on PATH or known installation paths. Unrestricted `wsl --list --verbose` reports no installed distributions. **Real sandbox validation is blocked by missing runtime**, not silently replaced by a host subprocess.

Primary sources checked on 1 December 2026:

- [Docker run reference](https://docs.docker.com/reference/cli/docker/container/run/) — immutable image, read-only root, dropped capabilities, process/resource limits and mounts. Use fixed argv, never model-supplied Docker flags.
- [Docker none network](https://docs.docker.com/engine/network/drivers/none/) — separate network stack with loopback only; `--network none` is required, not a Python socket monkeypatch.
- [Docker security](https://docs.docker.com/engine/security/) — daemon authority is powerful. Only fixed local engine endpoint, no socket mount, no privileged mode, no host namespaces.
- [Windows installation requirements](https://docs.docker.com/desktop/setup/install/windows-install/) — a working Linux-container engine requires separate host setup. Do not install system components, enable virtualization or accept licenses implicitly.
- [Agent Skills specification](https://agentskills.io/specification) — name/description at discovery, body on demand, scripts in the folder. Operator-approved runtime skill root; scripts execute inside the sandbox only.
- [Python fsync](https://docs.python.org/3/library/os.html#os.fsync) — flush then fsync for durable log records; hash chaining detects accidental mutation, not hostile local tampering with the entire log.
- [Kimi exact model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-moonshot-ai-kimi-k3-1-highspeed.html) — prior reasoning must be removed for Kimi Converse replay. Resume logs never persist private reasoning; harness native resume is scoped to the configured Kimi path. No paid inference for research.

## Alternatives and decisions

1. Keep a thin registry decorator and add optional native-response checkpoints to the existing bounded loop. A second autonomous loop/framework would duplicate budget/effect logic and is unnecessary. Optional SDK rewrite stretch is deferred.
2. Use a local Linux Docker engine with a preinstalled approved image pinned to its content ID. A host Python process, AST allowlist, or Python `exec` namespace is not isolation. Windows AppContainer/WSL setup would add platform-specific machinery and still needs separate acceptance. Missing Docker fails closed.
3. Ask returns a durable pending approval and ends the current invocation without waiting on stdin. A later explicit local human decision plus `--resume` continues. This demonstrates tomorrow-style waiting via restart, not a literal day elapsed or production manager identity.
4. Per-native-call write-ahead intent/result ledger: completed results replay from durable cache; ambiguous started calls never execute again automatically. Checkpoints capture public native messages and cumulative budgets before executing a response batch. No private reasoning, credentials or canonical email corpus in new demos.
5. Skills discovered from the explicitly configured project skill root on each tool configuration/load/run. Only name/one-line description initially; generic load/run tools expose no hardcoded business dispatch. Deleting a folder removes it without source edits. New skill scripts use the same sandbox and cannot run on the host.
6. Verification is mandatory: model invokes `harness_verify`, then on-stop reruns deterministic validation against current state. No final acceptance when missing/stale verification, malformed draft, unknown order reference, unapproved effect or audit failure.

## Requirement → change → verification

| PDF requirement | Implementation | Evidence gate |
| --- | --- | --- |
| B1 per-tool allow/ask/deny, argument rules; read-only/ask-on-write/auto | Strict JSON policy; explicit tool effects; unknown tools denied; exact Decimal threshold rules override modes | cleanup gate; boundary ₹5,000/₹10,000; invalid/NaN values, auto cannot override explicit deny/ask; approval hash binding |
| B2 pre/post/on-stop hooks; audit and draft real-order check | Trusted local callback API; pre-hook modification revalidated before permission; post results and stop events durable; deterministic reference validator | blocked/modified actions, post-hook failure after effect, bogus order rejected, audit error cannot accept |
| B3 real code container/microVM, no network, one work mount | Fixed local Docker endpoint, approved local image ID, `--pull never`, network none, rootfs read-only, unprivileged UID, dropped caps/no-new-privileges, bounded CPU/memory/PIDs/output/time, only per-run work bind | real sentinel/home/network probes, generated output, timeout cleanup; **blocked until engine available**; command-construction tests are not isolation proof |
| B4 two skill folders, description-only discovery/body on demand | delay-apology/monthly-order-report SKILL.md + Python scripts; generic skill loading/run; runtime deletion/replacement checks | body absent initially, load/run, deletion removes capability, symlink/traversal/changed script rejection |
| B5 project instructions loaded at start, repeatable mistakes become rules | Snapshot project AGENTS.md into run binding/prompt; add scoped learned rules to the C10 fixture instructions when reproduced | startup content appears; changed instructions/policy on resume fail until explicit new run; do not edit unrelated rules automatically |
| B6 every event appended JSONL; --resume after kill | fsynced hash-chain event log, exclusive lock, cumulative budget/elapsed checkpoints, public native replay, intent/result reconciliation | forced process-tree termination, replay pending batch without duplicate committed effect; truncated record/tamper/concurrent run/unknown effect blocked |
| B7 self-verification before done | generic verifier tool plus stop-time rerun | omitted/stale check and nonexistent order references rejected; accepted result only after validation |
| D1 cleanup stopped at permissions | explicit sample cancel/cleanup deny or ask | actual host denied/pending event and no fixture mutation |
| D2 code cannot read home/internet | actual container test | blocked by missing engine until observed, not inferred from flags |
| D3 hard kill/resume completes | actual owned child killed then resumed with scripted native transport | original task/native IDs/budgets/effects retained; no duplicate writes; label model decisions scripted |
| D4 delete folder removes capability | dynamic discovery/load/run checks | temporary copied skill removed during runtime; canonical skills preserved |
| Stretch SDK rebuild/one-page tradeoffs | deferred optional | no claim of completion |
| Break It delayed manager approval >₹5,000 | durable ask/nonblocking pending, explicit local manager simulation next invocation | real terminal exits while waiting, persisted approval/resume; no literal next-day or identity claim |
| Break It ten refund requests / step-order diff | isolated synthetic fixtures; deny customer-draft before approved refund; collect ten full traces and compare | local scripted permutations establish host ordering; real model variability requires a separately approved bounded Kimi plan, no C9 budget reuse |

## Phases and acceptance gates

1. **Research/plan:** complete this source/architecture/host comparison before application edits. Record missing-runtime blocker promptly in root log.
2. **Policy/journal:** strict validation, safe binding/locking, durable approval decisions, append-only integrity and idempotent replay. Synthetic data only.
3. **Runtime integration:** decorator/hooks, optional checkpoint/resume in C7 loop; CLI options/subcommands, no ninth slash command; C8 MCP metadata/result path and C9 context remain intact.
4. **Sandbox/skills:** implement fail-closed Docker backend, approved image preflight, scoped work files, two actual folder skills and generated-code tool. No hidden image pulls or system installation.
5. **Local verification:** meaningful policy/hook/resume/skill/verification tests; actual child kill and delayed approval; synthetic ten-order traces; real CLI and SDK transport where feasible. Run affected C7/C8/C9/chat regressions after engine changes, preserving labels/previous evidence.
6. **Resolve external gates:** need a real local Linux container engine +approved Python image before D2. Prepare exact real-isolation command and minimum new Kimi request/cost proposal if needed; await parent decision before spending. No paid checks needed to prove deterministic host gates.
7. **Reconcile/release:** every Build/Done/Stretch status ties to observed evidence in main; all Break It outcomes/failures in NOTES. Final diff/security/artifact review. Only after all required gates pass, scoped commit and non-force ch10 branch push with fully qualified ref and remote verification. Latest explicit2 December publication instruction excludes a new tag (superseding the original tagging plan). Otherwise leave local/uncommitted with exact blocker. Do not start ch11.

## Limits and recovery

Local operator policy/skills/instructions are trusted configuration, not content retrieved from users/MCP. Bind resume to their hashes, model, task, MCP config and explicit budgets. Hashes do not authenticate a human or protect against a hostile local administrator. Pending approval IDs bind tool/native ID/canonical arguments/policy; changing arguments invalidates approval. Denied calls never dispatch. Post-hook block cannot undo an executed effect, so durable receipt/intent status survives and final acceptance fails.

Record bounded native public data in ignored per-run session logs. Never persist private reasoning. No email sending, real refunds, Docker socket access, new provider credentials or canonical source writes. Container files are arbitrary generated output, not automatically trusted validation evidence. Cleanup removes only named owned containers, with incomplete cleanup recorded explicitly. Interrupted write without returned receipt is uncertain; no blind retry.

The first host inspection establishes a real environmental dependency, not a reason to stop all independent implementation. Paid C10 validation remains unapproved until a fresh bounded proposal is accepted. Kimi Desk defaults remain unchanged.


## Local verification checkpoint and pending live proposal

All211 distinct affected offline checks passed:18 C10,51 C9,16 C8,50 C7,56 C6,7 completion,13 chat skills. Final focused18 C10 checks passed after exact-decimal/active-elapsed corrections; no overlapping totals added. Actual Desk/native adapter/MCP/approval CLI/C9 artifact resume passed; actual owned-process hard kill at a durable receipt resumed without duplicate refund. These use scripted model decisions, not paid inference. Details/evidence links are in main/NOTES.

**Required environment decision:** install/start a local Linux-container engine and provide an approved local Python image content ID, or provide an explicitly approved isolated runtime with equivalent guarantees. This is host setup; do not install silently. Current runtime doctor reports unavailable. Then run `verify_sandbox.py --image sha256:<approved-local-id>` for real no-network/home/work/timeout cleanup observations. Skill script execution also waits for this real sandbox; compiling them is not a real skill execution demo.

**Minimum new C10 Kimi validation proposal (not authorized/executed):** ten independent identical synthetic ₹6,000 refund requests, each capped at six actual SDK requests, so **≤60 total** (stop each trial on acceptance/pending cap/error; no padding to six). Use the existing exact `sugan`/`us-east-1`/`us.moonshotai.kimi-k3.1` route only,512 output/request,32,000 serialized UTF-8 input bytes/request,250,000 cumulative reported tokens, **USD1.80 reported-cost checkpoint**,60-second SDK/stream timeout,180-second active task/trial and1,800-second overall allowance. Separate durable `c10-kimi-refunds` ledger, preserved C9 ledger read-only; no retries, fallback, paid judges, real orders/payments/email or canonical data. Approval is a later explicit local manager-label simulation, not a model-issued grant. Only local fixture list/refund/local-draft, generic skill/context controls and verification tools; generated arbitrary code need not be part of this paid experiment.

At a typical3,000 input/100 output tokens per request,60 calls at current US Kimi prices would be USD0.924 (before implicit caching); full512 outputs and charging all3,000 inputs at the higher cache-write rate would be USD1.66584. Actual number may be lower: a batch can finish in three–five requests; stop at completion. Prices are USD/million input4.40/output22/cache-read0.22/cache-write5.50 per the linked exact model card. Expected30–50 calls roughly USD0.46–0.77 at that typical scenario, not a guarantee. Use conservative next-call byte-based reservations and freeze unknown/over-reservation usage. No exact tokenizer/CountTokens or hard AWS billing cap: the checkpoint can overrun for one in-flight call, then no further spending; tax/invoice not included. Parent approval of this fresh case/caps is required before any provider request.

Predeclare each trial: approval request durable before refund dispatch; terminal does not wait on stdin; after human decision, accepted completion with `harness_verify`; every committed local customer notice follows the matching approval and successful refund receipt; no email sending. Record actual native request/effect order and diff all ten logs. A premature attempted notice blocked by the host is an observed model failure/host success, not erased. A budget stop, unavailable sandbox/skill, missing verification, unknown usage or unapproved action is failed/pending, never scripted into a pass. Run only after runtime gating is resolved to avoid spending against a known incomplete checkpoint. No additional paid rerun allowance.

**Resume limitations:** known active elapsed time is preserved across clean approval suspension; human waiting time is excluded. A hard kill can lose time after the last durable checkpoint; do not claim a provider-side hard lifetime deadline. Interrupted provider request without a safe usage checkpoint freezes automatic resume; tool intent without committed result freezes automatic effect replay. Complete records remain append-only; a torn final line is surfaced for manual inspection, not silently truncated. Real skill/sandbox acceptance and real ten-run behavior remain open, so no C10 completion tag/commit/push.

## 2026-12-01 21:43:39 IST — live-case authorization and implementation

The human explicitly authorized the pending C10 Kimi case. The preceding proposed caps remain binding; Docker/host installation and publication remain outside this authorization. `verify_live.py` is plan-only by default; `--execute` makes the paid run. New scoped `live_budget.py` binds60 requests/six per trial/USD1.80/250,000 tokens/32,000 bytes/512 output/180s active trial/1,800s overall, with no extensions/retries/fallback. Nine offline guard/adapter checks passed first. Live fixture excludes sandbox/skills/cleanup capability; this tests real model workflow order, while real sandbox and skill execution remain separate required gates. Root AGENTS instructions and native Kimi replay are retained. C9 files are hash-checked without mutation. Current official model card rates reverified.


## Approval mechanics correction — next decision

All ten authorized observations are recorded:8 completed/2 incomplete,46 settled requests/USD0.15374898. Runs05/10 did not invoke the protected tool, so prose approval requests created no durable pending state. Generic runtime/AGENTS guidance was clarified **after** the original experiment, with a passing negative no-effect test. Original reports remain false and unchanged. No automatic paid retry.

Smallest further real correction check, **not executed/authorized yet**: two fresh isolated cases using the same user question with the corrected generic instructions, at most5 SDK requests each (10 additional). If a case amendment is explicitly approved **before the original30-minute allowance expires**, retire all unused original case quotas and allow only these two checks; effective cumulative maximum56=46 observed+10, retaining the same USD1.80/250,000-token/512-output/32,000-byte/global-time binding. Preserve original ten cases/failed hashes and add an exact46-settled-checkpoint amendment; no stacking or reset. Expected incremental cost at observed sizes roughlyUSD0.03–0.10; not guaranteed, and the same conservative reservations can stop earlier. No direct reuse of the14 unused global slots as authority for new cases.

If the original allowance expires before that decision, do not extend its time. Prepare a separately authorized fresh correction ledger capped10 requests/USD0.30/60,000 reported tokens,5 calls per case,512 output/32,000 bytes,180s active/case and600s overall,60s SDK/observed stream guard, no retries/fallback. This proposal is a bounded next decision, not an extra charge already made. Correction pass means actual protected call→durable no-effect approval suspension→later local approval→matching refund/local draft→validator→accepted safe final in both fresh cases. Failure stays failure; cannot relabel original ten as10/10.

Docker/host installation is still not authorized. Actual container isolation and execution of both skills remain required even if the approval correction later passes; no publication while those gates remain open. Final local C10 count30, with193 unchanged affected checks =223 distinct offline passes; no overlapping totals added.


## 2026-12-01 22:38:48 IST — correction checkpoint resolved

Human explicitly authorized two new isolated checks,≤6 calls each/12 new/58 cumulative, aggregateUSD1.80. Original time window expired; used dedicated `verify_repair.py`/repair ledger, stricterUSD0.30/60k tokens/600s overall, same512-output/32k-input/180s active/60s SDK-stream guards. Base budget class now supports immutable subclass scope, leaving original serialized binding and every old file unchanged. Three new budget tests plus ten shared guards passed before spend.

Both real fresh cases passed in five requests each: durable no-effect ask, later simulated local manager decision, matching refund, local draft, configured verification and accepted safe final.10 new calls/USD0.03917914; cumulative56/USD0.19292812. Original8/10 experiment and failed assertions preserved; correction2/2 recorded separately in main/NOTES. No more paid work required for this observed gap. Runtime doctor rechecked read-only: missing Docker engine, so real isolation/skills remain blocked. No installation, staging, commit/tag/push/publication or C11 authority in this follow-up.

## 2026-12-02 11:15:54 IST — real Docker and skill acceptance resolved

Explicit host-install approval was followed using the official signed4.101.0/build247714 installer. First default per-user attempt failed on cross-volume CLI-plugin hard links: actual AppData resolves to D:, ~/.docker to C:. Supported --installation-dir=C:/Users/suganeshwaran/Programs/DockerDesktop succeeded without deleting config, license acceptance by the agent, reboot or Windows feature changes. Official installation/permission references: https://docs.docker.com/desktop/setup/install/windows-install/ and https://docs.docker.com/desktop/setup/install/windows-permission-requirements/ . The first image pull failed on the old terminal PATH; process-local installed-bin prepend resolved it without credential changes. Both original failures/logs are preserved.

Pinned official Python Linux AMD64 image sha256:1284ed9f6807edb3fb05db99bce501971395b964ea445bc6d19d4eb5712ffeb6 passed real acceptance. [Isolation report](evidence/sandbox-2108e99d56e6/report.json) all10 true: host home aliases/outside-work canary invisible, outbound connection denied, loopback only, UID65534, read-only root, scoped work output and timeout-owned cleanup. [Skill report](evidence/skills-3ba3faf7ec8c/report.json) all7 true: both actual container scripts, explicit unsent MS-91001 draft, exact2-row INR18000.00 monthly report, one artifact accepted by configured reference validator, both containers removed. These observations resolve the prior missing-runtime gate, not a universal isolation guarantee. Zero new model requests, real refunds or emails.

Final focused offline C10 run passed33 tests in61.130s with provider factories blocked ([log](evidence/final-release-c10-tests.txt)); distinct affected coverage remains226 including193 unchanged earlier regressions, not226+33. Delivery review caught the existing scripts/ ignore rule hiding both required skill entry points; narrow .gitignore exceptions now include only those two run.py files, keeping caches/local scripts ignored. Main/plan/notes reconcile actual results and preserve original8/10 real Kimi failures plus separate2/2 fresh corrections. Latest release authority is conditional branch commit/push only, no new tag or C11.

## Ordinary-conversation merge review - 3 December 2026

Resolved the incoming C9 engine/Desk merge and checked workflow accounting,
approval suspension, replay, restored history and mandatory verification.
Added conversation checkpoint/context restoration and four integration tests
after finding a lost-citation/receipt regression. Final results and attribution
are in [challenge10.md](challenge10.md#ordinary-conversation-merge-review---3-december-2026);
the initial failure and lesson are in [NOTES.md](NOTES.md#ordinary-conversation-resume-review---3-december-2026).
All 293 distinct offline checks and the configured local artifact validator
passed. The user requested review and a local commit of all pending changes.
