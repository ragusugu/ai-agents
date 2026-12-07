"""Amazon Bedrock client setup, Converse and ConverseStream API calling, retries and cost estimation."""

import json
import os
import math
from decimal import Decimal, InvalidOperation
import random
import re
import sys
import time
from telemetry import note_response, note_failure
from configuration import make_aws_session, selected_account

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)

from constants import (
    BASE_DELAY_S,
    MAX_ATTEMPTS,
    RETRYABLE_CODES,
    SYSTEM_PROMPT,
)


class DeskError(Exception):
    """A failure Desk reports to the user in one clear line."""


class StructuredRequestError(DeskError):
    """Provider failure, kept separate from JSON/schema repair failures."""

    def __init__(self, message, *, attempts, code, category="provider_error"):
        super().__init__(message)
        self.attempts = attempts
        self.code = code
        self.category = category


def make_client(*, single_attempt=False, purpose="task", account=None, request_timeout=None):
    from provider_context import factory
    scoped=factory.get()
    if scoped is not None:return scoped(purpose=purpose)
    if os.environ.get("DESK_REQUIRE_GATEWAY")=="1":raise DeskError("Scoped gateway client required; no direct provider fallback.")
    selected = selected_account(account, purpose=purpose)
    region = selected.region
    # Application budgets own retries; each SDK invocation is one transport attempt.
    cfg = Config(
        region_name=region,
        connect_timeout=min(10, request_timeout) if request_timeout is not None else 10,
        read_timeout=request_timeout if request_timeout is not None else 120,
        retries={"total_max_attempts": 1, "mode": "standard"},
    )
    from observability import instrument_client
    return instrument_client(make_aws_session(selected).client("bedrock-runtime", config=cfg))


def _simulate_failure():
    mode = os.environ.get("DESK_SIMULATE", "").lower()
    if mode == "429":
        raise ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Simulated 429: too many requests"}},
            "Converse",
        )
    if mode == "timeout":
        raise ReadTimeoutError(endpoint_url="simulated", error="Simulated read timeout")


def _describe(exc):
    if isinstance(exc, ClientError):
        err = exc.response.get("Error", {})
        return f"{err.get('Code', 'ClientError')}: {err.get('Message', '')}".strip()
    return f"{type(exc).__name__}: {exc}"


def _is_retryable_code(code):
    """ConverseStream event codes may start lowercase, unlike HTTP errors."""
    return isinstance(code, str) and code.casefold() in {
        candidate.casefold() for candidate in RETRYABLE_CODES
    }


def call_model(client, model, messages, temperature, max_tokens, system_prompt=SYSTEM_PROMPT):
    """One Converse call with retry. messages can be a question string or list of dicts."""
    if isinstance(messages, str):
        message_list = [{"role": "user", "content": [{"text": messages}]}]
    else:
        message_list = messages

    inference = {"maxTokens": max_tokens}
    if temperature is not None:
        inference["temperature"] = temperature

    last = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        start = time.perf_counter()
        try:
            _simulate_failure()
            resp = client.converse(
                modelId=model,
                system=[{"text": system_prompt}],
                messages=message_list,
                inferenceConfig=inference,
            )
            latency = time.perf_counter() - start
            blocks = resp["output"]["message"]["content"]
            text = "".join(b["text"] for b in blocks if "text" in b).strip()
            note_response(resp["usage"], started=start, attempts=1)
            return text, resp["usage"], latency, attempt, resp.get("stopReason")
        except ClientError as exc:
            note_failure(1)
            code = exc.response.get("Error", {}).get("Code", "")
            if not _is_retryable_code(code):
                raise DeskError(f"Request failed (not retryable): {_describe(exc)}") from exc
            last = exc
        except (ReadTimeoutError, ConnectTimeoutError, EndpointConnectionError) as exc:
            note_failure(1)
            last = exc

        if attempt < MAX_ATTEMPTS:
            delay = BASE_DELAY_S * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(
                f"[attempt {attempt}/{MAX_ATTEMPTS} failed: {_describe(last)}; retrying in {delay:.1f}s]",
                file=sys.stderr,
            )
            time.sleep(delay)

    raise DeskError(
        f"Giving up after {MAX_ATTEMPTS} attempts. Last error: {_describe(last)}. "
        "Check your network and AWS credentials, or wait a minute if you are being rate limited."
    )


