"""Native tool stream cleanup never masks acceptance, audit data or usage."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import model
from telemetry import conversation_turn


class NativeStreamCleanupTests(unittest.TestCase):
    def invoke(self, events):
        stream = SimpleNamespace(close=Mock(side_effect=OSError("offline cleanup failure")))
        client = Mock()
        client.converse_stream.return_value = {"stream": stream}
        # An iterable with a failing close method models an SDK transport teardown.
        stream_type = type("Events", (), {"__iter__": lambda self: iter(events), "close": stream.close})
        client.converse_stream.return_value["stream"] = stream_type()
        with patch("boto3.client", side_effect=AssertionError("NO INFERENCE")), patch("boto3.session.Session.client", side_effect=AssertionError("NO INFERENCE")):
            result = model.stream_tool_turn(client, "offline", [], 100, "test", tool_config={})
        return result, client, stream

    def test_accepted_response_survives_cleanup_failure_without_retry(self):
        events = [
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "Done"}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "end_turn"}},
            {"metadata": {"usage": {"inputTokens": 7, "outputTokens": 4}}},
        ]
        with conversation_turn() as (turn, _):
            result, client, stream = self.invoke(events)
        self.assertEqual(result["message"]["content"], [{"text": "Done"}])
        self.assertEqual(client.converse_stream.call_count, 1)
        stream.close.assert_called_once()
        self.assertEqual(turn.attempts, 1)
        self.assertFalse(turn.usage_incomplete)

    def test_provider_error_survives_cleanup_and_counts_failed_attempt(self):
        with conversation_turn() as (turn, _), self.assertRaisesRegex(model.DeskError, "stream failed"):
            self.invoke([{"serviceUnavailableException": {"message": "offline"}}])
        self.assertEqual(turn.attempts, 1)
        self.assertTrue(turn.usage_incomplete)

    def test_incomplete_call_keeps_audit_identity_after_cleanup_failure(self):
        events = [{"contentBlockStart": {"contentBlockIndex": 0, "start": {
            "toolUse": {"name": "calculate", "toolUseId": "call-1"}}}}]
        with self.assertRaisesRegex(model.DeskError, "Incomplete tool response") as caught:
            self.invoke(events)
        self.assertEqual(caught.exception.tool_requests, [{"call_id": "call-1", "tool": "calculate"}])


if __name__ == "__main__":
    unittest.main()
