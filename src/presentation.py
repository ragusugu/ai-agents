"""Dark assistant messages for interactive Desk; saved JSON stays unchanged."""

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import re
import sys

from rich import box
from rich.theme import Theme
from telemetry import conversation_turn, current_turn


class _LazyRich:
    """Resolve a renderer only when rendering; plain streaming needs none."""
    def __init__(self,module,name):self.module,self.name=module,name
    def resolve(self):
        from importlib import import_module
        value=getattr(import_module(self.module),self.name)
        globals()[self.name]=value
        return value
    def __call__(self,*args,**kwargs):return self.resolve()(*args,**kwargs)
    def __getattr__(self,key):return getattr(self.resolve(),key)


for _module,_names in {'console':('Console','Group'),'live':('Live',),'markdown':('Markdown',),'panel':('Panel',),
    'progress':('Progress','SpinnerColumn','TextColumn','BarColumn','TaskProgressColumn','TimeElapsedColumn'),
    'rule':('Rule',),'table':('Table',),'text':('Text',)}.items():
    for _name in _names:globals()[_name]=_LazyRich('rich.'+_module,_name)

THEME = Theme({"desk": "bold #8fd4de", "muted": "#94a3b8", "good": "#92d5ac", "review": "#e8be83"})
_console = ContextVar("desk_console", default=None)
_conversation = ContextVar("desk_conversation", default=None)


def enabled():
    return _console.get() is not None or bool(getattr(sys.stdout, "isatty", lambda: False)())


def console():
    return _console.get() or Console(file=sys.stdout, theme=THEME, highlight=False)


@contextmanager
def use_console(value):
    token = _console.set(value)
    try:
        yield value
    finally:
        _console.reset(token)


@contextmanager
def conversation(state, user_input, routing=None):
    token = _conversation.set(dict(state=state, user_input=user_input, routing=routing or {}))
    try:
        yield
    finally:
        _conversation.reset(token)


def current_conversation():
    return _conversation.get()


@contextmanager
def turn_details(state=None, model=None):
    """Every chat/command uses this default, including future command handlers."""
    with conversation_turn(state, model) as (turn, owner):
        try:
            yield turn
        finally:
            if owner:
                turn.settle()
                stats = turn.snapshot()
                if enabled():
                    console().print(card(metric_lines(stats), "Conversation details", border="#2b3b49", padding=(0, 2)))
                else:
                    details = (f"Conversation details: latency {duration(stats['latency_s'])} | "
                               f"input {compact_count(stats['input_tokens'])} tokens | output {compact_count(stats['output_tokens'])} tokens")
                    if stats.get("first_token_s") is not None:
                        details += f" | first token {duration(stats['first_token_s'])}"
                    if stats.get("session_input") is not None:
                        details += f" | session {compact_count(stats['session_input'])} input / {compact_count(stats['session_output'])} output tokens"
                    if stats.get("context_tokens") is not None:
                        details += f" | context ~{compact_count(stats['context_tokens'])}/{compact_count(stats['context_limit'])} tokens"
                    if stats.get("model"):
                        details += f" | model {stats['model']}"
                    if stats.get("estimated_cost"):
                        details += f" | estimated cost {stats['estimated_cost']}"
                    if stats.get("attempts", 0) > 1:
                        details += f" | attempts {stats['attempts']}"
                    if stats.get("usage_incomplete"):
                        details += " | failed-request usage unavailable; reported tokens only"
                    print(details)


