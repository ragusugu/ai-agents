"""Offline regression checks for Bedrock errors; never creates an AWS client."""

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import desk
import model
import presentation as ui
import session
from botocore.exceptions import ClientError, ReadTimeoutError
from telemetry import conversation_turn

USAGE = {"inputTokens": 7, "outputTokens": 4}
TRANSIENT = sorted(model.RETRYABLE_CODES)
PERMANENT = ["AccessDeniedException", "ValidationException", "ExpiredTokenException",
             "UnrecognizedClientException", "ResourceNotFoundException", "UnknownException"]


def error(code="serviceUnavailableException"):
    return ClientError({"Error": {"Code": code, "Message": "offline fixture"}}, "ConverseStream")


def delta(text):
    return {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": text}}}


def modeled(code="serviceUnavailableException"):
    return {code: {"message": "offline fixture"}}


def finish(text="Hello"):
    return [delta(text), {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "end_turn"}},
            {"metadata": {"usage": dict(USAGE)}}]


def tool_start():
    return {"contentBlockStart": {"contentBlockIndex": 0, "start": {
        "toolUse": {"toolUseId": "fixture", "name": "structured_output"}}}}


class Events:
    def __init__(self, events):
        self.events, self.closed = events, False

    def __iter__(self):
        for event in self.events:
            if isinstance(event, BaseException):
                raise event
            yield event

    def close(self):
        self.closed = True


def client_for(*outcomes):
    client = Mock()
    client.converse_stream.side_effect = [
        item if isinstance(item, BaseException) else {"stream": item} for item in outcomes]
    client.converse.side_effect = outcomes
    client.meta.service_model.operation_model.return_value.input_shape.members = {"outputConfig": 1}
    return client


def response():
    return {"output": {"message": {"content": [{"text": "Hello"}]}},
            "usage": dict(USAGE), "stopReason": "end_turn"}