def _render_stream(stream, start, *, tool_uses=None, on_text=None, on_usage=None):
    """Print text chunks as they arrive. Returns (text, usage, latency, first_token_s, stop)."""
    parts = []
    usage = {}
    stop = None
    first_token = None
    reasoning_chunks = 0
    tools = {}
    try:
        for event in stream:
            if "contentBlockStart" in event:
                block = event["contentBlockStart"]
                tool = block.get("start", {}).get("toolUse")
                if tool is not None:
                    index = block["contentBlockIndex"]
                    if tool_uses is None or index in tools:
                        raise DeskError("Unexpected skill request; no workflow was run.")
                    tools[index] = {**tool, "input": "", "complete": False}
            elif "contentBlockDelta" in event:
                delta = event["contentBlockDelta"]["delta"]
                if "toolUse" in delta:
                    index = event["contentBlockDelta"]["contentBlockIndex"]
                    if index not in tools or tools[index]["complete"]:
                        raise DeskError("Malformed skill request; no workflow was run.")
                    if first_token is None:
                        first_token = time.perf_counter() - start
                        if reasoning_chunks and on_text is None:
                            print(")", file=sys.stderr, flush=True)
                    tools[index]["input"] += delta["toolUse"].get("input", "")
                if "reasoningContent" in delta and not parts:
                    # Reasoning models think before answering. Show progress dots on stderr
                    # instead of a blank terminal; the reasoning text itself is not kept.
                    if reasoning_chunks == 0 and on_text is None:
                        print("(thinking", end="", file=sys.stderr, flush=True)
                    reasoning_chunks += 1
                    if reasoning_chunks % 100 == 0 and on_text is None:
                        print(".", end="", file=sys.stderr, flush=True)
                chunk = delta.get("text")
                if chunk:
                    if first_token is None:
                        first_token = time.perf_counter() - start
                        if reasoning_chunks and on_text is None:
                            print(")", file=sys.stderr, flush=True)
                    parts.append(chunk)
                    if on_text is None:
                        print(chunk, end="", flush=True)
                    else:
                        on_text(chunk)
            elif "contentBlockStop" in event:
                index = event["contentBlockStop"]["contentBlockIndex"]
                if index in tools:
                    tools[index]["complete"] = True
            elif "messageStop" in event:
                stop = event["messageStop"].get("stopReason")
            elif "metadata" in event:
                usage = event["metadata"].get("usage", {})  # token counts arrive last
                if on_usage is not None:
                    on_usage(usage, first_token)
            else:
                for key, val in event.items():
                    if key.casefold().endswith("exception"):
                        # Use the same classifier for modeled events and SDK errors.
                        raise ClientError({"Error": {"Code": key,
                            "Message": val.get("message", "")}}, "ConverseStream")
    except (ClientError, ReadTimeoutError, ConnectTimeoutError, EndpointConnectionError) as exc:
        if not parts and not tools:
            if reasoning_chunks and on_text is None:
                print(")", file=sys.stderr, flush=True)
            raise  # only reasoning/progress has arrived; no answer or tool replay
        if on_text is None:
            if reasoning_chunks and first_token is None:
                print(")", file=sys.stderr, flush=True)
            print()
        raise DeskError(
            f"Stream broke mid-reply: {_describe(exc)}. Displayed draft was not saved; "
            "no workflow was run and the request was not retried."
        ) from exc
    if reasoning_chunks and first_token is None and on_text is None:
        print(")", file=sys.stderr, flush=True)  # thought but produced no answer text
    if stop is None:
        raise DeskError("Stream ended without a completion event; displayed draft is incomplete.")
    if not {"inputTokens", "outputTokens"} <= usage.keys():
        raise DeskError("Stream ended without reported token usage; displayed draft was not accepted.")
    if any(type(usage.get(key)) is not int or usage[key] < 0 for key in ("inputTokens", "outputTokens")):
        raise DeskError("Draft rejected: missing or invalid stream usage; not saved.")
    if tools or stop == "tool_use":
        if stop != "tool_use" or not tools or not all(tool["complete"] for tool in tools.values()):
            raise DeskError("The skill request was incomplete; no workflow was run. Please try again.")
        parsed = []
        for tool in tools.values():
            try:
                # Bedrock can complete a zero-parameter tool with an empty input
                # delta rather than "{}". Required fields are still validated by
                # each typed workflow before execution; malformed JSON still fails.
                value = json.loads(tool["input"].strip() or "{}")
                if not isinstance(value, dict) or not tool.get("name") or not tool.get("toolUseId"):
                    raise ValueError("Invalid tool arguments.")
            except (ValueError, TypeError) as exc:
                raise DeskError("The model returned invalid skill arguments; no workflow was run.") from exc
            parsed.append({"name": tool["name"], "toolUseId": tool["toolUseId"], "input": value})
        tool_uses.extend(parsed)
    if on_text is None:
        print()
    return "".join(parts).strip(), usage, time.perf_counter() - start, first_token, stop


