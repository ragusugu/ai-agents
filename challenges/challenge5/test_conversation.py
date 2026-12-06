"""Native event streams exercise chat dispatch; no real AWS request is allowed."""

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import chat_commands
import desk
import presentation as ui
import session
from advanced_rag.retrieval import RetrievalResult
from model import DeskError
from naive_rag.retrieval import RetrievedChunk


class Events:
    def __init__(self, events):
        self.events, self.closed = events, False

    def __iter__(self):
        yield from self.events

    def close(self):
        self.closed = True


def delta(text):
    return {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": text}}}


def text_events(text, *, stop="end_turn"):
    return Events([delta(text), {"contentBlockStop": {"contentBlockIndex": 0}}, {"messageStop": {"stopReason": stop}},
                   {"metadata": {"usage": {"inputTokens": 7, "outputTokens": 4}}}])


def select(name="answer_documents", arguments=None):
    # Actual Sonnet/Bedrock zero-argument call shape observed in the live capture.
    raw = "" if arguments is None else json.dumps(arguments)
    return Events([
        {"contentBlockStart": {"contentBlockIndex": 0, "start": {"toolUse": {"toolUseId": "fixture", "name": name}}}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"toolUse": {"input": raw}}}},
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "tool_use"}},
        {"metadata": {"usage": {"inputTokens": 10, "outputTokens": 2}}},
    ])


