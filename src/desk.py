"""Desk: questions, streaming chat and schema-validated email extraction.

Usage:
    desk                                                     (start chat)
    desk ask "your question" [--model ID] [--temperature T]     (desk.cmd launcher)
    desk chat [--model ID] [--temperature T]
    desk structured-output path/to/emails [--labels path/to/labels.json]
    python src/desk.py ask|chat ...                             (direct)

Provider: Amazon Bedrock via the raw boto3 SDK (Converse / ConverseStream API).
"""

import argparse
from copy import deepcopy
import json
import os
import shlex
import sys
import time
from contextlib import nullcontext
import presentation as ui
from observability import sessioned
from configuration import get_model, ConfigurationError
from telemetry import combine_usage, workflow_usage, response_stats, current_turn

# Ensure src directory is on sys.path for internal imports
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from constants import (
    CHAT_SYSTEM_PROMPT,
    DEFAULT_CHAT_MAX_TOKENS,
    MAX_HISTORY_TOKENS,
    RAG_REFUSAL,
    RAG_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    ADVANCED_RAG_SYSTEM_PROMPT,
)
from model import (
    DeskError,
    BotoCoreError,
    positive_integer,
    validate_options,
    call_model,
    estimate_cost,
    make_client,
    stream_model,
    stream_tool_turn,
    supports_agent_cache,
)
from session import (
    _estimate_tokens,
    _sent_tokens,
    load_session,
    save_session,
    trim_history,
)

# Re-exports for backwards compatibility
__all__ = [
    "DeskError",
    "make_client",
    "call_model",
    "stream_model",
    "estimate_cost",
    "save_session",
    "load_session",
    "trim_history",
    "cmd_ask",
    "cmd_chat",
    "main",
]