def stream_model(client, model, messages, temperature, max_tokens, system_prompt, *, tool_config=None, tool_uses=None, on_text=None):
    """Streaming Converse call with the same retry rules as call_model.

    Returns (text, usage, latency_s, first_token_s, attempts, stop_reason).
    """
    inference = {"maxTokens": max_tokens}
    if temperature is not None:
        inference["temperature"] = temperature

    last = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        start = time.perf_counter()
        observed = False
        try:
            _simulate_failure()
            def observe_usage(usage, first_token):
                nonlocal observed
                if not {"inputTokens", "outputTokens"} <= usage.keys():
                    return
                observed = True
                note_response(usage, started=start, first_token=first_token, attempts=1)
            resp = client.converse_stream(
                modelId=model,
                system=[{"text": system_prompt}],
                messages=messages,
                inferenceConfig=inference,
                **({"toolConfig": tool_config} if tool_config is not None else {}),
            )
            try:
                text, usage, latency, first_token, stop = _render_stream(resp["stream"], start, tool_uses=tool_uses,
                    on_text=on_text, on_usage=observe_usage)
            except (DeskError, KeyboardInterrupt):
                if not observed:
                    note_failure(1)
                raise
            finally:
                close = getattr(resp["stream"], "close", None)
                if close is not None:
                    try:
                        close()
                    except (BotoCoreError, ClientError, OSError):
                        # Cleanup failure must not mask the stream error or replay
                        # a response whose text/tool blocks were already received.
                        pass
            if not observed:
                note_response(usage, started=start, first_token=first_token, attempts=1)
            return text, usage, latency, first_token, attempt, stop
        except ClientError as exc:
            if not observed:
                note_failure(1)
            code = exc.response.get("Error", {}).get("Code", "")
            if not _is_retryable_code(code):
                raise DeskError(f"Request failed (not retryable): {_describe(exc)}") from exc
            last = exc
        except (ReadTimeoutError, ConnectTimeoutError, EndpointConnectionError) as exc:
            if not observed:
                note_failure(1)
            last = exc

        if attempt < MAX_ATTEMPTS:
            delay = BASE_DELAY_S * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(
                f"[attempt {attempt}/{MAX_ATTEMPTS} failed: {_describe(last)}; retrying in {delay:.1f}s]",
                file=sys.stderr,
            )
            time.sleep(delay)

    raise DeskError(
        f"Giving up after {MAX_ATTEMPTS} attempts. Last error: {_describe(last)}. "
        "Check your network and AWS credentials, or wait a minute if you are being rate limited."
    )


def supports_agent_cache(model):
    """Only the researched exact model ID, optionally in a profile/ARN and version."""
    return isinstance(model, str) and re.search(
        r'(?:^|[./:])anthropic\.claude-sonnet-5-5(?::[0-9]+)?$', model) is not None