class Client:
    def __init__(self, events=(), rewrites=()):
        self.events, self.rewrites = iter(events), iter(rewrites)
        self.calls, self.rewrite_calls, self.streams = [], [], []

    def converse_stream(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        try:
            stream = next(self.events)
        except StopIteration as exc:
            raise desk.DeskError("Controlled SDK fixture has no further response; no live fallback.") from exc
        self.streams.append(stream)
        return {"stream": stream}

    def converse(self, **kwargs):
        self.rewrite_calls.append(copy.deepcopy(kwargs))
        query = next(self.rewrites)
        return {"output": {"message": {"content": [{"text": json.dumps({"query": query, "clarification": None})}]}},
                "usage": {"inputTokens": 3, "outputTokens": 1}, "stopReason": "end_turn"}


class ConversationTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / ".desk" / "test-runs"
        folder.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(prefix="conversation-", dir=folder)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        # Both SDK factories are guarded, including boto3 Session's path.
        for target in ("boto3.client", "boto3.session.Session.client"):
            guard = patch(target, side_effect=AssertionError("LIVE AWS IS FORBIDDEN IN THIS TEST"))
            guard.start()
            self.addCleanup(guard.stop)
        config = patch.dict(os.environ, {"DESK_AWS_ACCOUNT": "auto", "DESK_CHAT_ACCOUNT": "original",
            "DESK_TASK_ACCOUNT": "sugan", "DESK_MODEL": "fixture-chat", "DESK_SUGAN_MODEL": "fixture-task",
            "DESK_SUGAN_AWS_PROFILE": "fixture-profile", "DESK_HISTORY_TOKENS": "64000"})
        config.start()
        self.addCleanup(config.stop)
        self.chunk = RetrievedChunk("returns.md#1", "returns.md", 1, .8, "Returns: 45 days. Bulk approval required.")

    def retrieval(self, question, **kwargs):
        return RetrievalResult([self.chunk], {"original": question, "query": question, "selected": [self.chunk.chunk_id]},
                               {"inputTokens": 0, "outputTokens": 0})

    def chat(self, inputs, selector, answer=None, retrieval=None, *, limit=None):
        commands, probes = [], []
        for index, value in enumerate(inputs):
            commands.append(value)
            if not value.startswith('/') or value.startswith('/ask '):
                name = f'fixture_probe_{index}'
                commands.append('/save '+name)
                probes.append(name)
        iterator, output = iter(commands + ["/exit"]), io.StringIO()
        answer = answer or Client()
        states, purposes = [], []
        def factory(**kwargs):
            purposes.append(kwargs.get("purpose", "task"))
            return selector if kwargs.get("purpose") == "chat" else answer
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(chat_commands, "chat_reader", return_value=lambda _: next(iterator)))
            stack.enter_context(patch.object(desk, "make_client", side_effect=factory))
            stack.enter_context(patch.object(session, "SAVE_DIR", str(self.base / "save")))
            if limit:
                stack.enter_context(patch.dict(os.environ, {"DESK_HISTORY_TOKENS": str(limit)}))
            if retrieval is not False:
                retrieve = stack.enter_context(patch("advanced_rag.retrieval.retrieve_advanced", side_effect=retrieval or self.retrieval))
            else:
                retrieve = None
            stack.enter_context(contextlib.redirect_stdout(output))
            stack.enter_context(contextlib.redirect_stderr(output))
            desk.cmd_chat(desk.build_parser().parse_args(["chat"]))
            # Inspect actual validated save/load output, independent of the internal
            # callback used by the pre-agent chat architecture.
            previous = []
            for name in probes:
                saved = session.load_session(name) if (self.base/'save'/f'{name}.json').exists() else None
                if saved and saved['messages'] and saved['messages'] != previous:
                    states.append(saved)
                    previous = saved['messages']
        return output.getvalue(), states, purposes, retrieve

    def test_plain_policy_uses_canonical_task_answer_without_debug_dump(self):
        selector = Client([select()])
        answer = Client([text_events("45 days [returns.md#1]")])
        histories = []
        def retrieve(question, **kwargs):
            histories.append(copy.deepcopy(kwargs["history"]))
            return self.retrieval(question, **kwargs)
        with patch.object(ui, "advanced_retrieval") as debug:
            out, states, purposes, _ = self.chat(["What is our return window?", "/save result"], selector, answer, retrieve)
        debug.assert_not_called()
        self.assertEqual(purposes, ["chat", "task"])
        self.assertEqual(selector.calls[0]["modelId"], "fixture-chat")
        self.assertEqual(answer.calls[0]["modelId"], "fixture-task")
        self.assertEqual(histories, [[]])
        self.assertIn("Streaming draft", out)
        self.assertIn("model fixture-task", out)
        saved = json.loads((self.base / "save/result.json").read_text())
        self.assertEqual((saved["total_in"], saved["total_out"]), (17, 6))
        self.assertEqual(len(saved["messages"]), 2)
        self.assertNotIn("toolUse", json.dumps(saved["messages"]))
        self.assertTrue(all(s.closed for s in selector.streams + answer.streams))

    def test_catalog_identifier_decimal_and_units_stay_in_original_prompt(self):
        self.chunk = RetrievedChunk("catalog.csv#1", "catalog.csv", 1, .9, "MS-VLV-0200 price 18.7500 per box; 2.5 mm")
        question = "MS-VLV-0200 costs 18.7500 per box, and is it 2.5 mm?"
        answer = Client([text_events("18.7500 per box; 2.5 mm [catalog.csv#1]")])
        self.chat([question], Client([select()]), answer)
        prompt = answer.calls[0]["messages"][0]["content"][0]["text"]
        self.assertIn(json.dumps(question), prompt)
        self.assertIn("18.7500", prompt)

    def test_followup_gets_only_prior_successful_history_and_original_question(self):
        seen = []
        def retrieve(question, **kwargs):
            seen.append(copy.deepcopy((question, kwargs["history"])))
            return self.retrieval(question, **kwargs)
        answer = Client([text_events("45 days [returns.md#1]"), text_events("Bulk needs approval [returns.md#1]")])
        self.chat(["Current returns?", "what about for bulk?"], Client([select(), select()]), answer, retrieve)
        self.assertEqual(seen[0][1], [])
        self.assertEqual([m["content"][0]["text"] for m in seen[1][1]], ["Current returns?", "45 days [returns.md#1]"])
        self.assertEqual(seen[1][0], "what about for bulk?")
        self.assertNotIn("what about for bulk?", json.dumps(seen[1][1]))

    def test_greeting_and_ambiguous_reply_do_not_retrieve(self):
        selector = Client([text_events("Hello!"), text_events("Which product do you mean?")])
        _, _, purposes, retrieve = self.chat(["Hi", "What about it?", "/save casual"], selector)
        retrieve.assert_not_called()
        self.assertEqual(purposes, ["chat"])
        saved = json.loads((self.base / "save/casual.json").read_text())
        self.assertEqual(len(saved["messages"]), 4)

    def test_reset_save_load_restores_only_accepted_context(self):
        seen = []
        def retrieve(question, **kwargs):
            seen.append(copy.deepcopy(kwargs["history"]))
            return self.retrieval(question, **kwargs)
        answers = Client([text_events("45 days [returns.md#1]")] * 3)
        self.chat(["Returns?", "/save previous", "/reset", "Bulk?", "/load previous", "Bulk?"],
                  Client([select()] * 3), answers, retrieve)
        self.assertEqual([len(h) for h in seen], [0, 0, 2])
        self.assertEqual(seen[2][0]["content"][0]["text"], "Returns?")

    def test_rejected_citation_does_not_enter_next_rewrite_history(self):
        answer = Client([text_events("bad [invented.md#99]"), text_events("45 days [returns.md#1]")])
        out, states, _, retrieve = self.chat(["Bad question", "Returns?"], Client([select(), select()]), answer)
        self.assertIn("rejected", out)
        self.assertEqual(len(states), 1)
        self.assertEqual(states[0]["messages"][0]["content"][0]["text"], "Returns?")

    def test_rag_text_streams_before_completion_and_reasoning_is_not_saved(self):
        def generate():
            yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"text": "PRIVATE REASONING"}}}}
            yield delta("First ")
            self.assertIn("First ", sys.stdout.getvalue())
            self.assertNotIn("second", sys.stdout.getvalue())
            self.assertNotIn("Conversation details:", sys.stdout.getvalue())
            yield delta("second [returns.md#1]")
            yield {"messageStop": {"stopReason": "end_turn"}}
            yield {"metadata": {"usage": {"inputTokens": 7, "outputTokens": 4}}}
        out, states, _, _ = self.chat(["Returns?"], Client([select()]), Client([Events(generate())]))
        self.assertNotIn("PRIVATE REASONING", out + json.dumps(states))
        self.assertEqual(states[0]["messages"][-1]["content"][0]["text"], "First second [returns.md#1]")

    def test_truncated_empty_and_interrupted_rag_drafts_are_not_saved(self):
        for kind in ("max_tokens", "empty", "interrupt"):
            def interrupted():
                yield delta("partial")
                raise KeyboardInterrupt
            events = (Events(interrupted()) if kind == "interrupt" else text_events("" if kind == "empty" else "partial [returns.md#1]", stop=kind if kind == "max_tokens" else "end_turn"))
            out, states, _, _ = self.chat(["Returns?", "/save rejected"], Client([select()]), Client([events]))
            self.assertEqual(states, [], kind)
            saved = json.loads((self.base / "save/rejected.json").read_text())
            self.assertEqual(saved["messages"], [], kind)
            self.assertIn("not saved", out)

    def test_casual_truncated_reply_rolls_back_trimmed_successful_history(self):
        selector = Client([text_events("First"), text_events("Second"), text_events("x", stop="max_tokens")])
        self.chat(["First", "Second", "Third", "/save trimmed"], selector, limit=4)
        saved = json.loads((self.base / "save/trimmed.json").read_text())
        self.assertEqual([m["content"][0]["text"] for m in saved["messages"]], ["First", "First", "Second", "Second"])

    def test_index_error_is_reported_without_direct_model_fallback(self):
        for reason in ("Advanced index not found", "Advanced index source/provenance integrity check failed"):
            answer = Client()
            out, states, _, _ = self.chat(["Returns?"], Client([select()]), answer,
                                          retrieval=lambda *a, **k: (_ for _ in ()).throw(DeskError(reason)))
            self.assertEqual(states, [])
            self.assertEqual(answer.calls, [])
            self.assertIn(reason, out)

    def test_empty_context_refuses_without_answer_api(self):
        answer = Client()
        out, states, _, _ = self.chat(["Where is my live order?"], Client([select()]), answer,
            retrieval=lambda q, **k: RetrievalResult([], {"query": q}, {"inputTokens": 0, "outputTokens": 0}))
        self.assertEqual(states[0]["messages"][-1]["content"][0]["text"], "not in the documents")
        self.assertEqual(answer.calls, [])

    def test_invalid_rag_arguments_cannot_replace_question_or_model(self):
        _, states, _, retrieve = self.chat(["Returns?"], Client([select(arguments={"question": "changed", "model": "other"})]))
        retrieve.assert_not_called()
        self.assertEqual(states, [])

    def test_empty_native_arguments_do_not_bypass_required_ingest_source(self):
        with patch.object(desk, "_dispatch_cli") as dispatch:
            out, _, _, retrieve = self.chat(["Load policies"], Client([
                select(name="ingest_policies"), text_events("Please specify the Markdown policy file or folder.")]))
        dispatch.assert_not_called()
        retrieve.assert_not_called()
        self.assertIn("specify the Markdown policy", out)

    def test_native_ingest_and_updates_feed_conversational_answers(self):
        from types import SimpleNamespace
        from challenges.challenge4.test_ingest import FakeEmbeddings
        from advanced_rag.local_cross_encoder import PairScores
        from naive_rag.vector_store import PolicyStore

        source = self.base / "meridian.md"
        advanced_db, naive_db = self.base / "advanced", self.base / "naive"
        def stop_test_indexes():
            for directory in (advanced_db, naive_db):
                if (directory / "desk-policies.json").exists():
                    PolicyStore(directory).client._system.stop()
        self.addCleanup(stop_test_indexes)
        naive_db.mkdir()
        sentinel = naive_db / "untouched.txt"
        sentinel.write_text("preserved", encoding="utf-8")
        embedder = FakeEmbeddings()
        embedder.embed_query = lambda question: embedder.embed_documents([question])[0]
        scorer = SimpleNamespace(score_pairs=lambda question, passages: PairScores(
            (1.0,) * len(passages), (10,) * len(passages), {}))
        with patch.dict(os.environ, {"DESK_ADVANCED_DB_DIR": str(advanced_db), "DESK_RAG_DB_DIR": str(naive_db)}), \
             patch("naive_rag.local_embeddings.configured_embeddings", return_value=embedder), \
             patch("advanced_rag.retrieval.configured_embeddings", return_value=embedder), \
             patch("advanced_rag.reranking.configured_reranker", return_value=scorer):
            for days in (45, 60):
                source.write_text(f"# Meridian policy\n\nReturn window: {days} days.\n", encoding="utf-8")
                answer = Client([text_events(f"{days} days [meridian.md#1]")])
                selector = Client([select("ingest_policies", {"source": str(source)}), select()])
                out, states, _, _ = self.chat([f"Load {source}", "/reset", "What is the return window?"],
                                               selector, answer, retrieval=False)
                self.assertEqual(len(states), 2, out)
                prompt = answer.calls[0]["messages"][0]["content"][0]["text"]
                self.assertIn(f"Return window: {days} days.", prompt)
                if days == 60:
                    self.assertNotIn("Return window: 45 days.", prompt)
                self.assertEqual(states[-1]["messages"][-1]["content"][0]["text"], f"{days} days [meridian.md#1]")
        self.assertTrue((advanced_db / "desk-policies.json").is_file())
        self.assertEqual(list(naive_db.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserved")

    def test_original_question_cannot_be_interpreted_as_cli_options(self):
        _, states, _, retrieve = self.chat(["--no-rag"], Client([select()]), Client([text_events("not in the documents")]))
        self.assertEqual(retrieve.call_args.args[0], "--no-rag")

    def test_original_slash_defaults_and_eight_commands_unchanged(self):
        import skill_tools
        from chat_commands import CHAT_COMMANDS
        self.assertEqual(len(CHAT_COMMANDS), 8)
        self.assertEqual(desk.build_parser().parse_args(["ask", "question"]).rag_mode, "naive")
        self.assertEqual(desk.build_parser().parse_args(["ingest", "policy.md"]).rag_mode, "naive")
        self.assertEqual({t["toolSpec"]["name"] for t in skill_tools.tool_config()["tools"]},
                         {"answer_documents", "ingest_policies", "structured_output"})

    @unittest.skipUnless(os.environ.get("DESK_TEST_CACHED_RAG") == "1", "explicit cached CPU integration probe")
    def test_real_cached_retrieval_reranking_and_controlled_followup(self):
        from advanced_rag.retrieval import retrieve_advanced as actual_retrieval
        observed = []
        def retrieve(question, **kwargs):
            history = copy.deepcopy(kwargs.get("history"))
            result = actual_retrieval(question, **kwargs)
            observed.append({"question": question, "history": history, "trace": result.trace,
                             "chunks": [c.__dict__ for c in result.chunks]})
            return result

        owner = self
        class AnswerClient(Client):
            def converse_stream(self, **kwargs):
                self.calls.append(copy.deepcopy(kwargs))
                prompt = kwargs["messages"][0]["content"][0]["text"]
                context = json.loads(prompt.split("<context>\n", 1)[1].split("\n</context>", 1)[0])
                if "MS-VLV-0200" in observed[-1]["question"]:
                    product = next(c for c in context if "MS-VLV-0200" in c["text"])
                    owner.assertIn("unit_price:", product["text"])
                    text = "Controlled catalog fixture: " + product["text"] + " " + product["citation"]
                else:
                    current = next(c for c in context if c["citation"].startswith("[returns-2025-10.md#"))
                    owner.assertFalse(any("returns-2025-01.md" in c["citation"] for c in context))
                    # This probe verifies wiring/source preservation, not new
                    # retrieval labels or an invented answer-quality score.
                    text = "Controlled provider fixture, selected passage: " + current["text"] + " " + current["citation"]
                stream = text_events(text)
                self.streams.append(stream)
                return {"stream": stream}

        answer = AnswerClient(rewrites=["What are the current return conditions for a bulk order?",
                                        "MS-VLV-0200 specifications and price"])
        out, states, _, _ = self.chat(["What is the current returns policy?", "what about for bulk?",
                                       "MS-VLV-0200 specifications and price", "/save cached"], Client([select()] * 3), answer, retrieve)
        self.assertEqual(len(states), 3, out)
        self.assertEqual(len(answer.rewrite_calls), 2)
        self.assertEqual(len(observed[1]["history"]), 2)
        self.assertEqual(observed[1]["trace"]["original"], "what about for bulk?")
        self.assertIn("return", observed[1]["trace"]["query"])
        self.assertEqual(json.loads(answer.rewrite_calls[0]["messages"][0]["content"][0]["text"])["question"], "what about for bulk?")
        final_session = json.loads((self.base / "save/cached.json").read_text())
        self.assertEqual((final_session["total_in"], final_session["total_out"]), (57, 20))
        self.assertEqual(final_session["model"], "fixture-chat")
        self.assertEqual(len(final_session["messages"]), 6)
        for result in observed:
            trace = result["trace"]
            self.assertTrue(trace["bm25"])
            self.assertTrue(trace["dense"])
            self.assertTrue(trace["rrf"])
            self.assertTrue(trace["ranked"])
            self.assertEqual(len(trace["selected"]), 5)
            self.assertTrue(trace["filter_dates"])
            self.assertEqual(trace["provider_requests_for_reranking"], 0)
        destination = os.environ.get("DESK_CONVERSATION_EVIDENCE")
        if destination:
            path = Path(destination)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"kind": "real_cached_local_retrieval_controlled_provider_streams",
                "live_provider_calls": 0, "transcript": out, "retrievals": observed,
                "rewrite_payloads": answer.rewrite_calls, "answer_payloads": answer.calls,
                "final_session": final_session}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