def invoke(kind, client, **kwargs):
    if kind == "sync":
        return model.call_model(client, "fixture-model", "hi", None, 200)
    if kind == "structured":
        return model.call_structured_model(client, "fixture-model", [], {}, 200, "fixture")
    return model.stream_model(client, "fixture-model", [], None, 200, "fixture", **kwargs)


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for target in ("boto3.client", "boto3.Session.client", "socket.socket.connect",
                       "socket.create_connection"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("Network/AWS forbidden")))
        self.stack.enter_context(patch.dict(os.environ, {
            "DESK_SIMULATE": "", "DESK_MODEL": "fixture-model",
            "DESK_CHAT_MODEL": "fixture-model", "DESK_AWS_ACCOUNT": "original",
        }))
        self.sleep = self.stack.enter_context(patch.object(model.time, "sleep"))
        self.stack.enter_context(patch.object(model.random, "uniform", return_value=0))
        self.output = io.StringIO()
        self.stack.enter_context(contextlib.redirect_stdout(self.output))
        self.stack.enter_context(contextlib.redirect_stderr(self.output))

    def assert_metrics(self, turn, attempts, *, incomplete=True, usage=None):
        self.assertEqual(turn.attempts, attempts)
        self.assertEqual(turn.usage_incomplete, incomplete)
        self.assertEqual(turn.usage["inputTokens"], (usage or {}).get("inputTokens", 0))
        self.assertEqual(turn.usage["outputTokens"], (usage or {}).get("outputTokens", 0))

    def check_transients(self, kind, *, event=False):
        for canonical in TRANSIENT:
            for code in (canonical, canonical[0].lower() + canonical[1:], canonical.upper()):
                with self.subTest(kind=kind, code=code, event=event):
                    first = Events([modeled(code)]) if event else error(code)
                    last = Events(finish()) if kind == "stream" else response()
                    client = client_for(first, last)
                    chunks = []
                    with conversation_turn() as (turn, _):
                        result = invoke(kind, client, **({"on_text": chunks.append} if kind == "stream" else {}))
                    calls = client.converse_stream if kind == "stream" else client.converse
                    self.assertEqual(calls.call_count, 2)
                    self.assertEqual(calls.call_args_list[0], calls.call_args_list[1])
                    self.assert_metrics(turn, 2, usage=USAGE)
                    if kind == "stream":
                        self.assertEqual(result[4], 2)
                        self.assertEqual(chunks, ["Hello"])
                        self.assertTrue(last.closed)
                        if event:
                            self.assertTrue(first.closed)
                    elif kind == "structured":
                        self.assertEqual(result["transport_attempts"], 2)
                    else:
                        self.assertEqual(result[3], 2)

    def test_sync_transient_casing(self):
        self.check_transients("sync")

    def test_structured_transient_casing(self):
        self.check_transients("structured")

    def test_stream_request_transient_casing(self):
        self.check_transients("stream")

    def test_stream_modeled_transient_casing(self):
        self.check_transients("stream", event=True)

    def test_exhaustion_is_bounded_and_counts_each_attempt_once(self):
        for kind in ("sync", "structured", "stream", "event"):
            with self.subTest(kind=kind):
                self.sleep.reset_mock()
                events = [Events([modeled()]) for _ in range(model.MAX_ATTEMPTS)]
                client = client_for(*(events if kind == "event" else [error()] * model.MAX_ATTEMPTS))
                with conversation_turn() as (turn, _), self.assertRaises(model.DeskError):
                    invoke("stream" if kind == "event" else kind, client)
                calls = client.converse_stream if kind in ("event", "stream") else client.converse
                self.assertEqual(calls.call_count, model.MAX_ATTEMPTS)
                self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [1.0, 2.0])
                self.assert_metrics(turn, model.MAX_ATTEMPTS)
                if kind == "event":
                    self.assertTrue(all(event.closed for event in events))

    def test_auth_validation_unknown_errors_are_never_retried(self):
        for canonical in PERMANENT:
            for code in (canonical, canonical[0].lower() + canonical[1:]):
                for kind in ("sync", "structured", "stream", "event"):
                    with self.subTest(code=code, kind=kind):
                        self.sleep.reset_mock()
                        events = Events([modeled(code)])
                        client = client_for(events if kind == "event" else error(code))
                        with conversation_turn() as (turn, _), self.assertRaises(model.DeskError) as caught:
                            invoke("stream" if kind == "event" else kind, client)
                        calls = client.converse_stream if kind in ("stream", "event") else client.converse
                        self.assertEqual(calls.call_count, 1)
                        self.sleep.assert_not_called()
                        self.assert_metrics(turn, 1)
                        if kind == "structured" and code.casefold() == "validationexception":
                            self.assertEqual(caught.exception.category, "capability_error")

    def test_thinking_before_temporary_failure_is_safe_to_retry(self):
        thinking = {"contentBlockDelta": {"contentBlockIndex": 0,
                    "delta": {"reasoningContent": {"text": "private fixture reasoning"}}}}
        first, last = Events([thinking, modeled()]), Events(finish())
        client = client_for(first, last)
        result = invoke("stream", client)
        self.assertEqual(result[0], "Hello")
        self.assertEqual(client.converse_stream.call_count, 2)
        self.assertTrue(first.closed and last.closed)
        self.assertIn("(thinking)", self.output.getvalue())
        self.assertNotIn("private fixture reasoning", self.output.getvalue())
        self.assertEqual(self.output.getvalue().count("Hello"), 1)

    def test_timeout_before_output_retries_in_each_path(self):
        for kind in ("sync", "structured", "stream"):
            with self.subTest(kind=kind):
                last = Events(finish()) if kind == "stream" else response()
                client = client_for(ReadTimeoutError(endpoint_url="offline"), last)
                with conversation_turn() as (turn, _):
                    invoke(kind, client)
                self.assert_metrics(turn, 2, usage=USAGE)

    def test_midstream_timeout_before_output_closes_before_retry(self):
        first, last = Events([ReadTimeoutError(endpoint_url="offline")]), Events(finish())
        def second(**kwargs):
            self.assertTrue(first.closed)
            return {"stream": last}
        client = client_for(first)
        def request(**kwargs):
            return {"stream": first} if client.converse_stream.call_count == 1 else second(**kwargs)
        client.converse_stream.side_effect = request
        result = invoke("stream", client)
        self.assertEqual(result[4], 2)
        self.assertTrue(last.closed)

    def test_visible_partial_answer_never_replayed(self):
        for fail in (modeled(), error(), ReadTimeoutError(endpoint_url="offline")):
            for callback in (False, True):
                with self.subTest(fail=type(fail).__name__, callback=callback):
                    self.output.seek(0); self.output.truncate()
                    self.sleep.reset_mock()
                    events = Events([delta("Partial reply"), fail])
                    client, chunks = client_for(events, Events(finish())), []
                    with conversation_turn() as (turn, _), self.assertRaisesRegex(model.DeskError, "not saved"):
                        invoke("stream", client, on_text=chunks.append if callback else None)
                    self.assertEqual(client.converse_stream.call_count, 1)
                    self.sleep.assert_not_called()
                    self.assertTrue(events.closed)
                    self.assert_metrics(turn, 1)
                    self.assertEqual(chunks if callback else self.output.getvalue().count("Partial reply"),
                                     ["Partial reply"] if callback else 1)

    def test_partial_and_completed_tool_blocks_are_not_replayed_or_published(self):
        stages = [[], [{"contentBlockDelta": {"contentBlockIndex": 0,
                    "delta": {"toolUse": {"input": '{"source":'}}}}],
                  [{"contentBlockDelta": {"contentBlockIndex": 0,
                    "delta": {"toolUse": {"input": "{}"}}}},
                   {"contentBlockStop": {"contentBlockIndex": 0}}]]
        for stage in stages:
            for fail in (modeled(), error(), ReadTimeoutError(endpoint_url="offline")):
                with self.subTest(stage=stage, fail=type(fail).__name__):
                    self.sleep.reset_mock()
                    events = Events([tool_start(), *stage, fail])
                    client, tools = client_for(events, Events(finish())), []
                    with conversation_turn() as (turn, _), self.assertRaisesRegex(model.DeskError, "no workflow was run"):
                        invoke("stream", client, tool_uses=tools)
                    self.assertEqual(client.converse_stream.call_count, 1)
                    self.assertEqual(tools, [])
                    self.assertTrue(events.closed)
                    self.sleep.assert_not_called()
                    self.assert_metrics(turn, 1)

    def test_reported_usage_survives_failure_without_double_counting(self):
        events = Events([delta("Draft"), {"metadata": {"usage": USAGE}}, modeled()])
        with conversation_turn() as (turn, _), self.assertRaises(model.DeskError):
            invoke("stream", client_for(events))
        self.assert_metrics(turn, 1, incomplete=False, usage=USAGE)
        self.assertTrue(events.closed)

    def test_interrupt_closes_without_retry(self):
        events = Events([delta("Draft"), KeyboardInterrupt()])
        client = client_for(events)
        with conversation_turn() as (turn, _), self.assertRaises(KeyboardInterrupt):
            invoke("stream", client)
        self.assert_metrics(turn, 1)
        self.assertTrue(events.closed)
        self.assertEqual(client.converse_stream.call_count, 1)
        self.sleep.assert_not_called()

    def test_close_failure_does_not_replay_a_completed_response_or_mask_failure(self):
        for failed in (False, True):
            with self.subTest(failed=failed):
                events = Events([delta("Draft"), modeled()] if failed else finish())
                events.close = Mock(side_effect=ReadTimeoutError(endpoint_url="offline"))
                client = client_for(events)
                chunks = []
                if failed:
                    with self.assertRaisesRegex(model.DeskError, "not saved"):
                        invoke("stream", client, on_text=chunks.append)
                else:
                    result = invoke("stream", client, on_text=chunks.append)
                    self.assertEqual(result[0], "Hello")
                events.close.assert_called_once()
                self.assertEqual(client.converse_stream.call_count, 1)
                self.assertEqual(chunks, ["Draft"] if failed else ["Hello"])

    def test_missing_usage_or_stop_is_rejected_without_retry(self):
        for tail in ([], [{"messageStop": {"stopReason": "end_turn"}}],
                     [{"metadata": {"usage": USAGE}}]):
            with self.subTest(tail=tail):
                events = Events([delta("Draft"), *tail])
                client = client_for(events)
                with self.assertRaises(model.DeskError):
                    invoke("stream", client)
                self.assertEqual(client.converse_stream.call_count, 1)
                self.assertTrue(events.closed)

    def chat(self, client, inputs):
        directory = ROOT / ".desk" / "test-runs"
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as folder:
            lines = iter([*inputs, "/save retry-fixture", "/exit"])
            with patch("chat_commands.chat_reader", return_value=lambda _: next(lines)), \
                 patch.object(desk, "make_client", return_value=client), \
                 patch.object(session, "SAVE_DIR", folder):
                desk.cmd_chat(desk.build_parser().parse_args(["chat", "--model", "fixture-model"]))
            return json.loads((Path(folder) / "retry-fixture.json").read_text(encoding="utf-8"))

    def test_plain_chat_failure_requires_new_turn_before_accepted_exchange(self):
        client = client_for(error(), Events(finish("Hello there")))
        saved = self.chat(client, ["hi", "hi again"])
        self.assertEqual(saved["messages"], [
            {"role": "user", "content": [{"text": "hi again"}]},
            {"role": "assistant", "content": [{"text": "Hello there"}]}])
        self.assertEqual(client.converse_stream.call_count, 2)
        self.assertNotEqual(client.converse_stream.call_args_list[0].kwargs["messages"],
                            client.converse_stream.call_args_list[1].kwargs["messages"])
        self.assertEqual((saved["total_in"], saved["total_out"]), (7, 4))
        self.assertEqual(self.output.getvalue().count("Hello there"), 1)
        self.assertIn("failed-request usage unavailable", self.output.getvalue())

    def test_failed_chat_draft_is_excluded_from_saved_and_next_request_history(self):
        first, second = Events([delta("Rejected draft"), modeled()]), Events(finish("Accepted"))
        requests = []
        def request(**kwargs):
            requests.append(copy.deepcopy(kwargs))
            return {"stream": first if len(requests) == 1 else second}
        client = client_for()
        client.converse_stream.side_effect = request
        saved = self.chat(client, ["hi", "try again"])
        self.assertEqual(requests[1]["messages"], [{"role": "user", "content": [{"text": "try again"}]}])
        self.assertEqual([row["content"][0]["text"] for row in saved["messages"]], ["try again", "Accepted"])
        self.assertIn("not saved", self.output.getvalue())
        self.assertEqual(self.output.getvalue().count("Rejected draft"), 1)
        self.assertTrue(first.closed and second.closed)

    def test_chat_provider_error_never_retries_or_saves_successful_turn(self):
        client = client_for(*[error() for _ in range(model.MAX_ATTEMPTS)])
        saved = self.chat(client, ["hi"])
        self.assertEqual(saved["messages"], [])
        self.assertEqual((saved["total_in"], saved["total_out"]), (0, 0))
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertIn("no retry or alternate model", self.output.getvalue())
        self.assertIn("failed-request usage unavailable", self.output.getvalue())

    def test_direct_ask_retries_early_modeled_failure(self):
        first, second = Events([modeled()]), Events(finish("Hello ask"))
        client = client_for(first, second)
        with patch.object(desk, "make_client", return_value=client):
            code, result = desk._dispatch_cli(["ask", "--direct", "--no-rag", "hi", "--model", "fixture-model"])
        self.assertEqual(code, 0)
        self.assertEqual(result["text"], "Hello ask")
        self.assertEqual(client.converse_stream.call_count, 2)
        self.assertEqual(self.output.getvalue().count("Hello ask"), 1)
        self.assertTrue(first.closed and second.closed)

    def test_ask_failed_draft_not_saved_in_session(self):
        state = dict(model="fixture-model", messages=[], total_in=0, total_out=0, history_limit=64000)
        events = Events([delta("Rejected ask"), modeled()])
        client = client_for(events)
        with patch.object(desk, "make_client", return_value=client), ui.turn_details(state):
            desk.handle_command("/ask --no-rag hi", state)
        self.assertEqual(state["messages"], [])
        self.assertEqual(client.converse_stream.call_count, 1)
        self.assertEqual(self.output.getvalue().count("Rejected ask"), 1)
        self.assertIn("not saved", self.output.getvalue())
        self.assertTrue(events.closed)


if __name__ == "__main__":
    unittest.main()