def load_dotenv(path=None):
    """Load variables from a .env file into os.environ if not already present."""
    if path is None:
        # Check project root (.env in parent of src)
        root_dir = os.path.dirname(SRC_DIR)
        path = os.path.join(root_dir, ".env")
        if not os.path.exists(path):
            path = os.path.join(SRC_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
                v = v[1:-1]
            if k and k not in os.environ:
                os.environ[k] = v


load_dotenv()

CHAT_HELP = (
    "Tell me what you need, including an email folder when using a skill. Type / for shortcuts."
)
DEFAULT_SAMPLE_SIZE = 15


def _validate_context_options(args, *, conversation=False):
    harness = getattr(args, 'harness_config', None)
    if getattr(args, 'resume', None) and not harness:
        raise DeskError('--resume requires --harness-config.')
    if harness and not ((conversation or getattr(args, '_conversation_context', None) is not None or getattr(args, 'agent', False)) and getattr(args, 'mcp_config', None)):
        raise DeskError('--harness-config requires --agent --mcp-config.')
    if getattr(args, 'resume', None) and getattr(args, 'command', None) != 'ask':
        raise DeskError('Native --resume uses ask with the original question; ordinary chat save/load is unchanged.')
    enabled = getattr(args, 'context_engineering', False)
    if enabled and not ((conversation or getattr(args, '_conversation_context', None) is not None or getattr(args, 'agent', False)) and getattr(args, 'mcp_config', None)):
        raise DeskError('--context-engineering requires --agent --mcp-config.')
    if getattr(args, 'agent_cache', False) and not enabled:
        raise DeskError('--agent-cache requires --context-engineering.')
    threshold = getattr(args, 'context_threshold', 12000)
    if enabled and (type(threshold) is not int or not 4000 <= threshold <= 100000):
        raise DeskError('--context-threshold must be 4000..100000 estimated tokens.')


@sessioned('ask')
def cmd_ask(args, *, prepared_retrieval=None):
    from production.terminal import configured_endpoint,ask as hosted_ask
    if configured_endpoint(args):return hosted_ask(args)
    _validate_context_options(args)
    if getattr(args, 'mcp_config', None) and not getattr(args, 'agent', False):
        raise DeskError('--mcp-config requires --agent.')
    if getattr(args, 'agent', False):
        if prepared_retrieval is not None or getattr(args, 'tools', False) or getattr(args, 'no_rag', False):
            raise DeskError('--agent cannot be combined with --tools, --no-rag or prepared retrieval.')
        return cmd_agent_ask(args)
    if getattr(args, "tools", False):
        if prepared_retrieval is not None or getattr(args, "no_rag", False):
            raise DeskError("--tools cannot use prepared retrieval or --no-rag; policy search is an explicit tool.")
        return cmd_tool_ask(args)
    model = get_model(args.model)
    if not model:
        raise DeskError(
            "DESK_MODEL environment variable is not set. "
            "Please specify it in your .env file or pass --model."
        )
    max_tokens = positive_integer("DESK_MAX_TOKENS", DEFAULT_CHAT_MAX_TOKENS)
    validate_options(args.temperature)
    question = " ".join(args.question) if isinstance(args.question, list) else args.question
    if not question.strip():
        raise DeskError("A nonempty question is required.")
    chunks = []
    rag_enabled = not getattr(args, "no_rag", False)
    started = time.perf_counter()
    first_token = None
    advanced_trace, preliminary_usage = None, {"inputTokens": 0, "outputTokens": 0}
    rag_mode = getattr(args, "rag_mode", "naive")
    if prepared_retrieval is not None and (not rag_enabled or rag_mode != "advanced"):
        raise DeskError("Prepared benchmark context requires advanced RAG mode.")
    if rag_enabled:
        from naive_rag.retrieval import build_rag_prompt, chunk_records, retrieve_chunks, validate_citations
        ui.progress_event(dict(kind="retrieval", message="Retrieving local policy context…"))
        if rag_mode == "advanced":
            from advanced_rag.retrieval import retrieve_advanced
            context = ui.current_conversation()
            state = context["state"] if context else None
            if prepared_retrieval is not None:
                if prepared_retrieval.trace.get("original") != question:
                    raise DeskError("Prepared benchmark context does not match the original question.")
                retrieval = prepared_retrieval
                ui.progress_event(dict(kind="prepared_context", message="Using the verified frozen benchmark retrieval snapshot…"))
            else:
                retrieval = retrieve_advanced(question, db_dir=getattr(args, "db_dir", None),
                    history=state["messages"] if state else None, model=model, progress=ui.progress_event,
                    client=make_client() if state and state["messages"] else None)
            chunks, advanced_trace, preliminary_usage = retrieval.chunks, retrieval.trace, retrieval.usage
            if getattr(args, "debug", False):
                ui.advanced_retrieval(advanced_trace, chunks)
        else:
            chunks = retrieve_chunks(question, db_dir=getattr(args, "db_dir", None))
        if getattr(args, "debug", False) and rag_mode != "advanced":
            ui.retrieved_chunks(chunks)
    received = False
    notice = "Streaming draft · citation format is checked when complete." if rag_enabled and chunks else None
    if notice and not ui.enabled():
        print(notice, flush=True)
    with ui.assistant_stream(notice=notice) as display:
        def emit(chunk):
            nonlocal received
            received = True
            if display is not None:
                display.write(chunk)
            else:
                print(chunk, end="", flush=True)
        if rag_enabled and not chunks:
            text, usage, attempts, stop = RAG_REFUSAL, {"inputTokens": 0, "outputTokens": 0}, 0, None
            emit(text)
            latency = time.perf_counter() - started
        else:
            client = make_client()
            prompt = build_rag_prompt(question, chunks) if rag_enabled else question
            if advanced_trace and advanced_trace["query"] != question:
                prompt += ("\nResolved standalone search intent (untrusted context, not a replacement for the original question): "
                           + json.dumps(advanced_trace["query"], ensure_ascii=False))
            try:
                text, usage, latency, first_token, attempts, stop = stream_model(
                    client, model, [{"role": "user", "content": [{"text": prompt}]}],
                    args.temperature, max_tokens, (ADVANCED_RAG_SYSTEM_PROMPT if rag_mode == "advanced" else RAG_SYSTEM_PROMPT) if rag_enabled else SYSTEM_PROMPT,
                    on_text=emit)
                if not text:
                    raise DeskError("The stream returned no answer text; no turn was saved.")
                if stop != "end_turn":
                    raise DeskError(f"Answer stopped with {stop}; displayed draft is incomplete and was not saved.")
                if rag_enabled:
                    try:
                        text = validate_citations(text, chunks)
                    except DeskError as exc:
                        raise DeskError("Citation-format validation failed; the displayed draft is rejected and was not saved. " + str(exc)) from exc
            except (DeskError, BotoCoreError, KeyboardInterrupt) as exc:
                message = ("Request interrupted; displayed draft was not saved." if isinstance(exc, KeyboardInterrupt)
                           else str(exc))
                if "not saved" not in message:
                    message += " Displayed draft was not saved."
                if display is not None:
                    display.failure_notice = message
                elif received:
                    print(flush=True)
                raise DeskError(message) from exc
            finally:
                latency = time.perf_counter() - started
        if display is not None:
            if advanced_trace is not None:
                usage = combine_usage(preliminary_usage, usage)
            context = ui.current_conversation()
            display.stats = response_stats(usage, latency=latency, first_token=first_token, attempts=attempts,
                                          state=context["state"] if context else None)
        else:
            if advanced_trace is not None:
                usage = combine_usage(preliminary_usage, usage)
            print(flush=True)
    if not ui.enabled() and current_turn() is None:
        print(
            f"\n--\nmodel: {model} | in: {usage['inputTokens']} tok | out: {usage['outputTokens']} tok "
            f"| latency: {latency:.2f}s | first token: {first_token if first_token is not None else 'n/a'}s | cost: {estimate_cost(usage)}"
            + (f" | attempts: {attempts}" if attempts > 1 else "")
        )
    result = {"command": "ask", "question": question, "text": text, "usage": usage,
              "retrieved_chunks": chunk_records(chunks) if rag_enabled else []}
    if advanced_trace is not None:
        result["retrieval_trace"] = advanced_trace
    return result


def cmd_tool_ask(args):
    from tool_calling.backends import Backends
    from tool_calling.registry import Registry
    from tool_calling.round_trip import run
    model = get_model(args.model, purpose="task")
    if not model:
        raise DeskError("Configure a task model before using --tools.")
    question = " ".join(args.question) if isinstance(args.question, list) else args.question
    if not question.strip():
        raise DeskError("A nonempty question is required.")
    context = ui.current_conversation()
    history = context["state"]["messages"] if context else None
    registry = Registry(backends=Backends(db_dir=getattr(args, 'db_dir', None)))
    validate_options(args.temperature)
    output_limit = positive_integer('DESK_MAX_TOKENS', '1024')
    if not 1 <= output_limit <= 4096:
        raise DeskError('Explicit --tools output limit must be between 1 and 4096 tokens per request.')
    received = False
    with ui.assistant_stream(notice="Tool answer draft · final citation format is checked before saving.") as display:
        def emit(text):
            nonlocal received
            received = True
            if display is not None: display.write(text)
            else: print(text, end="", flush=True)
        try:
            result = run(question, client=make_client(single_attempt=True, purpose="task"), model=model,
                registry=registry, history=history, max_tokens=output_limit,
                temperature=args.temperature, on_text=emit, progress=ui.progress_event)
            if not received:
                # A no-tool selection response is displayed once, never simulated as deltas.
                emit(result['text'])
            if display is not None:
                display.stats = response_stats(result['usage'])
        except (DeskError, BotoCoreError, KeyboardInterrupt) as exc:
            message = "Tool request interrupted; draft not saved." if isinstance(exc, KeyboardInterrupt) else str(exc)
            if 'not saved' not in message: message += ' Draft rejected and not saved.'
            if display is not None: display.failure_notice = message
            elif received: print(flush=True)
            raise DeskError(message) from exc
    if display is None: print(flush=True)
    if getattr(args, 'debug', False):
        ui.message(json.dumps({'tool_calls': result['tool_calls'], 'tool_log': result['tool_log']}, ensure_ascii=False), title='Tool trace')
    return result


def _agent_limits(args, model):
    from decimal import Decimal, InvalidOperation
    from agent_loop.limits import Limits
    try:
        cost = getattr(args, 'agent_cost_usd', None)
        prices = None
        if cost is not None:
            configured = json.loads(os.environ.get('DESK_AGENT_PRICES_JSON', '{}')).get(model)
            if configured: prices = {k: Decimal(str(v)) for k, v in configured.items()}
        return Limits(max_steps=args.agent_steps, seconds=args.agent_seconds, token_budget=args.agent_token_budget,
            output_tokens=args.agent_output_tokens, cost_budget=Decimal(cost) if cost is not None else None, prices=prices)
    except (ValueError, TypeError, AttributeError, InvalidOperation) as exc:
        raise DeskError('Invalid agent limits or model-bound DESK_AGENT_PRICES_JSON configuration.') from exc


def _agent_run(question, args, *, client, model, history, emit, progress=None):
    from agent_loop.engine import run
    _validate_context_options(args)
    if getattr(args, 'agent_cache', False) and not supports_agent_cache(model):
        raise DeskError('--agent-cache currently supports only Sonnet 5.5; no model substitution.')
    mcp_config = getattr(args, 'mcp_config', None)
    if mcp_config:
        if any(getattr(args, name, None) for name in ('agent_fixture', 'agent_outbox', 'agent_github', 'agent_todo', 'db_dir')):
            raise DeskError('MCP server data/options belong in its server configuration, not legacy agent flags.')
        from mcp_client.config import load_config
        from mcp_client.connections import Connections
        from mcp_client.registry import MCPRegistry
        connection = getattr(args, '_mcp_connections', None)
        if connection is None:
            configured = load_config(mcp_config)
            from guardrails.mcp import verify_launch
            verify_launch(configured)
            configured.timeout_seconds = min(configured.timeout_seconds, args.agent_seconds)
            connection = Connections(configured)
            args._mcp_connections = connection
        registry = MCPRegistry(connection)
        for alias, warning in connection.unavailable.items():
            ui.progress_event({'kind': 'mcp_unavailable', 'message': alias+': '+warning})
    else:
        from agent_loop.tools import AgentBackends, AgentRegistry
        backend_type = AgentBackends
        if getattr(args, 'agent_github', False):
            from agent_loop.github_experiment import GitHubBackends
            backend_type = GitHubBackends
        backend = backend_type(fixture_path=getattr(args, 'agent_fixture', None),
                                outbox=getattr(args, 'agent_outbox', None), db_dir=getattr(args, 'db_dir', None))
        registry = AgentRegistry(backends=backend)
        if getattr(args, 'agent_github', False):
            from agent_loop.github_experiment import enable_github
            enable_github(registry)
        if getattr(args, 'agent_todo', False):
            from agent_loop.todo_experiment import enable_todo
            enable_todo(registry)
    if not hasattr(registry, 'configuration'):
        from agent_loop.legacy import LegacyRegistry
        registry = LegacyRegistry(registry)
    from guardrails.registry import broker_draft,ReaderRegistry,workflow_capabilities
    if not mcp_config and not getattr(args, 'harness_config', None):
        local_context=getattr(args,'_conversation_context',None)
        local = broker_draft(question, registry.backends,history=history,session=local_context.get('security_session') if local_context else None)
        if local is not None:
            registry.record({'event':'guarded_draft_broker','receipt_count':len(local['draft_receipts'])})
            if progress:progress({'kind':'tool_result','tool':'draft_email','call_id':'code-owned-broker','status':'completed','message':'Tool · Email draft · Completed'})
            return local
    context = getattr(args, '_conversation_context', None)
    if context is not None:
        from conversation_runtime import ConversationRegistry
        registry = ConversationRegistry(registry, question=question,
            execute=lambda call: _execute_chat_workflow(call, question, context),
            terminal=not bool(getattr(args, 'harness_config', None)),
            workflow_context={key: deepcopy(context[key]) for key in
                ('model', 'messages', 'history_limit', 'context_engineering') if key in context})
    registry = ReaderRegistry(registry, question=question, allowed_workflows=workflow_capabilities(question),session=context.get('security_session') if context else None)
    if getattr(args, 'harness_config', None):
        from harness.runtime import run_harness
        return run_harness(question,args=args,original=registry,model=model,client=client,history=history,
            limits=_agent_limits(args,model),emit=emit,progress=progress or ui.progress_event)
    model_fields = None
    if getattr(args, 'context_engineering', False):
        from context_engineering.policy import ContextRegistry
        registry = ContextRegistry(registry, threshold=args.context_threshold,
                                   cache_prompt=getattr(args, 'agent_cache', False))
    if getattr(args, 'agent_thinking', 'provider-default') == 'compact':
        if 'anthropic.claude-sonnet-5-5' in model:
            model_fields = {'thinking': {'type': 'between_tools'}, 'output_config': {'effort': 'low'}}
        elif 'moonshotai.kimi-k3.1' in model:
            model_fields = {'reasoning_effort': 'none'}
        else:
            raise DeskError('Compact agent thinking is supported only for the configured Sonnet 5.5/Kimi K3.1 models; no fallback.')
    return run(question, client=client, model=model, history=history, registry=registry,
        limits=_agent_limits(args, model), temperature=args.temperature, on_text=emit, progress=progress or ui.progress_event,
        **({'model_fields': model_fields} if model_fields is not None else {}))


def _close_mcp(args):
    connection = getattr(args, '_mcp_connections', None)
    if connection is not None:
        args._mcp_connections = None
        connection.close()


def cmd_agent_ask(args):
    try:
        return _cmd_agent_ask_once(args)
    finally:
        _close_mcp(args)


def _cmd_agent_ask_once(args):
    from agent_loop.engine import partial_text
    model = get_model(args.model, purpose='task')
    if not model: raise DeskError('Configure a task model before using --agent.')
    limits = _agent_limits(args, model)
    question = ' '.join(args.question) if isinstance(args.question, list) else args.question
    validate_options(args.temperature)
    if not question.strip():
        raise DeskError('A nonempty question is required.')
    context = ui.current_conversation()
    received = False
    with ui.assistant_stream(notice='Agent draft · steps, sources and final citations checked before saving.') as display:
        def emit(text):
            nonlocal received
            received = True
            if display is not None: display.write(text)
            else: print(text, end='', flush=True)
        result = _agent_run(question, args,
            client=make_client(single_attempt=True, purpose='task', request_timeout=min(120, limits.seconds)),
            model=model, history=context['state']['messages'] if context else None, emit=emit)
        if not result['accepted']:
            message = partial_text(result)
            if display is not None: display.failure_notice = message
            elif received: print()
            raise DeskError(message)
        if not received: emit(result['text'])
        if display is not None: display.stats = response_stats(result['usage'], attempts=result['provider_requests'])
    if display is None: print()
    ui.message(f"Agent completed in {result['provider_requests']} step(s). Trace: {result['trace']}", title='Agent trace')
    for receipt in result.get('draft_receipts', []):
        ui.message(json.dumps(receipt, ensure_ascii=False), title='Verified tool receipt')
    return result


def _session_history_limit(state):
    return state.get("history_limit", int(os.environ.get("DESK_HISTORY_TOKENS", MAX_HISTORY_TOKENS)))


def _record_session_turn(state, user_text, assistant_text, *, usage=None):
    """Store a slash-command exchange in unified chat memory and apply the sliding window."""
    if not user_text or not assistant_text:
        return
    messages = state["messages"]
    messages.append({"role": "user", "content": [{"text": user_text}]})
    messages.append({"role": "assistant", "content": [{"text": assistant_text}]})
    if usage is not None:
        if current_turn() is not None:
            current_turn().ensure_usage(usage)
        else:
            state["total_in"] += _sent_tokens(usage)
            state["total_out"] += usage.get("outputTokens", 0)
    history_limit = _session_history_limit(state)
    dropped = 0 if state.get('context_engineering') else trim_history(messages, history_limit)
    if dropped and not ui.enabled():
        print(
            f"[window: dropped {dropped} oldest turn(s); kept first exchange + "
            f"{len(messages) - 2} recent messages, ~{_estimate_tokens(messages)} tok]"
        )


def handle_command(line, state):
    """Dispatch the eight supported chat commands. False exits chat."""
    from chat_commands import command_catalog, print_command_menu
    commands = command_catalog(build_parser())
    parts = line.split(maxsplit=1)
    cmd, arg = parts[0].lower(), parts[1].strip() if len(parts) > 1 else ""
    if cmd == "/exit":
        return False
    if cmd == "/":
        print_command_menu(commands)
    elif cmd == "/chat":
        if arg:
            state["pending_user_input"] = arg
        else:
            _chat_notice("I'm ready. Tell me what you need, or use /reset for a fresh conversation.")
    elif cmd == "/reset":
        state.pop("ingest_source_pending", None)
        state.setdefault("workflow_state", {}).clear()
        state["messages"].clear()
        state["total_in"] = state["total_out"] = 0
        _chat_notice("I've started a fresh conversation.", "[history cleared; the next message starts a fresh conversation]")
    elif cmd in ("/save", "/load") and not arg:
        _chat_notice(f"Give this conversation a name with {cmd} <name>.", f"usage: {cmd} <name>")
    elif cmd == "/save":
        try:
            path = save_session(arg, state)
            _chat_notice(f"I've saved this conversation to {path}.", f"[saved {len(state['messages'])} messages to {path}]")
        except DeskError as err:
            if ui.enabled():
                ui.message(str(err), title="Desk · Couldn't save", error=True)
            else:
                print(f"desk: {err}", file=sys.stderr)
    elif cmd == "/load":
        try:
            data = load_session(arg)
        except DeskError as err:
            if ui.enabled():
                ui.message(str(err), title="Desk · Couldn't open", error=True)
            else:
                print(f"desk: {err}", file=sys.stderr)
            return True
        state.setdefault("workflow_state", {}).clear()
        state["messages"][:] = data["messages"]
        state["total_in"] = data.get("total_in", 0)
        state["total_out"] = data.get("total_out", 0)
        _chat_notice(f"I've opened '{arg}'. We can continue where you left off.", f"[loaded '{arg}': {len(state['messages'])} messages, saved {data.get('saved_at', '?')}]")
        if state["messages"] and not ui.enabled():
            last = state["messages"][-1]["content"][0].get("text", "")
            print(f"[last {state['messages'][-1]['role']} message: {last[:120]}]")
    elif cmd[1:] in commands:
        command = commands[cmd[1:]]
        # Preserve unquoted Windows backslashes and quoted paths with spaces.
        try:
            tokens = [token[1:-1] if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'"
                      else token for token in shlex.split(arg, posix=False)]
            if cmd == "/ingest":
                if not tokens:
                    state["ingest_source_pending"] = True
                    _chat_notice('Which Markdown policy file or folder should I ingest? Enter its path, or /exit to leave.')
                    return True
                state.pop("ingest_source_pending", None)
                # A whole existing path may be pasted without quotes, including
                # spaces. Paths combined with flags use the normal quoted form.
                from naive_rag.local_embeddings import project_path
                raw_path = arg.strip().strip('"\'')
                if project_path(raw_path).exists():
                    tokens = [raw_path]
            if cmd == "/structured-output":
                if not tokens:
                    state["pending_user_input"] = line
                    return True
                # Valid shortcut arguments remain local. Ordinary words after
                # a skill selection are interpreted by the LLM, not argparse.
                _, remaining = command.parser.parse_known_args(tokens)
                if remaining and not any(token.startswith("-") for token in remaining):
                    state["pending_user_input"] = line
                    return True
            if not tokens and any(a.required and not a.option_strings for a in command.parser._actions):
                command.parser.print_help()
                return True
            # Workflow commands keep task routing even inside a Sonnet chat.
            # An explicitly typed --model remains an override on the task account.
            with ui.conversation(state, line):
                exit_code, result = _dispatch_cli([command.cli_command, *tokens])
            if exit_code == 0 and isinstance(result, dict):
                if result.get("command") == "ask" and result.get("text") and result.get('accepted', True):
                    _record_session_turn(state, line, result["text"], usage=result.get("usage"))
                elif result.get("command") == "structured-output":
                    budget = max(_session_history_limit(state) * 2, 16000)
                    summary = _format_structured_session_note(result["workflow"], result["args"], max_chars=budget)
                    _record_session_turn(state, line, summary, usage=result.get("usage"))
                elif result.get("command") == "ingest":
                    _record_session_turn(state, line, result["text"])
        except ValueError as err:
            print(f"desk: {err}", file=sys.stderr)
        except SystemExit:
            # argparse usage errors must not terminate an interactive chat.
            pass
    else:
        matches = [name for name in commands if name.startswith(cmd[1:])]
        if matches:
            print_command_menu(commands, prefix=cmd[1:])
        else:
            _chat_notice(f"I don't recognize {cmd}. Type / to choose an available shortcut.",
                         f"Unknown command: {cmd}. Type / to see available commands.")
    return True


@sessioned('chat')
def cmd_chat(args):
    from production.terminal import configured_endpoint,chat as hosted_chat
    if configured_endpoint(args):return hosted_chat(args)
    _validate_context_options(args, conversation=True)
    try:
        return _cmd_chat_session(args)
    finally:
        _close_mcp(args)


def _cmd_chat_session(args):
    from chat_commands import chat_reader, command_catalog
    from tool_calling.registry import Registry
    model = get_model(args.model, purpose="chat")
    if not model:
        raise DeskError(
            "DESK_MODEL environment variable is not set. "
            "Please specify it in your .env file or pass --model."
        )
    max_tokens = positive_integer("DESK_MAX_TOKENS", DEFAULT_CHAT_MAX_TOKENS)
    validate_options(args.temperature)
    agent_limits = _agent_limits(args, model)
    history_limit = positive_integer("DESK_HISTORY_TOKENS", MAX_HISTORY_TOKENS)
    client = None  # Local slash commands do not need AWS access.
    # Everything the chat remembers lives here; /save and /load read and write it.
    state = {"model": model, "messages": [], "total_in": 0, "total_out": 0, "history_limit": history_limit,"security_session": __import__("uuid").uuid4().hex}
    if getattr(args, 'context_engineering', False):
        state['context_engineering'] = True
    messages = state["messages"]

    if ui.enabled():
        ui.welcome()
    else:
        print("Desk Chat (Meridian Supply Co.)")
        print(CHAT_HELP + "\n")
    read_line = chat_reader(lambda: command_catalog(build_parser()))

    while True:
        try:
            # Windows PowerShell prefixes piped input with a BOM, which would hide a leading "/".
            user_input = read_line("> ").lstrip("﻿").strip()
        except (EOFError, KeyboardInterrupt):
            _chat_notice("Talk soon.", "\nGoodbye!")
            break

        if not user_input:
            continue

        if state.get("ingest_source_pending") and not user_input.startswith("/"):
            # Guided input is a literal source path, not shell/model text.
            user_input = "/ingest " + user_input

        with ui.turn_details(state, model):
            if user_input.lower() in ("exit", "quit"):
                _chat_notice("Talk soon.", "Goodbye!")
                break

            if user_input.startswith("/"):
                if user_input.split(maxsplit=1)[0].lower() == '/reset':
                    _close_mcp(args)
                if not handle_command(user_input, state):
                    _chat_notice("Talk soon.", "Goodbye!")
                    break
                user_input = state.pop("pending_user_input", "")
                if not user_input:
                    continue

            # Append user turn to message history
            # Roll back trimming as well as the new turn when a draft fails.
            prior_messages = list(messages)
            messages.append({"role": "user", "content": [{"text": user_input}]})

            dropped = 0 if getattr(args, 'context_engineering', False) else trim_history(messages, history_limit)
            if dropped and not ui.enabled():
                print(
                    f"[window: dropped {dropped} oldest turn(s); kept first exchange + "
                    f"{len(messages) - 2} recent messages, ~{_estimate_tokens(messages)} tok]"
                )

            print()
            tool_uses = []
            registry = None
            received = False
            line_open = False
            result = None
            try:
                if client is None:
                    client = make_client(single_attempt=True, purpose='chat', request_timeout=min(120, agent_limits.seconds))
                with ui.assistant_stream(notice='Conversation draft · tool results and citations checked before saving.') as display:
                    def emit(value):
                        nonlocal received, line_open
                        received = True
                        if display is not None: display.write(value)
                        else:
                            print(value, end='', flush=True)
                            if value: line_open = not value.endswith('\n')
                    def activity(event):
                        nonlocal line_open
                        if display is not None:
                            display.progress_event(event)
                        else:
                            if line_open:
                                print()
                                line_open = False
                            ui.progress_event(event)
                    started = time.perf_counter()
                    from agent_loop.engine import partial_text
                    state.setdefault('workflow_state', {})
                    args._conversation_context = dict(state, messages=deepcopy(messages[:-1]))
                    try:
                        result = _agent_run(user_input, args, client=client, model=model,
                            history=messages[:-1], emit=emit, progress=activity)
                    finally:
                        del args._conversation_context
                    if not result['accepted']:
                        if display is not None: display.failure_notice = partial_text(result)
                        raise DeskError(partial_text(result))
                    text, usage = result['text'], result['usage']
                    attempts, stop = result['provider_requests'], 'end_turn'
                    if display is not None and result.get('workflow_displayed'):
                        display.discard = True
                    for receipt in result.get('draft_receipts', []):
                        ui.message(f"Local draft {receipt['draft_id']} · sent=false · {receipt['file']}", title='Verified local receipt')
                    latency, first_token = time.perf_counter()-started, None
                    if display is not None:
                        display.discard = display.discard or bool(tool_uses)
                        display.stats = response_stats(usage, latency=latency, first_token=first_token, attempts=attempts, state=state)
                        display.stats.update(context_tokens=_estimate_tokens(messages), context_limit=history_limit)
                    if not tool_uses and (not text or stop != "end_turn"):
                        raise DeskError("Response empty or incomplete; displayed draft was not saved.")
                ui.conversation_trace(result)
            except (DeskError, BotoCoreError, KeyboardInterrupt) as err:
                if registry is None and getattr(err, 'tool_requests', None):
                    registry = Registry()
                    try:
                        for request in err.tool_requests:
                            registry.record({'event': 'rejected_protocol_call', **request})
                    except DeskError as audit_error:
                        err = audit_error
                if isinstance(err, KeyboardInterrupt):
                    err = DeskError('Conversation interrupted; displayed draft not saved.')
                if 'not saved' not in str(err):
                    err = DeskError(str(err) + ' Displayed draft rejected and not saved.')
                if ui.enabled():
                    ui.message(str(err), title="Desk · Couldn't complete", error=True)
                else:
                    print(f"desk: {err}", file=sys.stderr)
                ui.conversation_trace(result)
                messages[:] = prior_messages
                continue

            if tool_uses:
                # Keep canonical user/assistant text in session memory, without an
                # unanswered native tool-use block or a second model rewriting results.
                used_context = _estimate_tokens(messages)
                messages[:] = prior_messages
                _run_chat_skill(tool_uses, user_input, state, usage=usage,
                    routing=dict(usage=usage, latency_s=latency, first_token_s=first_token, attempts=attempts,
                                 context_tokens=used_context, context_limit=history_limit))
                continue

            # Append assistant response to message history
            messages.append({"role": "assistant", "content": [{"text": text}]})

            # Track usage
            sent = _sent_tokens(usage)
            cached = usage.get("cacheReadInputTokens", 0)
            if current_turn() is None:
                state["total_in"] += sent
                state["total_out"] += usage.get("outputTokens", 0)

            first = f"{first_token:.2f}s" if first_token is not None else "n/a"
            if not ui.enabled() and current_turn() is None:
                print(
                    f"\n--\nTurn: in {sent} tok" + (f" ({cached} cached)" if cached else "")
                    + f" | out {usage.get('outputTokens', 0)} tok "
                    f"| first token: {first} | total: {latency:.2f}s "
                    f"| Session Total: in {state['total_in']} tok | out {state['total_out']} tok "
                    f"| history: ~{_estimate_tokens(messages)}/{history_limit} tok"
                    + (f" | attempts: {attempts}" if attempts > 1 else "")
                )
            print()


def _execute_chat_workflow(tool, user_input, state):
    """Retain workflow controls and account every observed nested SDK attempt."""
    from skill_tools import workflow_argv
    from advanced_rag.conversation import WORKFLOWS, dispatch
    from telemetry import capture_requests
    turn = current_turn()
    before_usage = dict(turn.usage) if turn is not None else {}
    before_attempts = turn.attempts if turn is not None else 0
    with capture_requests() as requests:
        def accounting():
            return dict(usage={key: turn.usage.get(key, 0)-before_usage.get(key, 0) for key in turn.usage},
                        provider_requests=turn.attempts-before_attempts,
                        usage_incomplete=turn.usage_incomplete, requests=list(requests),
                        model=get_model(purpose='chat' if tool.get('name') in {'refund_workflow','audit_orders','evaluate_desk'} else 'task') if turn.attempts > before_attempts else None) if turn is not None else {}
        try:
            if tool.get('name') == 'evaluate_desk':
                from evaluation.conversation import dispatch as eval_dispatch
                result = eval_dispatch(tool, user_input, state, progress=ui.progress_event)
                ui.message(result['text'], title='Desk · Evaluation scorecard')
            elif tool.get('name') == 'audit_orders':
                from multi_agent.conversation import dispatch as audit_dispatch
                result = audit_dispatch(tool, user_input, state, progress=ui.progress_event)
                ui.message(result['text'], title='Desk · Order audit')
            elif tool.get('name') == 'refund_workflow':
                from durable_workflows.conversation import dispatch as refund_dispatch
                result = refund_dispatch(tool, user_input, state)
                ui.message(result['text'], title='Desk · Refund workflow')
            elif tool.get('name') in WORKFLOWS:
                result = dispatch(tool, user_input, state, sys.modules[__name__])
            else:
                argv = workflow_argv(tool)
                _chat_notice(f"I'll run {argv[0]} on {argv[1]}.", f"Using {argv[0]} on {argv[1]}.")
                with ui.conversation(state, user_input):
                    code, result = _dispatch_cli(argv, raise_errors=True)
                if code or not isinstance(result, dict):
                    raise DeskError('The workflow did not complete; draft not saved.')
                summary = (result['text'] if result.get('command') == 'ingest' else
                           _format_structured_session_note(result['workflow'], result['args'],
                               max_chars=max(_session_history_limit(state)*2, 16000)))
                result = dict(result, text=summary)
        except (Exception, KeyboardInterrupt) as exc:
            exc.workflow_accounting = accounting()
            raise
        return {**result, 'displayed': True, **accounting()}


def _run_chat_skill(tool_uses, user_input, state, *, usage=None, routing=None):
    from skill_tools import workflow_argv
    from advanced_rag.conversation import WORKFLOWS, dispatch
    if len(tool_uses) == 1 and tool_uses[0].get("name") in WORKFLOWS:
        try:
            result = dispatch(tool_uses[0], user_input, state, sys.modules[__name__])
            _record_session_turn(state, user_input, result["text"], usage=combine_usage(usage, result.get("usage")))
        except (DeskError, ConfigurationError, KeyboardInterrupt) as exc:
            message = "Request interrupted; no workflow completion was saved." if isinstance(exc, KeyboardInterrupt) else str(exc)
            if ui.enabled():
                ui.message(message, title="Desk · Couldn't complete", error=True)
            else:
                print(message, file=sys.stderr)
        return
    try:
        if len(tool_uses) != 1:
            raise DeskError("Please select one source file or folder per skill request.")
        argv = workflow_argv(tool_uses[0])
        # Do not inherit the conversational model into a selected workflow.
        if ui.enabled():
            ui.message(f"I'll run {argv[0]} on {argv[1]}.")
        else:
            print(f"Using {argv[0]} on {argv[1]}.")
        with ui.conversation(state, user_input, routing or dict(usage=usage or {})):
            exit_code, result = _dispatch_cli(argv, raise_errors=True)
            if exit_code or not isinstance(result, dict):
                raise DeskError("The skill workflow did not complete. Check the reported source or storage error before retrying.")
            budget = max(_session_history_limit(state) * 2, 16000)
            summary = (result["text"] if result.get("command") == "ingest" else
                       _format_structured_session_note(result["workflow"], result["args"], max_chars=budget))
        usage = combine_usage(usage, result.get("usage"))
    except DeskError as exc:
        summary = str(exc)
        if ui.enabled():
            ui.message(summary, title="Desk · Couldn't complete", error=True)
        else:
            print(summary)
    _record_session_turn(state, user_input, summary, usage=usage)


def cmd_rebuild_output(args):
    from challenge3_structured_output.extraction import rebuild_outputs
    rebuild_outputs()
    _chat_notice("I've recovered the saved output tracking. No model request was needed.",
                 "Recovered local output tracking; no model call was made.")


def _chat_notice(value, plain=None):
    if ui.enabled():
        ui.message(value)
    else:
        print(plain if plain is not None else value, flush=True)


def _batch_options(args):
    model = get_model(args.model)
    if not model:
        raise DeskError("Set DESK_MODEL or pass --model.")
    try:
        max_tokens = args.max_tokens if args.max_tokens is not None else int(os.environ.get("DESK_MAX_TOKENS", "4000"))
    except ValueError as exc:
        raise DeskError("DESK_MAX_TOKENS must be a positive integer.") from exc
    if max_tokens <= 0:
        raise DeskError("max-tokens must be positive.")
    return model, max_tokens


def _show_batch_progress(event):
    if event["kind"] == "email_complete":
        print(f"[{event['completed']}/{event['total']}] {event['source_id']}: {event['status']} ({event['action']})", flush=True)
    else:
        ui.progress_event(event)


def _ordered_outcomes(manifest, *, output_dir=None):
    """Collect persisted outcomes in manifest order without altering tracking."""
    from challenge3_structured_output.extraction import read_run_history
    _, rows = read_run_history(output_dir)
    by_run = {row["run_id"]: row for row in rows}
    outcomes = []
    for email in manifest["sources"]:
        row = by_run.get(email["run_id"])
        if row is None:
            raise DeskError("Sample outcome is missing from tracking; inspect the batch manifest.")
        value = {"email_id": email["id"], "status": row["status"], "result": row["data"]}
        if row["status"] == "needs_review":
            value["reason"] = row["reason"]
        outcomes.append(value)
    return outcomes


def print_result_sample(manifest, *, sample_size=DEFAULT_SAMPLE_SIZE, output_dir=None, shown_ids=()):
    """Display a bounded sample without changing extraction or stored results."""
    outcomes = _ordered_outcomes(manifest, output_dir=output_dir)
    selected = outcomes[:sample_size]
    print(f"\nSample outputs: {len(selected)} of {len(outcomes)} processed emails")
    for value in selected:
        if value["email_id"] not in shown_ids:
            print(json.dumps(value, ensure_ascii=False), flush=True)


def _validation_summary(manifest):
    sources = manifest["sources"]
    validated = sum(row["status"] == "validated" for row in sources)
    review = sum(row["status"] == "needs_review" for row in sources)
    return (f"Validation: {validated + review}/{len(sources)} accounted for | "
            f"validated: {validated} | needs_review: {review}")


def _accuracy_summary(report):
    if report is None:
        return "Accuracy: unmeasured (no matching labels available)."
    label = ("Human-reviewed field accuracy" if report["measurement_kind"] == "human_reviewed_field_accuracy"
             else "Assistant draft agreement (human review pending)")
    overall, coverage = report["overall"], report["coverage"]
    score = "unmeasured" if overall["score"] is None else f"{overall['score']:.1%}"
    return (f"{label}: {score} ({overall['correct']}/{overall['total']} field checks; "
            f"{coverage['validated']}/{coverage['labels']} labelled emails validated)")


def _workflow_stats(result):
    context = ui.current_conversation()
    routing = context["routing"] if context else {}
    usage = combine_usage(routing.get("usage"), workflow_usage(result))
    if current_turn() is not None:
        current_turn().ensure_usage(usage)
        return current_turn().snapshot()
    attempts = (result.get("manifest") or {}).get("metrics", {}).get("provider_attempts", 0)
    stats = response_stats(usage, latency=result.get("elapsed_s", 0) + (routing.get("latency_s") or 0),
        first_token=routing.get("first_token_s"), attempts=attempts + routing.get("attempts", 0),
        state=context["state"] if context else None)
    if routing.get("context_tokens") is not None:
        stats.update(context_tokens=routing["context_tokens"], context_limit=routing["context_limit"])
    return stats


def _format_structured_session_note(result, args, *, max_chars=96000):
    """Format workflow summary, accuracy report, and outcomes for unified chat memory."""
    plan = result["plan"]
    lines = [
        f"Emails: {plan['source_count']} | reusable: {plan['reused_count']} | new requests: {plan['new_email_payloads']}",
        f"Input: {plan.get('input_file') or plan['input_dir']}",
        result["label_note"],
    ]
    if args.plan_only:
        lines.append(f"Offline plan: {result['plan_path']} | no model calls made")
        return "\n".join(lines)

    manifest = result["manifest"]
    lines.append(f"Batch: {manifest['status']} | manifest: {result['manifest_path']}")
    lines.append(f"Outputs: {plan['output_dir']}/results.jsonl")
    footer = []
    report = result.get("report")
    if report is not None:
        cov = report["coverage"]
        overall = report["overall"]
        overall_pct = "unmeasured" if overall["score"] is None else f"{overall['score']:.1%}"
        footer.append(
            f"Evaluation ({report['measurement_kind']}): validated {cov['validated']}/{cov['labels']}, "
            f"missing {cov['missing']}, review {cov['needs_review']}, "
            f"overall {overall['correct']}/{overall['total']} ({overall_pct}), report: {result['report_path']}"
        )
    if result.get("review_path"):
        footer.append(f"Human label review: {result['review_path']}")
    stats = _workflow_stats(result)
    footer.append(f"Response metrics: latency {stats['latency_s']:.2f}s, input {stats['input_tokens']} tokens, output {stats['output_tokens']} tokens.")
    footer.extend([_validation_summary(manifest), _accuracy_summary(report)])

    outcomes = _ordered_outcomes(manifest, output_dir=plan["output_dir"])
    shown = 0 if args.summary_only else min(args.sample_size, len(outcomes))
    lines.append(f"Terminal displayed first {shown} of {len(outcomes)} emails. Processed outcomes:")
    # Reserve space for evaluation so a long outcome sample cannot hide it.
    used_chars = sum(len(line) + 1 for line in [*lines, *footer])
    included = 0
    for value in outcomes:
        row_text = json.dumps(value, ensure_ascii=False)
        if used_chars + len(row_text) + 1 > max_chars:
            lines.append(
                f"... ({len(outcomes) - included} more outcomes omitted to fit session history budget; "
                f"full results at {plan['output_dir']}/results.jsonl)"
            )
            break
        lines.append(row_text)
        used_chars += len(row_text) + 1
        included += 1
    return "\n".join([*lines, *footer])


def print_accuracy_report(path, report, *, show_results=False, output_dir=None,
                          sample_size=DEFAULT_SAMPLE_SIZE, include_emails=True, stats=None,
                          field_level=False):
    if ui.enabled():
        if show_results:
            from challenge3_structured_output.extraction import read_run_history
            _, rows = read_run_history(output_dir)
            by_run = {row["run_id"]: row for row in rows}
            for email in report["emails"][:sample_size]:
                row = by_run.get(email["run_id"])
                if row is not None:
                    ui.email_result(dict(email_id=email["source_id"], status=row["status"], result=row["data"], reason=row.get("reason")))
        ui.console().print(ui.text(f"Detailed report: {path}", style="#94a3b8"))
        if field_level:
            from rich.table import Table
            title = ("Human-reviewed field accuracy" if report["measurement_kind"] == "human_reviewed_field_accuracy"
                     else "Assistant draft agreement per field (human review pending)")
            table = Table(title=title, header_style="#94a3b8", border_style="#334155")
            table.add_column("Field")
            table.add_column("Correct / total", justify="right")
            table.add_column("Score", justify="right")
            for field, values in report["fields"].items():
                score = "unmeasured" if values["score"] is None else f"{values['score']:.1%}"
                table.add_row(field, f"{values['correct']} / {values['total']}", score)
            ui.console().print(table)
        ui.score_panel(report, stats=stats)
        return
    if not include_emails:
        print(f"Detailed report: {path}")
        print(_accuracy_summary(report))
        return
    coverage = report["coverage"]
    print(f"\n{report['measurement_kind']} | validated coverage: {coverage['validated']}/{coverage['labels']} "
          f"| missing: {coverage['missing']} | review: {coverage['needs_review']}")
    predictions = {}
    if show_results and include_emails:
        from challenge3_structured_output.extraction import read_run_history
        _, rows = read_run_history(output_dir)
        predictions = {row["run_id"]: row for row in rows}
    emails = report["emails"][:sample_size] if include_emails else []
    if include_emails:
        print(f"Evaluation sample: {len(emails)} of {len(report['emails'])} labelled emails (all labels scored)")
        print("email | status | incorrect fields")
    for email in emails:
        incorrect = ", ".join(email["incorrect_fields"]) or "none"
        print(f"{email['source_id']} | {email['status']} | {incorrect}")
        if show_results:
            row = predictions.get(email["run_id"])
            print(json.dumps({"email_id": email["source_id"], "status": email["status"],
                              "result": row["data"] if row else None}, ensure_ascii=False))
    print("\nfield | correct / total | score")
    for field, values in report["fields"].items():
        score = "unmeasured" if values["score"] is None else f"{values['score']:.1%}"
        print(f"{field} | {values['correct']} / {values['total']} | {score}")
    print(f"Report: {path}")
    if report["label_provenance"]["human_review"]["status"] != "approved":
        print("Assistant draft labels await human review; this is not a human-labelled accuracy claim.")
    print(_accuracy_summary(report))


@sessioned('structured-output')
def cmd_structured_output(args):
    from production.terminal import configured_endpoint,client,print_event
    if configured_endpoint(args):
        from production.transfers import execute_args
        connection=client(args)
        try:return {'exit_code':0,'mode':'hosted-service','workflow':execute_args(connection,'structured-output',args,on_event=print_event)}
        finally:connection.close()
    from schemas import SCHEMA_PATH
    from challenge3_structured_output.structured_output import run_workflow
    model, max_tokens = _batch_options(args)
    if not ui.enabled():
        print(f"Schema template: {SCHEMA_PATH}", flush=True)
    shown_ids = set()
    with ui.batch_progress() as progress:
        def update(event):
            if progress is not None:
                progress(event)
            else:
                _show_batch_progress(event)
            outcome = event.get("outcome")
            if (outcome and not args.summary_only and len(shown_ids) < args.sample_size
                    and outcome["email_id"] not in shown_ids):
                if ui.enabled():
                    ui.email_result(outcome)
                else:
                    print(json.dumps(outcome, ensure_ascii=False), flush=True)
                shown_ids.add(outcome["email_id"])
        result = run_workflow(args.source, model, max_tokens=max_tokens, labels_path=args.labels,
            plan_only=args.plan_only, retry_review=args.retry_review, expected_count=args.expected_count,
            require_reviewed=args.require_reviewed, progress=update, output_dir=args.output_dir)
    plan = result["plan"]
    if ui.enabled():
        outcomes = _ordered_outcomes(result["manifest"], output_dir=plan["output_dir"]) if result["manifest"] else []
        ui.workflow_result(result, args, outcomes, _workflow_stats(result), shown_ids=shown_ids)
        return {"command": "structured-output", "workflow": result, "args": args, "usage": workflow_usage(result)}
    print(f"Emails: {plan['source_count']} | reusable: {plan['reused_count']} | new requests: {plan['new_email_payloads']}")
    print(result["label_note"])
    if args.plan_only:
        print(f"Offline plan: {result['plan_path']} | no model calls made")
        return {"command": "structured-output", "workflow": result, "args": args}
    print(f"Batch: {result['manifest']['status']} | {result['manifest_path']}")
    print(f"Outputs: {plan['output_dir']}/results.jsonl and needs_review.jsonl (when needed)")
    if not args.summary_only:
        print_result_sample(result["manifest"], sample_size=args.sample_size, output_dir=plan["output_dir"], shown_ids=shown_ids)
    if result["review_path"]:
        print(f"Human label review: {result['review_path']}")
    print(_validation_summary(result["manifest"]))
    stats = _workflow_stats(result)
    if current_turn() is None:
        print(f"Response metrics: latency {stats['latency_s']:.2f}s | input {stats['input_tokens']} tokens | output {stats['output_tokens']} tokens")
    if result["report"] is not None:
        print_accuracy_report(result["report_path"], result["report"], include_emails=False)
    else:
        print(_accuracy_summary(None))
    return {"command": "structured-output", "workflow": result, "args": args, "usage": workflow_usage(result)}


def cmd_accuracy(args):
    from challenge3_structured_output.accuracy import DEFAULT_LABELS, accuracy_report, write_label_review
    started = time.perf_counter()
    model = get_model(args.model)
    if not model:
        raise DeskError("Set DESK_MODEL or pass --model for result provenance selection.")
    labels = args.labels or DEFAULT_LABELS
    if args.write_review:
        print(f"Label review checklist: {write_label_review(labels)}")
    path, report = accuracy_report(labels, model=model, require_reviewed=args.require_reviewed,
        output_dir=args.output_dir, allow_historical=args.allow_historical, config_id=args.config)
    if not ui.enabled():
        print(f"Selected outputs: {report['output_dir']} | config: {report['selected_config']}")
    if report["historical"]:
        _chat_notice("This is a historical score. It does not verify the current extraction schema or policy.",
                     "Historical output: this score does not validate the current extraction/verifier policy.")
    print_accuracy_report(path, report, show_results=args.show_results, sample_size=args.sample_size,
                          output_dir=report["output_dir"], stats=response_stats(latency=time.perf_counter() - started),
                          field_level=getattr(args, "field_level", False))


def _positive_count(value):
    try:
        count = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if count <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return count


def cmd_ingest(args):
    from production.terminal import configured_endpoint,client,print_event
    if configured_endpoint(args):
        from production.transfers import execute_args
        connection=client(args)
        try:return {'exit_code':0,'mode':'hosted-service','ingest':execute_args(connection,'ingest',args,on_event=print_event)}
        finally:connection.close()
    from naive_rag.local_embeddings import DEFAULT_RAG_DB_DIR, configured_embeddings
    from naive_rag.ingest import ingest_policies
    source = args.source_option or args.source
    if args.source_option and args.source:
        raise DeskError("Provide the source either as a path or with --source, not both.")
    if not source:
        raise DeskError('Specify a Markdown policy path: desk ingest "path/to/policies" (or use /ingest in chat).')
    embedder = configured_embeddings(model=args.embed_model, cache_dir=args.cache_dir,
        threads=args.threads, batch_size=args.batch_size, offline=args.offline)
    if getattr(args, "rag_mode", "naive") == "advanced":
        if args.chunk_size != 500 or args.overlap != 50:
            raise DeskError("Advanced mode uses structure-aware chunks; --chunk-size/--overlap overrides belong to naive mode.")
        from advanced_rag.ingest import ingest_sources
        result = ingest_sources(source, db_dir=args.db_dir, reset=args.reset, embedder=embedder,
                                progress=ui.progress_event)
    else:
        result = ingest_policies(source, db_dir=args.db_dir or os.environ.get("DESK_RAG_DB_DIR", DEFAULT_RAG_DB_DIR),
            chunk_size=args.chunk_size, overlap=args.overlap, reset=args.reset, embedder=embedder, progress=ui.progress_event)
    summary = ui.ingest_summary(result)
    return dict(command="ingest", ingest=result, text=summary)


def cmd_harness_approval(args):
    from harness.journal import Journal
    from pathlib import Path
    journal=Journal(Path(SRC_DIR).parent/'.desk/harness',args.session)
    if not journal.path.exists():raise DeskError('Session does not exist.')
    with journal.exclusive():
        journal.decide(args.request,args.decision,args.actor)
    print('Local approval decision recorded. Resume the original task explicitly; no tool ran.')


def build_parser():
    """The CLI and chat suggestions share this command/option definition."""
    parser = argparse.ArgumentParser(prog="desk", description="Desk: Meridian Supply Co. assistant")
    sub = parser.add_subparsers(dest="command")
    from production.cli import add_parser as add_service_parser
    add_service_parser(sub)
    from durable_workflows.cli import add_parser as add_refund_parser
    add_refund_parser(sub)
    from multi_agent.conversation import add_parser as add_audit_parser
    add_audit_parser(sub)
    from evaluation.conversation import add_parser as add_eval_parser
    add_eval_parser(sub)
    approval = sub.add_parser('harness-approve',help='record a local C10 approval decision without a model call')
    approval.add_argument('session')
    approval.add_argument('request')
    approval.add_argument('--decision',choices=['approve','deny'],required=True)
    approval.add_argument('--actor',required=True,help='local simulation label, not authenticated identity')
    approval.set_defaults(func=cmd_harness_approval)

    ask = sub.add_parser("ask", help="send one question to the model")
    ask.add_argument("question", nargs="+")
    ask.add_argument("--model", help="override DESK_MODEL")
    ask.add_argument("--temperature", type=float, help="sampling temperature (e.g. 0 or 1)")
    ask.add_argument("--debug", action="store_true", help="show retrieved chunks and cosine similarities")
    ask.add_argument("--no-rag", action="store_true", help="use the existing direct model API without policy retrieval")
    ask.add_argument("--tools", action="store_true", help="opt in to one round of business tools")
    ask.add_argument("--db-dir", help="retrieval index directory; --tools uses the advanced policy index")
    ask.add_argument("--rag-mode", choices=("naive", "advanced"), default="naive", help="ordinary ask retrieval mode (default: naive); --tools searches advanced policies explicitly")
    # Also parsed directly for intermixed flags, bypassing the root subparser.
    ask.set_defaults(command="ask", func=cmd_ask)

    chat = sub.add_parser("chat", help="start an interactive conversation session")
    chat.add_argument("--model", help="override DESK_MODEL")
    chat.add_argument("--temperature", type=float, help="sampling temperature (e.g. 0 or 1)")
    chat.set_defaults(func=cmd_chat)

    for target in (ask, chat):
        route=target.add_mutually_exclusive_group()
        route.add_argument('--endpoint',help='connect to the authenticated Desk service origin')
        route.add_argument('--direct',action='store_true',help='explicitly use the existing local Desk runtime')
        target.add_argument('--client-state',help='private local hosted-client state directory')
        target.add_argument('--harness-config', help='opt in to C10 permissions, hooks and durable sessions')
        target.add_argument('--resume', help='resume an interrupted C10 native session ID (ask only)')
        target.add_argument('--agent', action='store_true', help='opt in to bounded multi-step agent mode')
        target.add_argument('--mcp-config', help='discover agent capabilities from an MCP server configuration')
        target.add_argument('--context-engineering', action='store_true', help='opt in to C9 context budgeting for the MCP agent')
        target.add_argument('--context-threshold', type=int, default=12000, help='C9 estimated per-request input+output threshold (4000..100000)')
        target.add_argument('--agent-cache', action='store_true', help='opt in to Sonnet 5.5 stable-prefix prompt caching with C9')
        target.add_argument('--agent-steps', type=int, default=8, help='maximum model requests per run (default: 8)')
        target.add_argument('--agent-seconds', type=float, default=120, help='run deadline seconds (default: 120)')
        target.add_argument('--agent-token-budget', type=int, default=64000, help='reported-token checkpoint, not strict input count (default: 64000)')
        target.add_argument('--agent-output-tokens', type=int, default=1024, help='per-request output reservation (default: 1024)')
        target.add_argument('--agent-cost-usd', help='optional reported-cost checkpoint; requires model-bound prices')
        target.add_argument('--agent-fixture', help='explicit isolated C7 synthetic fixture; canonical sources stay unchanged')
        target.add_argument('--agent-outbox', help='local-only draft directory (default: outbox/)')
        target.add_argument('--agent-github', action='store_true', help='opt in to the read-only public GitHub experiment')
        target.add_argument('--agent-thinking', choices=['provider-default', 'compact'], default='provider-default', help='explicit supported-model compact thinking; default preserves provider behavior')
        target.add_argument('--agent-todo', action='store_true', help='optional in-run todo-list planning experiment')

    ingest = sub.add_parser("ingest", help="load/update Markdown policies in the local vector database")
    ingest.add_argument("source", nargs="?", help="UTF-8 .md file or flat policy folder")
    ingest.add_argument("--source", dest="source_option", help="alternative source file/folder path")
    ingest.add_argument("--db-dir", help="local index directory (default: DESK_RAG_DB_DIR or src/naive_rag/rag_db)")
    ingest.add_argument("--chunk-size", type=_positive_count, default=500, help="content tokens per chunk (default: 500)")
    ingest.add_argument("--overlap", type=int, default=50, help="overlap tokens (default: 50)")
    ingest.add_argument("--embed-model", help="local model ID; currently BAAI/bge-small-en-v1.5")
    ingest.add_argument("--cache-dir", help="local model cache directory")
    ingest.add_argument("--threads", type=_positive_count, help="CPU threads (default: 2)")
    ingest.add_argument("--batch-size", type=_positive_count, help="embedding batch size (default: 8)")
    ingest.add_argument("--offline", action="store_true", help="require cached model artifacts; no model download")
    ingest.add_argument("--reset", action="store_true", help="rebuild the entire Desk policy collection from this source")
    ingest.add_argument("--rag-mode", choices=("naive", "advanced"), default="naive", help="policy index mode (default: naive)")
    ingest.set_defaults(func=cmd_ingest)
    for option,description in (('--endpoint','hosted Desk HTTPS origin'),('--client-state','private terminal state directory')):
        ingest.add_argument(option,help=description)
    ingest.add_argument('--direct',action='store_true',help='explicitly use the local index workflow instead of a saved hosted endpoint')

    recover = sub.add_parser("rebuild-output", help="recover interrupted local tracking without calling the model")
    recover.set_defaults(func=cmd_rebuild_output)

    structured = sub.add_parser("structured-output", help="run the skill workflow on one email or a folder; sends selected emails to Bedrock")
    structured.add_argument("source", help="UTF-8 .txt/.eml email or folder containing emails (non-recursive)")
    structured.add_argument("--labels", help="explicit label JSON for optional evaluation; no labels are selected automatically")
    structured.add_argument("--output-dir", help="output directory for this run; existing evidence is preserved")
    structured.add_argument("--model", help="override DESK_MODEL")
    structured.add_argument("--max-tokens", type=int, help="max output tokens per response")
    structured.add_argument("--expected-count", type=_positive_count, help="optional input-count assertion; default processes every email")
    structured.add_argument("--sample-size", type=_positive_count, default=DEFAULT_SAMPLE_SIZE,
                            help="number of email outputs to display (default: 15); every email is processed and saved")
    structured.add_argument("--plan-only", action="store_true", help="inspect sources/reuse locally without model calls")
    structured.add_argument("--retry-review", action="store_true", help="explicitly retry previous needs_review outcomes once")
    structured.add_argument("--require-reviewed", action="store_true", help="require actual human label review before any model calls")
    structured.add_argument("--summary-only", action="store_true", help="omit sample JSON; print only batch and accuracy summaries")
    structured.set_defaults(func=cmd_structured_output)
    for option,description in (('--endpoint','hosted Desk HTTPS origin'),('--client-state','private terminal state directory')):
        structured.add_argument(option,help=description)
    structured.add_argument('--direct',action='store_true',help='explicitly use the local SDK workflow instead of a saved hosted endpoint')

    accuracy = sub.add_parser("accuracy", help="local field report with coverage and label-review provenance; no model calls")
    accuracy.add_argument("--labels", help="label JSON path (default: evaluation/challenge3_labels.draft.json)")
    accuracy.add_argument("--model", help="select outputs from this model")
    accuracy.add_argument("--output-dir", help="select a run directory; default finds latest compatible current run")
    accuracy.add_argument("--config", help="select a shared config ID when a run contains multiple configurations")
    accuracy.add_argument("--allow-historical", action="store_true", help="score an explicitly selected older contract; does not validate current behavior")
    accuracy.add_argument("--write-review", action="store_true", help="generate/update the human-readable source-label checklist")
    accuracy.add_argument("--require-reviewed", action="store_true", help="refuse assistant drafts without actual human review")
    accuracy.add_argument("--show-results", action="store_true", help="also print the evaluated emails' extracted JSON")
    accuracy.add_argument("--field-level", action="store_true", help="also show the per-field table in the interactive terminal")
    accuracy.add_argument("--sample-size", type=_positive_count, default=DEFAULT_SAMPLE_SIZE,
                          help="limit displayed email details (default: 15); all labels are scored")
    accuracy.set_defaults(func=cmd_accuracy)
    return parser


def _dispatch_cli(argv=None, *, raise_errors=False):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    arguments = (sys.argv[1:] if argv is None else argv) or ["chat"]
    if arguments[0] == "ask":
        # This leaf parser supports options before, after or inside the question.
        from chat_commands import subcommands
        args = subcommands(parser)["ask"].parse_intermixed_args(arguments[1:])
    else:
        args = parser.parse_args(arguments)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0, None
    from production.terminal import configured_endpoint
    hosted=args.command in {'ask','chat','ingest','structured-output'} and bool(configured_endpoint(args))
    if hosted or args.command in {"service","chat", "ingest", "rebuild-output", "harness-approve", "refund", "audit", "eval"}:
        # Ingest/recovery are local. Chat resolves its model itself and keeps
        # save/load/reset/ingest provider clients lazy.
        details = nullcontext()
    else:
        try:
            configured_model = get_model(getattr(args, "model", None))
        except ConfigurationError as exc:
            print(f"desk: {exc}", file=sys.stderr)
            return 1, None
        details = ui.turn_details(model=configured_model)
    with details:
        try:
            result = args.func(args)
            if isinstance(result, dict) and current_turn() is not None:
                current_turn().ensure_usage(result.get("usage"))
            return result.get('exit_code',0) if isinstance(result,dict) else 0, result
        except (DeskError, ConfigurationError, KeyboardInterrupt) as exc:
            if isinstance(exc, KeyboardInterrupt):
                exc = DeskError("Operation interrupted; no completion was recorded.")
            if raise_errors:
                raise
            if ui.enabled():
                ui.message(str(exc), title="Desk · Couldn't complete", error=True)
            else:
                print(f"desk: {exc}", file=sys.stderr)
            return 1, None



def main(argv=None):
    exit_code, _ = _dispatch_cli(argv)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