def native_replay_messages(messages, model, *, preserve_reasoning=False):
    """Kimi's Converse adapter rejects prior reasoning; other replay stays exact."""
    if preserve_reasoning is True or not isinstance(model, str) or not re.search(r'(?:^|[./:])moonshotai\.kimi-k3\.1(?::[0-9]+)?$', model):
        return messages
    from copy import deepcopy
    prepared = deepcopy(messages)
    for message in prepared:
        message['content'] = [b for b in message['content'] if 'reasoningContent' not in b]
        if not message['content']:
            raise DeskError('Kimi replay would contain an empty message after removing prior reasoning; no request sent.')
    return prepared


def stream_tool_turn(client, model, messages, max_tokens, system_prompt, *, tool_config,
                     temperature=None, on_text=None, deadline_monotonic=None, on_request=None,
                     model_fields=None, prompt_cache=False):
    """One SDK request, no hidden retry; retain native replay blocks including signatures.

    Deliberately separate from the established chat/skill stream contract. Reasoning
    stays in ephemeral replay memory, never in tool logs or canonical session text.
    """
    started = time.perf_counter()
    inference = {"maxTokens": max_tokens}
    if temperature is not None:
        inference["temperature"] = temperature
    stream = None
    observed = False
    blocks = {}
    usage = None
    try:
        system = [{"text": system_prompt}]
        if prompt_cache:
            # Explicit Converse cache support verified for this model; no fallback.
            if not supports_agent_cache(model):
                raise DeskError('Explicit agent caching currently supports only Sonnet 5.5; no model substitution.')
            from copy import deepcopy
            system.append({'cachePoint': {'type': 'default'}})
            tool_config = deepcopy(tool_config)
            tool_config['tools'].append({'cachePoint': {'type': 'default'}})
        if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
            raise DeskError('Agent deadline reached before native request.')
        prepared_messages = native_replay_messages(messages, model,preserve_reasoning=getattr(client,'preserve_reasoning_replay',False) is True)
        if on_request is not None: on_request()
        response = client.converse_stream(modelId=model, messages=prepared_messages,
            system=system, toolConfig=tool_config, inferenceConfig=inference,
            **({'additionalModelRequestFields': model_fields} if model_fields is not None else {}))
        stream = response['stream']
        blocks, closed, stop, usage = {}, set(), None, None
        for event in stream:
            if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
                raise DeskError('Agent deadline reached while receiving native response.')
            if stop is not None and any(key in event for key in ('messageStart', 'contentBlockStart', 'contentBlockDelta', 'contentBlockStop')):
                raise DeskError('Response content arrived after message completion.')
            if any(key.endswith('Exception') for key in event):
                raise DeskError("The tool response stream failed; no completion was accepted.")
            if 'messageStart' in event:
                if event['messageStart'].get('role') != 'assistant':
                    raise DeskError('Unexpected response role.')
            elif 'contentBlockStart' in event:
                b = event['contentBlockStart']; index = b['contentBlockIndex']
                start = b['start']
                if index in blocks or set(start) != {'toolUse'}:
                    raise DeskError('Malformed tool block start.')
                blocks[index] = {'toolUse': {**start['toolUse'], 'input': ''}}
            elif 'contentBlockDelta' in event:
                b = event['contentBlockDelta']; index = b['contentBlockIndex']; delta = b['delta']
                if index in closed or len(delta) != 1:
                    raise DeskError('Malformed response block delta.')
                target = blocks.setdefault(index, {})
                if 'text' in delta:
                    if target and set(target) != {'text'}: raise DeskError('Mixed response block types.')
                    target['text'] = target.get('text', '') + delta['text']
                    if on_text is not None: on_text(delta['text'])
                elif 'toolUse' in delta:
                    if set(target) != {'toolUse'}: raise DeskError('Tool input lacks a start block.')
                    target['toolUse']['input'] += delta['toolUse']['input']
                elif 'reasoningContent' in delta:
                    if target and set(target) != {'reasoningContent'}: raise DeskError('Mixed reasoning block types.')
                    reasoning = target.setdefault('reasoningContent', {})
                    for key, value in delta['reasoningContent'].items():
                        if key == 'redactedContent': reasoning[key] = reasoning.get(key, b'') + value
                        elif key in {'text', 'signature'}:
                            text = reasoning.setdefault('reasoningText', {})
                            text[key] = text.get(key, '') + value
                        else: raise DeskError('Unsupported reasoning block.')
                else:
                    raise DeskError('Unsupported response content; no replay or completion accepted.')
            elif 'contentBlockStop' in event:
                index = event['contentBlockStop']['contentBlockIndex']
                if index not in blocks or index in closed: raise DeskError('Malformed block completion.')
                closed.add(index)
            elif 'messageStop' in event:
                if stop is not None: raise DeskError('Duplicate response completion.')
                stop = event['messageStop']['stopReason']
            elif 'metadata' in event:
                if usage is not None: raise DeskError('Duplicate response usage event.')
                usage = event['metadata'].get('usage', {})
                if not {'inputTokens', 'outputTokens'} <= usage.keys(): raise DeskError('Missing tool-response token usage.')
                if any(type(usage.get(key, 0)) is not int or usage.get(key, 0) < 0 for key in ('inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheWriteInputTokens')):
                    raise DeskError('Invalid tool-response token usage; no tool selection accepted.')
                note_response(usage, started=started, attempts=1)
                observed = True
        if stop not in {'end_turn', 'tool_use'} or not blocks or set(blocks) != closed or usage is None:
            raise DeskError('Incomplete tool response; displayed draft was not accepted.')
        content = [blocks[i] for i in sorted(blocks)]
        def json_object(pairs):
            value = {}
            for key, item in pairs:
                if key in value: raise ValueError('duplicate JSON key')
                value[key] = item
            return value
        for block in content:
            if 'toolUse' in block:
                try:
                    block['toolUse']['input'] = json.loads(block['toolUse']['input'].strip() or '{}',
                        object_pairs_hook=json_object,
                        parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
                except (ValueError, TypeError) as exc:
                    raise DeskError('Malformed tool JSON; no tools executed.') from exc
        tools = [b['toolUse'] for b in content if 'toolUse' in b]
        if bool(tools) != (stop == 'tool_use'):
            raise DeskError('Tool calls and stop reason disagree.')
        return {"message": {"role": "assistant", "content": content}, "usage": usage,
                "stop": stop, "elapsed_s": time.perf_counter()-started}
    except DeskError as exc:
        exc.response_usage = usage
        exc.tool_requests = [{'call_id': b['toolUse'].get('toolUseId'), 'tool': b['toolUse'].get('name')}
                             for b in blocks.values() if 'toolUse' in b]
        raise
    except (BotoCoreError, ClientError, KeyError, TypeError, ValueError) as exc:
        raise DeskError('Tool provider request/protocol failed; no retry or alternate model was used.') from exc
    finally:
        if stream is not None:
            close = getattr(stream, 'close', None)
            if close:
                try:
                    close()
                except (BotoCoreError, ClientError, OSError):
                    # Preserve the accepted response or original protocol error.
                    # Cleanup must not hide requested calls or skip accounting.
                    pass
        if not observed: note_failure(1)


def configured_prices():
    names = ("DESK_PRICE_IN", "DESK_PRICE_OUT", "DESK_PRICE_CACHE_READ", "DESK_PRICE_CACHE_WRITE")
    prices = []
    try:
        for name in names:
            value = os.environ.get(name)
            price = Decimal(value) if value not in (None, "") else None
            if price is not None and (not price.is_finite() or price < 0):
                raise ValueError("finite nonnegative prices required")
            prices.append(price)
    except (InvalidOperation, ValueError):
        raise DeskError("DESK_PRICE_IN / OUT / CACHE_READ / CACHE_WRITE must be finite nonnegative USD rates per million tokens.") from None
    return tuple(prices) if all(p is not None for p in prices[:2]) else None

def estimate_cost(usage):
    prices = configured_prices()
    if prices is None:
        return "n/a (set DESK_PRICE_IN / DESK_PRICE_OUT, USD per 1M tokens)"
    # Bedrock inputTokens excludes the separately reported cached token counters.
    counters = tuple(usage.get(key, 0) for key in
                     ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheWriteInputTokens"))
    if any(type(count) is not int or count < 0 for count in counters):
        raise DeskError("Reported token counters must be nonnegative integers.")
    if any(count and price is None for count, price in zip(counters, prices)):
        return "n/a (set DESK_PRICE_CACHE_READ / DESK_PRICE_CACHE_WRITE for reported cached tokens)"
    cost = sum((count * price for count, price in zip(counters, prices) if count), Decimal(0)) / Decimal(1_000_000)
    return f"${cost:.6f}"

def positive_integer(name, default):
    try:
        value = int(os.environ.get(name, default))
        if value <= 0:
            raise ValueError()
        return value
    except ValueError:
        raise DeskError(f"{name} must be a positive integer.") from None

def validate_options(temperature):
    if temperature is not None and (not math.isfinite(temperature) or not 0 <= temperature <= 1):
        raise DeskError("Temperature must be finite and between 0 and 1.")
    configured_prices()


def call_structured_model(client, model, messages, schema, max_tokens, system_prompt,
                          *, schema_name="order_request"):
    """One native-schema response, with at most MAX_ATTEMPTS transport attempts.

    Reuses the existing client, retry codes and backoff policy. No JSON prompt
    fallback: an unsupported SDK/model/schema is an explicit review outcome.
    """
    shape = client.meta.service_model.operation_model("Converse").input_shape
    if "outputConfig" not in shape.members:
        raise StructuredRequestError(
            "Installed Bedrock SDK lacks outputConfig; install requirements.txt.",
            attempts=0, code="UnsupportedSDK", category="capability_error",
        )
    for attempt in range(1, MAX_ATTEMPTS + 1):
        start = time.perf_counter()
        try:
            _simulate_failure()
            response = client.converse(
                modelId=model,
                system=[{"text": system_prompt}],
                messages=messages,
                inferenceConfig={"maxTokens": max_tokens},
                outputConfig={"textFormat": {
                    "type": "json_schema",
                    "structure": {"jsonSchema": {
                        "name": schema_name,
                        "description": "Schema-constrained email extraction or source verification",
                        "schema": json.dumps(schema),
                    }},
                }},
            )
            note_response(response.get("usage", {}), started=start, attempts=1)
            return {
                "raw_text": "".join(
                    block["text"] for block in response.get("output", {}).get("message", {}).get("content", [])
                    if "text" in block
                ),
                "stop_reason": response.get("stopReason"),
                "usage": response.get("usage", {}),
                "transport_attempts": attempt,
                "latency_s": round(time.perf_counter() - start, 3),
                "request_id": response.get("ResponseMetadata", {}).get("RequestId"),
            }
        except (ClientError, BotoCoreError) as exc:
            note_failure(1)
            code = exc.response.get("Error", {}).get("Code", "ClientError") if isinstance(exc, ClientError) else type(exc).__name__
            retryable = _is_retryable_code(code) or isinstance(
                exc, (ReadTimeoutError, ConnectTimeoutError, EndpointConnectionError)
            )
            if not retryable or attempt == MAX_ATTEMPTS:
                category = "capability_error" if code.casefold() in {"validationexception", "paramvalidationerror"} else "provider_error"
                raise StructuredRequestError(
                    f"Native Bedrock request failed: {_describe(exc)}",
                    attempts=attempt, code=code, category=category,
                ) from exc
            delay = BASE_DELAY_S * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(f"[structured request {attempt}/{MAX_ATTEMPTS} failed: {code}; retrying in {delay:.1f}s]", file=sys.stderr)
            time.sleep(delay)