def text(value, *, style=""):
    value = "Not stated" if value is None else str(value)
    return Text(re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", value), style=style, overflow="fold")


def card(content, title="Desk", *, border="#3f6b76", padding=(1, 2)):
    return Panel(content, title=Text(title, style="bold #8fd4de"), title_align="left",
                 border_style=border, box=box.ROUNDED, padding=padding, style="#e2e8f0 on #111923")


def welcome():
    console().print(card(Group(Text("Your customer-operations assistant.", style="bold"), Text(""),
        text("Tell me what you need. I can turn your emails into validated order data."),
        Text("Type / anywhere to choose a skill. Your conversation stays in this session.", style="#94a3b8")),
        "DESK  /  AI ASSISTANT"))


def message(value, *, title="Desk", error=False, markdown=False):
    console().print(card(Markdown(value) if markdown else text(value), title,
                         border="#b78b5d" if error else "#3f6b76"))


def ingest_summary(result):
    summary = (f"Policy ingest complete: {result['files_total']} selected files | "
               f"updated {result['files_updated']} | unchanged {result['files_unchanged']} | "
               f"removed {result['files_removed']}\n"
               f"Index: {result['indexed_files_total']} files | {result['chunks_total']} chunks | "
               f"embedded {result['embedded_chunks']} | removed chunks {result['chunks_removed']}\n"
               f"Local CPU model: {result['embed_model']} | elapsed {result['latency_s']:.2f}s\n"
               f"Source: {result['source']}\nVector DB: {result['db_dir']}")
    if enabled():
        message(summary, title="Desk · Policy ingest")
    else:
        print(summary, flush=True)
    return summary


def retrieved_chunks(chunks):
    """Debug evidence, with literal source IDs and scores in both terminal modes."""
    if enabled():
        table = Table(header_style="#94a3b8", border_style="#334155")
        table.add_column("Chunk")
        table.add_column("Cosine similarity", justify="right")
        table.add_column("Chunk text")
        for chunk in chunks:
            table.add_row(text(chunk.chunk_id), text(f"{chunk.score:.4f}"), text(chunk.text))
        console().print(card(table, f"Retrieved {len(chunks)} chunks · scores are not confidence"))
    else:
        print(f"Retrieved {len(chunks)} chunks (cosine similarity, not confidence)")
        for chunk in chunks:
            print(f"[{chunk.chunk_id}] score={chunk.score:.4f}\n{chunk.text}\n", flush=True)


def duration(value):
    if value is None:
        return "—"
    if value >= 60:
        return f"{int(value // 60)}m {value % 60:.1f}s"
    return f"{value:.2f}s"


def advanced_retrieval(trace, chunks):
    """Literal ranked/source evidence; never label fusion/logits as cosine."""
    import json
    value = json.dumps(trace, ensure_ascii=False, indent=2)
    if enabled():
        message(value, title="Desk · Advanced retrieval trace")
        message("\n\n".join(f"[{c.chunk_id}]\n{c.text}" for c in chunks), title="Desk · Selected context")
    else:
        print("Advanced retrieval trace (BM25/RRF/logits are distinct; not confidence):\n" + value, flush=True)
        for chunk in chunks:
            print(f"[{chunk.chunk_id}]\n{chunk.text}\n", flush=True)


def compact_count(value):
    amount, suffix = value, ""
    for candidate in ("k", "m", "b"):
        if abs(amount) < 999.95:
            break
        amount /= 1000
        suffix = candidate
    return f"{amount:.1f}".rstrip("0").rstrip(".") + suffix if suffix else str(value)


def metric_lines(stats):
    if not stats:
        return Text("")
    first = f" · First token {duration(stats['first_token_s'])}" if stats.get("first_token_s") is not None else ""
    line = (f"Latency {duration(stats.get('latency_s'))}{first} · "
            f"Input {compact_count(stats.get('input_tokens', 0))} · Output {compact_count(stats.get('output_tokens', 0))}")
    rows = [text(line, style="#94a3b8")]
    if stats.get("session_input") is not None:
        rows.append(text(f"Session {compact_count(stats['session_input'])} in/{compact_count(stats['session_output'])} out", style="#94a3b8"))
    if stats.get("context_tokens") is not None:
        rows.append(text(f"Context ~{compact_count(stats['context_tokens'])}/{compact_count(stats['context_limit'])}", style="#94a3b8"))
    if stats.get("model"):
        rows.append(text(f"Model: {stats['model']}", style="#94a3b8"))
    if stats.get("attempts", 1) > 1:
        rows.append(text(f"Provider attempts: {stats['attempts']}", style="#94a3b8"))
    if stats.get("estimated_cost"):
        rows.append(text(f"Estimated cost: {stats['estimated_cost']}", style="#94a3b8"))
    if stats.get("usage_incomplete"):
        rows.append(text("Some failed requests did not return usage; showing reported tokens only.", style="#e8be83"))
    return Text(" · ", style="#94a3b8").join(rows)


def answer(value, stats=None):
    if current_turn() is not None:
        stats = None
    body = [Markdown(value)]
    if stats:
        body.extend([Text(""), Rule(style="#2b3b49"), metric_lines(stats)])
    console().print(card(Group(*body)))


class AssistantStream:
    def __init__(self, output, notice=None):
        self.output, self.parts, self.stats, self.discard = output, [], None, False
        self.notice, self.failure_notice = notice, None
        self.incremental_text = not output.is_interactive or output.is_dumb_terminal
        self.line_open = False

    def frame(self, value):
        body = Group(text(self.notice, style="#94a3b8"), Markdown(value)) if self.notice else Markdown(value)
        return card(body, "Desk · streaming draft" if self.notice else "Desk")

    def write(self, chunk):
        self.parts.append(chunk)
        if self.incremental_text:
            self.output.print(text(chunk), end="", soft_wrap=True)
            self.line_open = not chunk.endswith("\n")
        else:
            self.live.update(self.frame("".join(self.parts)), refresh=True)

    def progress_event(self, event):
        # A provider preamble need not end in a newline. Keep real activity on
        # its own line; Rich prints it above the live draft in interactive mode.
        if self.incremental_text and self.line_open:
            self.output.print()
            self.line_open = False
        with use_console(self.output):
            progress_event(event)

    def __enter__(self):
        if self.incremental_text:
            if self.notice:
                self.output.print(text(self.notice, style="#94a3b8"))
            return self
        self.live = Live(self.frame("Thinking…"), console=self.output,
                         refresh_per_second=8, transient=True)
        self.live.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.incremental_text:
            if self.parts:
                self.output.print()
            if exc_type and self.parts and not self.discard:
                self.output.print(card(text(self.failure_notice or "Response interrupted; draft not saved.", style="#e8be83"),
                                       "Desk · unaccepted draft", border="#b78b5d"))
            elif not self.discard and self.stats and current_turn() is None:
                self.output.print(metric_lines(self.stats))
            return
        self.live.stop()
        if self.parts and not self.discard:
            value = "".join(self.parts)
            if exc_type:
                self.output.print(card(Group(Markdown(value), text(self.failure_notice or "Response interrupted; draft not saved.", style="#e8be83")),
                                       "Desk · unaccepted draft", border="#b78b5d"))
            else:
                answer(value, self.stats)


@contextmanager
def assistant_stream(*, notice=None):
    if not enabled():
        yield None
        return
    with use_console(console()), AssistantStream(console(), notice=notice) as stream:
        yield stream


@contextmanager
def batch_progress():
    if not enabled():
        yield None
        return
    output = console()
    if not output.is_interactive or output.is_dumb_terminal:
        yield progress_event
        return
    with use_console(output), Progress(SpinnerColumn(style="#8fd4de"), TextColumn("{task.description}"),
        BarColumn(bar_width=None, complete_style="#619d99"), TaskProgressColumn(), TimeElapsedColumn(),
        console=output, transient=True) as progress:
        task = progress.add_task("Reading your emails…", total=None)
        def update(event):
            if event["kind"] == "email_complete":
                counts = event["counts"]
                valid = counts["reused"] + counts["newly_validated"]
                progress.update(task, total=event["total"], completed=event["completed"],
                    description=f"Checking emails · {valid} ready · {counts['needs_review']} need review", refresh=True)
            elif event.get("message"):
                progress.update(task, description=event["message"], refresh=True)
        yield update


def tool_label(name):
    names = {'get_order': 'Order lookup', 'search_catalog': 'Catalog search',
             'check_stock': 'Stock check', 'calculate': 'Calculator',
             'search_policies': 'Policy search', 'list_orders': 'Order list',
             'draft_email': 'Email draft', 'todo_list': 'Task list',
             'get_public_repository': 'GitHub repository lookup',
             'structured_output': 'Structured output', 'ingest_policies': 'Policy ingest',
             'answer_documents': 'Document answer', 'refund_workflow': 'Refund workflow', 'audit_orders': 'Order audit', 'evaluate_desk': 'Evaluation scorecard'}
    server, separator, remote = str(name or '').rpartition('__')
    value = remote if separator else str(name or '')
    label = names.get(value, value.replace('_', ' ').capitalize() or 'Unavailable tool')
    return label+f" ({server.replace('_', ' ')})" if separator else label


def conversation_trace(result):
    """Actual step usage and bounded argument previews, never saved as chat text."""
    if not result or not result.get('model_steps'):
        return
    lines = []
    if result.get('carried_workflow_requests') or any(record.get('historical') for record in result['model_steps']):
        lines.append(f"Session SDK requests {result.get('provider_requests', 0)}; new this invocation {result.get('new_provider_requests', 0)}; recovered historical workflow requests {result.get('carried_workflow_requests', 0)}")
    operations = result.get('operations', [])
    for record in result['model_steps']:
        step = record['step']
        usage = record.get('usage')
        label = f"Step {step}"
        if record.get('historical'): label = 'Earlier '+label.lower()
        if record.get('workflow_request'):
            label += f" · workflow request {record['workflow_request']}"
        counts = (f"input {usage['inputTokens']} / output {usage['outputTokens']} tokens"
                  if usage is not None and {'inputTokens', 'outputTokens'} <= usage.keys()
                  else 'token usage unavailable')
        if usage and (usage.get('cacheReadInputTokens') or usage.get('cacheWriteInputTokens')):
            counts += f" · cache read {usage.get('cacheReadInputTokens', 0)} / write {usage.get('cacheWriteInputTokens', 0)}"
        selected = [operation for operation in operations if operation['step'] == step]
        if record.get('workflow_request'):
            lines.append(f"{label} · {counts}")
            continue
        suffix = (f"shared step usage across {len(selected)} tools" if len(selected) > 1 else
                  'final answer; no tools' if record.get('stop') == 'end_turn' else
                  'no tool executed' if not selected else 'step usage')
        lines.append(f"{label} · {counts} · {suffix}")
        for operation in selected:
            size = operation.get('original_result_bytes', operation.get('result_bytes'))
            returned = f"native JSON result {size} B" if size is not None else 'native result unavailable'
            if operation.get('original_result_bytes') is not None:
                returned += f"; replay {operation['result_bytes']} B"
            status = 'Reused' if operation.get('reused') else {
                'success': 'Completed', 'error': 'Failed', 'interrupted': 'Interrupted',
                'unconfirmed': 'Completion not confirmed'}.get(operation['status'], operation['status'])
            if record.get('historical') and not operation.get('historical') and not operation.get('reused'):
                status += ' now'
            lines.append(f"  {tool_label(operation['tool'])} · {status} · {returned}")
            if operation.get('arguments'):
                lines.append('    Arguments: '+operation['arguments'])
    if enabled():
        console().print(card(text('\n'.join(lines)), 'Execution details', padding=(0, 1), border='#2b3b49'))
    else:
        print('Execution details:\n'+'\n'.join(lines), flush=True)


def progress_event(event):
    """Show a real phase/batch event immediately; no invented percentages."""
    if event.get('kind') in {'tool_call', 'tool_result'} and event.get('status'):
        states = {'running': 'Running', 'completed': 'Completed', 'failed': 'Failed',
                  'interrupted': 'Interrupted', 'unconfirmed': 'Completion not confirmed',
                  'waiting_approval': 'Awaiting approval',
                  'reused': 'Reused recorded result'}
        status = event['status']
        label = tool_label(event.get('tool'))
        detail = str(event.get('error_code') or '').replace('_', ' ')
        message = f"Tool · {label} · {states.get(status, 'Unknown state')}"
        if status == 'failed' and detail:
            message += f" ({detail})"
        style = '#92d5ac' if status == 'completed' else '#8fd4de' if status == 'running' else '#e8be83'
        if enabled():
            console().print(text(message, style=style))
        else:
            print(message, flush=True)
        return
    message = event.get("message")
    if not message:
        return
    if enabled():
        console().print(text(message, style="#94a3b8"))
    else:
        print(f"[{event['kind']}] {message}", flush=True)


def email_result(value):
    output = console()
    identifier = value["email_id"]
    if value["status"] == "needs_review":
        reason = str(value.get("reason") or "Unresolved validation").replace("_", " ")
        output.print(card(Group(text("This email needs review before its data can be accepted.", style="#e8be83"),
                                text(reason)), f"{identifier} · NEEDS REVIEW", border="#b78b5d"))
        return
    result = value["result"]
    details = Table.grid(padding=(0, 2), expand=True)
    details.add_column(style="#94a3b8", no_wrap=True)
    details.add_column(ratio=1, overflow="fold")
    for label, key in [("Customer", "customer"), ("Intent", "intent"), ("Requested date", "requested_date"),
                       ("Urgency", "urgency"), ("Confidence", "confidence")]:
        details.add_row(label, text(result.get(key)))
    content = [details, Text("")]
    if not result["line_items"]:
        content.append(text("No identifiable products were stated.", style="#94a3b8"))
    elif output.width < 76:
        for index, item in enumerate(result["line_items"], 1):
            content.extend([text(f"{index}. {item['description'] or item['sku']}", style="bold"),
                            text(f"SKU: {item['sku'] or 'Not stated'}  ·  Quantity: {item['quantity'] if item['quantity'] is not None else 'Not stated'}  ·  Unit: {item['unit'] or 'Not stated'}")])
    else:
        items = Table(box=box.SIMPLE_HEAD, expand=True, padding=(0, 1), show_edge=False,
                      header_style="bold #94a3b8", border_style="#2b3b49")
        for label, ratio in [("SKU", 2), ("Description", 5), ("Qty", 1), ("Unit", 2)]:
            items.add_column(label, ratio=ratio, overflow="fold")
        for item in result["line_items"]:
            items.add_row(*(text(item[key]) for key in ("sku", "description", "quantity", "unit")))
        content.append(items)
    output.print(card(Group(*content), f"{identifier} · VALIDATED", border="#365a50"))


def score_panel(report, *, manifest=None, stats=None):
    if current_turn() is not None:
        stats = None
    body = []
    if manifest is not None:
        sources = manifest["sources"]
        good = sum(row["status"] == "validated" for row in sources)
        review = sum(row["status"] == "needs_review" for row in sources)
        body.extend([text(f"I checked {len(sources)} emails.", style="bold"),
                     text(f"{good} validated  ·  {review} need review", style="#92d5ac" if not review else "#e8be83"), Text("")])
    if stats:
        body.extend([metric_lines(stats), Text(""), Rule(style="#2b3b49"), Text("")])
    if report is None:
        body.extend([text("Unmeasured", style="bold #8fd4de"), text("Overall accuracy · no matching labels available.", style="#94a3b8")])
    else:
        overall, cov = report["overall"], report["coverage"]
        reviewed = report["measurement_kind"] == "human_reviewed_field_accuracy"
        score = "Unmeasured" if overall["score"] is None else f"{overall['score']:.1%}"
        body.extend([text(score, style="bold #8fd4de"),
                     text("Overall field accuracy" if reviewed else "Overall draft agreement", style="bold"),
                     text(f"{overall['correct']:,} of {overall['total']:,} labelled field checks matched."),
                     text(f"Based on {cov['labels']} labelled emails." + (" Human review pending." if not reviewed else " Human-reviewed labels."), style="#94a3b8")])
    console().print(card(Group(*body), "Desk · Results"))


def workflow_result(result, args, outcomes, stats, *, shown_ids=()):
    plan = result["plan"]
    if args.plan_only:
        message(f"I found {plan['source_count']} emails. {plan['reused_count']} saved outcomes can be reused; "
                f"{plan['new_email_payloads']} need a new extraction. No emails were sent to the model.", title="Desk · Preview")
        console().print(text(f"Plan saved to {result['plan_path']}", style="#94a3b8"))
        if current_turn() is None:
            console().print(metric_lines(stats))
        return
    shown = [] if args.summary_only else [row for row in outcomes[:args.sample_size] if row["email_id"] not in shown_ids]
    if shown:
        console().print(text(f"Showing {len(shown)} of {len(outcomes)} email outcomes", style="#94a3b8"))
        for value in shown:
            email_result(value)
    files = [("Results", Path(plan["output_dir"]) / "results.jsonl")]
    if any(row["status"] == "needs_review" for row in outcomes):
        files.append(("Review pile", Path(plan["output_dir"]) / "needs_review.jsonl"))
    if result.get("report_path"):
        files.append(("Detailed report", result["report_path"]))
    for label, path in files:
        console().print(text(f"{label}: {path}", style="#94a3b8"))
    if result.get("review_path"):
        console().print(text(f"Label review: {result['review_path']}", style="#94a3b8"))
    score_panel(result.get("report"), manifest=result["manifest"], stats=stats)
