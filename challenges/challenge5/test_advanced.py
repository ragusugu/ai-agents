"""Real temporary Chroma/tokenizers, fake vectors and controlled provider events."""

import contextlib
import csv
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import desk
import presentation as ui
from model import DeskError
from advanced_rag.chunking import policy_chunks
from advanced_rag.catalog import load_catalog
from advanced_rag.ingest import ingest_sources, index_config, inspect_snapshot, advanced_directory
from advanced_rag.lexical import bm25, reciprocal_rank_fusion, terms
from advanced_rag.metadata import applicable_ids
from advanced_rag.local_cross_encoder import LocalCrossEncoder, PairScores
from advanced_rag.reranking import rerank_candidates, retrieve_and_rerank
from advanced_rag.retrieval import retrieve_advanced, RetrievalResult
from advanced_rag.rewriting import rewrite_query
from naive_rag.rag_chunker import PolicySource
from naive_rag.retrieval import RetrievedChunk, build_rag_prompt, validate_citations
from naive_rag.vector_store import PolicyStore
from challenges.challenge4.test_ingest import FakeEmbeddings, tokenizer
from tokenizers import processors
from evaluate import metric, validate_judgment, load_golden, write_report, BudgetClient, assert_provider_binding


def chunk(index=1, text="return policy", source="returns.md"):
    return RetrievedChunk(f"{source}#{index}", source, index, .5, text)


class Scorer:
    def __init__(self, scores=None):
        self.scores, self.calls = scores, []
    def score_pairs(self, question, passages):
        self.calls.append((question, passages))
        scores = self.scores if self.scores is not None else list(range(len(passages)))
        return PairScores(tuple(scores), (10,) * len(passages), dict(model="test-only"))


class RerankerTests(unittest.TestCase):
    def test_rank_keep_five_and_original_provenance(self):
        candidates = [chunk(i) for i in range(1, 21)]
        result = rerank_candidates("returns?", candidates, reranker=Scorer())
        self.assertEqual([c.chunk_index for c in result.chunks], [20, 19, 18, 17, 16])
        self.assertIs(result.chunks[0], candidates[-1])
        self.assertEqual(result.chunks[0].score, .5)
        self.assertEqual(result.selected[0].rerank_score, 19)
        self.assertEqual(result.provider_requests, 0)
        self.assertFalse(result.fallback_used)
        validate_citations("Policy [returns.md#20]", result.chunks)
        self.assertIn("returns.md#20", build_rag_prompt("returns?", result.chunks))

    def test_equal_scores_retain_retrieval_order_and_small_sets(self):
        result = rerank_candidates("q", [chunk(2), chunk(1)], reranker=Scorer([1, 1]))
        self.assertEqual([c.chunk_index for c in result.chunks], [2, 1])

    def test_empty_is_lazy_and_limits_are_not_silent(self):
        scorer = Mock()
        self.assertEqual(rerank_candidates("q", [], reranker=scorer).chunks, [])
        scorer.score_pairs.assert_not_called()
        with self.assertRaisesRegex(DeskError, "at most 20"):
            rerank_candidates("q", [chunk(i) for i in range(1, 22)], reranker=scorer)
        scorer.score_pairs.assert_not_called()

    def test_invalid_candidates_fail_before_model(self):
        for candidates in ([chunk(), chunk()], [RetrievedChunk("wrong", "x", 1, .1, "body")],
                           [chunk(text="")], [RetrievedChunk("x#1", "x", 1, float("nan"), "body")]):
            scorer = Mock()
            with self.assertRaises(DeskError):
                rerank_candidates("q", candidates, reranker=scorer)
            scorer.score_pairs.assert_not_called()

    def test_invalid_scores_fail_without_fallback(self):
        for scores in ([float("nan")], [], [1, 2], [True]):
            with patch("model.make_client") as cloud, self.assertRaises(DeskError):
                rerank_candidates("q", [chunk()], reranker=Scorer(scores))
            cloud.assert_not_called()

    def runtime(self):
        runtime = LocalCrossEncoder(batch_size=2)
        runtime._tokenizer = tokenizer()
        runtime._tokenizer.post_processor = processors.TemplateProcessing(
            single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B:1 [SEP]:1",
            special_tokens=[("[CLS]", 1), ("[SEP]", 2)])
        runtime._session = Mock()
        runtime._fingerprint = dict(model="test-only")
        return runtime

    def test_complete_pair_512_boundary_no_truncation(self):
        runtime = self.runtime()
        runtime._session.run.return_value = [np.array([[2.]])]
        result = runtime.score_pairs("bulk", ["stock " * 508])
        self.assertEqual(result.token_counts, (512,))
        runtime._session.run.reset_mock()
        with self.assertRaisesRegex(DeskError, "513.*Nothing was truncated"):
            runtime.score_pairs("bulk", ["stock " * 509])
        runtime._session.run.assert_not_called()

    def test_validate_all_pairs_before_any_inference(self):
        runtime = self.runtime()
        with self.assertRaisesRegex(DeskError, "candidate 2"):
            runtime.score_pairs("bulk", ["stock", "stock " * 509])
        runtime._session.run.assert_not_called()

    def test_wrong_output_shape_and_inference_failure(self):
        for output in ([np.array([1.])], [np.array([[float("inf")]])]):
            runtime = self.runtime()
            runtime._session.run.return_value = output
            with self.assertRaisesRegex(DeskError, "scoring failed"):
                runtime.score_pairs("bulk", ["stock"])

    def test_old_dense_seam_requests_twenty(self):
        with patch("advanced_rag.reranking.retrieve_chunks", return_value=[chunk()]) as retrieve:
            result = retrieve_and_rerank("q", db_dir="fixture", reranker=Scorer())
        self.assertEqual(retrieve.call_args.kwargs["top_k"], 20)
        self.assertEqual(len(result.chunks), 1)


class StructureTests(unittest.TestCase):
    def source(self, text):
        import hashlib
        return PolicySource("policy.md", hashlib.sha256(text.encode()).hexdigest(), text)

    def test_whole_table_header_and_original_offsets(self):
        text = "# A policy\n\nEffective date: 2025-01-01\n\n## Tiers\n\n| Qty | Rate |\n| --- | --- |\n| 200 | 10% |\n\nTerms apply.\n"
        chunks = policy_chunks(self.source(text), tokenizer())
        table = "| Qty | Rate |\n| --- | --- |\n| 200 | 10% |"
        self.assertEqual(sum(table in c.text for c in chunks), 1)
        for c in chunks:
            p = c.provenance
            self.assertEqual(p["body"], text[p["start"]:p["end"]])
            self.assertEqual(c.text, p["header"] + p["body"])
            self.assertIn("Document: A policy", c.text)
        self.assertTrue(any("Section: Tiers" in c.text for c in chunks))

    def test_oversized_table_rejects_instead_of_splitting(self):
        text = "# Table\n\n| A | B |\n| --- | --- |\n" + "| stock | return |\n" * 200
        with self.assertRaisesRegex(DeskError, "Whole structure block"):
            policy_chunks(self.source(text), tokenizer())

    def test_long_prose_is_bounded_with_original_content(self):
        text = "# Policy\n\n" + "return stock " * 700
        chunks = policy_chunks(self.source(text), tokenizer())
        self.assertGreater(len(chunks), 3)
        self.assertEqual("".join(c.provenance["body"] for c in chunks), text.split("\n\n", 1)[1])
        self.assertTrue(all(len(tokenizer().encode(c.text).ids) <= 512 for c in chunks))

    def test_invalid_chunk_target_cannot_create_nonadvancing_loop(self):
        source=self.source("# Policy\n\n"+"return stock "*100)
        for target in (0,64,-1,True,240.5,513):
            with self.subTest(target=target),self.assertRaisesRegex(DeskError,"65 to 512"):
                policy_chunks(source,tokenizer(),target_tokens=target)

    def test_latest_historical_comparison_and_other_families(self):
        p = {"old": dict(family="returns", effective_date="2025-01-01"),
             "new": dict(family="returns", effective_date="2025-10-01"),
             "shipping": dict(family="shipping", effective_date="2025-01-01"),
             "sku": dict(family="catalog", effective_date="")}
        self.assertEqual(applicable_ids("current returns", p), {"new", "shipping", "sku"})
        self.assertEqual(applicable_ids("order placed on September 15, 2025", p), {"old", "shipping", "sku"})
        self.assertEqual(applicable_ids("compare versions", p), set(p))

    def test_order_placement_overrides_current_wording_and_delivery_date(self):
        p={"old":dict(family="returns",effective_date="2025-01-01"),
           "new":dict(family="returns",effective_date="2025-10-01")}
        for question in (
            "What is the current return window for an order placed on September 15, 2025?",
            "What applies now to an order placed on 2025-09-15 and delivered on 2025-10-08?",
            "What applies now to an order placed on September 15, 2025, delivered 2025-10-08?",
            "An order placed on September 15, 2025: what is its latest applicable policy?"):
            with self.subTest(question=question):
                self.assertEqual(applicable_ids(question,p),{"old"})
        with self.assertRaisesRegex(DeskError,"invalid calendar date"):
            applicable_ids("current policy for order placed on February 30, 2025",p)

    def test_both_products_does_not_enable_policy_comparison(self):
        p={"old":dict(family="returns",effective_date="2025-01-01"),
           "new":dict(family="returns",effective_date="2025-10-01")}
        self.assertEqual(applicable_ids("What is the current return window for both unopened boxes?",p),{"new"})
        for question in ("Explain both policy versions", "Compare January and October 2025 returns", "What do both returns policies say?"):
            with self.subTest(question=question):
                self.assertEqual(applicable_ids(question,p),set(p))

    def test_identifier_bm25_and_rank_fusion(self):
        self.assertIn("ms-vlv-0200", terms("MS-VLV-0200"))
        self.assertEqual(bm25("MS-VLV-0200", {"a": "MS-VLV-0200 valve", "b": "MS-VLV-0201 valve"})[0][0], "a")
        self.assertEqual(reciprocal_rank_fusion([("a", .2), ("b", .1)], [("b", 100)] )[0][0], "b")


class IndexTests(unittest.TestCase):
    def test_local_ingest_never_resolves_answer_model_or_credentials(self):
        with patch.object(desk,"get_model",side_effect=AssertionError("local ingest must not resolve model")),patch.object(desk,"make_client",side_effect=AssertionError("local ingest must not create provider")),patch("naive_rag.local_embeddings.configured_embeddings",return_value=self.embedder),contextlib.redirect_stdout(io.StringIO()):
            code,result=desk._dispatch_cli(["ingest",str(self.policies),"--rag-mode","advanced","--db-dir",str(self.db),"--offline"])
        self.assertEqual(code,0)
        self.assertTrue(result["ingest"]["local_only"])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / ".desk", ignore_cleanup_errors=True)
        self.path = Path(self.temp.name)
        self.policies = self.path / "policies"
        self.policies.mkdir()
        self.db = self.path / "db"
        self.embedder = FakeEmbeddings()
        self.embedder.embed_query = lambda q: self.embedder.embed_documents([q])[0]
        for name in ("a.md", "b.md"):
            (self.policies / name).write_text("# Returns\n\nEffective date: 2025-01-01\n\nreturn stock within thirty days", encoding="utf-8")
        self.catalog = self.path / "catalog.csv"
        self.catalog.write_text("sku,name,category,unit_price,stock,specs\nMS-VLV-0200,Valve,Valves,18.50,10,600 PSI\nMS-VLV-0201,Valve two,Valves,20.00,5,NPT\n", encoding="utf-8")

    def tearDown(self):
        if self.db.exists():
            PolicyStore(self.db).client._system.stop()
        self.temp.cleanup()

    def ingest(self, source, **kwargs):
        return ingest_sources(source, db_dir=self.db, embedder=self.embedder, **kwargs)

    def test_file_and_folder_scope_preserve_catalog_and_idempotence(self):
        self.ingest(self.policies)
        self.ingest(self.catalog, kind="catalog")
        self.assertEqual(self.ingest(self.policies)["embedded_chunks"], 0)
        (self.policies / "a.md").unlink()
        result = self.ingest(self.policies / "b.md")
        self.assertEqual(result["indexed_files_total"], 3)
        result = self.ingest(self.policies)
        self.assertEqual(result["indexed_files_total"], 2)
        saved = json.loads((self.db / "desk-policies.json").read_text())
        self.assertIn("catalog.csv", saved["files"])
        self.assertEqual(len(saved["files"]["catalog.csv"]["chunk_ids"]), 2)

    def test_catalog_decimal_preserved_and_duplicate_rejected(self):
        result = self.ingest(self.catalog, kind="catalog")
        self.assertEqual(result["catalog_products"], 2)
        result = retrieve_advanced("MS-VLV-0200", db_dir=self.db, embedder=self.embedder, reranker=Scorer(), rewrite=False)
        self.assertTrue(any("unit_price: 18.50" in c.text for c in result.chunks))
        original = self.catalog.read_text()
        self.catalog.write_text(original.replace("MS-VLV-0201", "MS-VLV-0200"))
        with self.assertRaisesRegex(DeskError, "duplicate"):
            self.ingest(self.catalog, kind="catalog")

    def test_markdown_contract_and_naive_db_guard(self):
        with self.assertRaisesRegex(DeskError, "UTF-8 .md"):
            self.ingest(self.catalog)
        with self.assertRaisesRegex(DeskError, "protected"):
            advanced_directory("src/naive_rag/rag_db")

    def test_interruption_and_config_change_fail_clearly(self):
        self.ingest(self.policies)
        with self.assertRaisesRegex(DeskError, "configuration"):
            self.ingest(self.policies, strategy="fixed")
        (self.db / "desk-policies.pending").write_text("interrupted")
        with self.assertRaisesRegex(DeskError, "interrupted"):
            retrieve_advanced("return", db_dir=self.db, embedder=self.embedder, reranker=Scorer(), rewrite=False)


class IntegrationTests(unittest.TestCase):
    def test_plain_chat_and_workflow_in_chat_use_different_paired_routes(self):
        import os
        from configuration import selected_account
        routing={"DESK_AWS_ACCOUNT":"auto","DESK_CHAT_ACCOUNT":"original","DESK_TASK_ACCOUNT":"sugan","DESK_MODEL":"Sonnet-fixture","DESK_SUGAN_MODEL":"Kimi-fixture","DESK_SUGAN_AWS_PROFILE":"default"}
        calls=[]
        class NativeClient(dict):
            def converse_stream(self, **request):
                response=native(self,request['modelId'],request['messages'])
                text=response['message']['content'][0]['text']
                return {'stream':iter([
                    {'messageStart':{'role':'assistant'}},
                    {'contentBlockDelta':{'contentBlockIndex':0,'delta':{'text':text}}},
                    {'contentBlockStop':{'contentBlockIndex':0}},
                    {'messageStop':{'stopReason':response['stop']}},
                    {'metadata':{'usage':response['usage']}}])}
        def client(**kwargs):
            config=selected_account(purpose=kwargs.get("purpose","task"))
            return NativeClient(account=config.name)
        def stream(c,m,messages,*args,**kwargs):
            calls.append((c["account"],m))
            answer="Hello" if len(calls)==1 else "Policy [returns.md#1]"
            if kwargs.get("on_text"):
                kwargs["on_text"](answer)
            return answer,dict(inputTokens=1,outputTokens=1),.1,.01,1,"end_turn"
        retrieval=RetrievalResult([chunk()],dict(query="return policy"),dict(inputTokens=0,outputTokens=0))
        def native(c,m,messages,*args,**kwargs):
            calls.append((c['account'],m))
            if kwargs.get('on_text'): kwargs['on_text']('Hello')
            return dict(message={'role':'assistant','content':[{'text':'Hello'}]},usage=dict(inputTokens=1,outputTokens=1),stop='end_turn',elapsed_s=.1)
        with patch.dict(os.environ,routing),patch.object(desk,"make_client",side_effect=client),patch.object(desk,"stream_model",side_effect=stream),patch.object(desk,'stream_tool_turn',side_effect=native),patch("advanced_rag.retrieval.retrieve_advanced",return_value=retrieval),patch("chat_commands.chat_reader",return_value=iter(["hello","/ask return policy --rag-mode advanced","/exit"]).__next__),contextlib.redirect_stdout(io.StringIO()):
            # chat_reader normally accepts the prompt argument.
            with patch("chat_commands.chat_reader",return_value=lambda prompt: next(inputs)):
                inputs=iter(["hello","/ask return policy --rag-mode advanced","/exit"])
                desk._dispatch_cli(["chat"])
        self.assertEqual(calls,[("original","Sonnet-fixture"),("sugan","Kimi-fixture")])

    def test_explicit_override_precedence_and_workflow_does_not_inherit_chat_model(self):
        import os
        from configuration import selected_account,get_model
        routing={"DESK_AWS_ACCOUNT":"auto","DESK_CHAT_ACCOUNT":"original","DESK_TASK_ACCOUNT":"sugan","DESK_MODEL":"Sonnet-fixture","DESK_SUGAN_MODEL":"Kimi-fixture","DESK_SUGAN_AWS_PROFILE":"default"}
        with patch.dict(os.environ,routing),patch.object(desk,"_dispatch_cli",return_value=(0,{"command":"fixture"})) as dispatch,contextlib.redirect_stdout(io.StringIO()):
            desk.handle_command("/structured-output data/emails --plan-only",self.state())
            self.assertNotIn("--model",dispatch.call_args.args[0])
            self.assertEqual(get_model(),"Kimi-fixture")
            self.assertEqual(get_model(purpose="chat"),"Sonnet-fixture")
            self.assertEqual(get_model("explicit-model",purpose="chat"),"explicit-model")
            self.assertEqual(selected_account(purpose="chat").name,"original")
        with patch.dict(os.environ,{**routing,"DESK_AWS_ACCOUNT":"original"}):
            self.assertEqual(selected_account(purpose="task").name,"original")

    def test_project_profile_explicit_session_bypasses_static_environment(self):
        import os
        import model
        with patch.dict(os.environ, {"DESK_AWS_ACCOUNT":"sugan", "DESK_SUGAN_AWS_PROFILE":"default", "DESK_SUGAN_AWS_REGION":"us-east-1", "AWS_ACCESS_KEY_ID":"test-only", "AWS_SECRET_ACCESS_KEY":"test-only"}), patch.object(model.boto3,"Session") as session, patch.object(model.boto3,"client") as global_client:
            result = model.make_client(single_attempt=True)
        session.assert_called_once_with(profile_name="default",region_name="us-east-1")
        from observability import Client
        self.assertIsInstance(result,Client)
        self.assertIs(result.original,session.return_value.client.return_value)
        global_client.assert_not_called()

    def test_original_account_uses_preserved_project_credentials_not_personal_profile(self):
        import os
        import configuration
        values=dict(AWS_ACCESS_KEY_ID="original-test-id",AWS_SECRET_ACCESS_KEY="original-test-secret",DESK_MODEL="original-test-model",AWS_REGION="us-east-1")
        with patch.dict(os.environ,{"DESK_AWS_ACCOUNT":"original","AWS_ACCESS_KEY_ID":"different-environment-id","AWS_SECRET_ACCESS_KEY":"different-environment-secret"}),patch.object(configuration,"project_values",return_value=values),patch.object(configuration.boto3,"Session") as session:
            configuration.make_aws_session()
        session.assert_called_once_with(aws_access_key_id="original-test-id",aws_secret_access_key="original-test-secret",aws_session_token=None,region_name="us-east-1")

    def state(self):
        return dict(model="test", messages=[dict(role="user", content=[dict(text="returns policy")]),
            dict(role="assistant", content=[dict(text="Returns policy discussion")])], total_in=0, total_out=0, history_limit=64000)

    def stream(self, client, model, messages, *args, **kwargs):
        self.prompt = messages[0]["content"][0]["text"]
        kwargs["on_text"]("Answer [returns.md#1]")
        return "Answer [returns.md#1]", dict(inputTokens=3, outputTokens=2), .1, .01, 1, "end_turn"

    def test_original_question_and_resolved_intent_both_reach_answer(self):
        retrieval = RetrievalResult([chunk()], dict(query="bulk returns restocking fee"), dict(inputTokens=5, outputTokens=1))
        with patch("advanced_rag.retrieval.retrieve_advanced", return_value=retrieval), patch.object(desk, "make_client"), patch.object(desk, "stream_model", side_effect=self.stream), contextlib.redirect_stdout(io.StringIO()):
            code, result = desk._dispatch_cli(["ask", "what about for bulk?", "--rag-mode", "advanced"])
        self.assertEqual(code, 0)
        self.assertIn("what about for bulk?", self.prompt)
        self.assertIn("bulk returns restocking fee", self.prompt)
        self.assertEqual(result["usage"]["inputTokens"], 8)

    def test_benchmark_reuses_real_frozen_context_without_rewriting_again(self):
        prepared=RetrievalResult([chunk()],dict(original="what about for bulk?",query="bulk returns fee"),dict(inputTokens=0,outputTokens=0))
        args=desk.build_parser().parse_args(["ask","what about for bulk?","--rag-mode","advanced"])
        with patch("advanced_rag.retrieval.retrieve_advanced") as retrieve,patch.object(desk,"make_client"),patch.object(desk,"stream_model",side_effect=self.stream),contextlib.redirect_stdout(io.StringIO()):
            result=desk.cmd_ask(args,prepared_retrieval=prepared)
        retrieve.assert_not_called()
        self.assertIn("what about for bulk?",self.prompt)
        self.assertIn("bulk returns fee",self.prompt)
        self.assertEqual(result["usage"]["inputTokens"],3)

    def test_history_precedes_current_turn_and_rejection_not_saved(self):
        state, seen = self.state(), []
        def retrieve(q, **kwargs):
            seen.append(json.loads(json.dumps(kwargs["history"])))
            return RetrievalResult([chunk()], dict(query=q), dict(inputTokens=0, outputTokens=0))
        def invalid(*args, **kwargs):
            kwargs["on_text"]("bad [outside.md#1]")
            return "bad [outside.md#1]", dict(inputTokens=1, outputTokens=1), .1, .01, 1, "end_turn"
        with patch("advanced_rag.retrieval.retrieve_advanced", side_effect=retrieve), patch.object(desk, "make_client"), patch.object(desk, "stream_model", side_effect=invalid), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            desk.handle_command("/ask follow up --rag-mode advanced", state)
        self.assertEqual(len(seen[0]), 2)
        self.assertEqual(len(state["messages"]), 2)
        self.assertIn("rejected", out.getvalue())
        with patch("advanced_rag.retrieval.retrieve_advanced", side_effect=retrieve), patch.object(desk, "make_client"), patch.object(desk, "stream_model", side_effect=self.stream), contextlib.redirect_stdout(io.StringIO()):
            desk.handle_command("/ask follow up --rag-mode advanced", state)
            desk.handle_command("/reset", state)
        self.assertEqual(state["messages"], [])

    def test_eight_commands_and_no_rag_bypasses_advanced(self):
        from chat_commands import CHAT_COMMANDS
        self.assertEqual(len(CHAT_COMMANDS), 8)
        with patch("advanced_rag.retrieval.retrieve_advanced") as retrieve, patch.object(desk, "make_client"), patch.object(desk, "stream_model", side_effect=self.stream), contextlib.redirect_stdout(io.StringIO()):
            code, _ = desk._dispatch_cli(["ask", "q", "--no-rag", "--rag-mode", "advanced"])
        self.assertEqual(code, 0)
        retrieve.assert_not_called()

    def test_rewrite_preserves_identifier_and_excludes_system_context(self):
        history = self.state()["messages"] + [dict(role="system", content=[dict(text="hidden")])]
        with patch("advanced_rag.rewriting.call_model", return_value=(json.dumps(dict(query="MS-VLV-0200 specifications", clarification=None)), {}, .1, 1, "end_turn")) as call:
            query, _, _ = rewrite_query("MS-VLV-0200?", history, model="test", client=Mock())
        self.assertIn("MS-VLV-0200", query)
        self.assertNotIn("hidden", call.call_args.args[2])
        with patch("advanced_rag.rewriting.call_model", return_value=(json.dumps(dict(query="valve", clarification=None)), {}, .1, 1, "end_turn")), self.assertRaisesRegex(DeskError, "lost a supplied identifier"):
            rewrite_query("MS-VLV-0200?", history, model="test", client=Mock())


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=ROOT / ".desk")
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "ablation_table.sqlite3"
        database_patch = patch("evaluate.ABLATION_DATABASE", self.database)
        database_patch.start()
        self.addCleanup(database_patch.stop)

    def test_report_save_refreshes_sqlite_and_keeps_other_reports(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".desk") as directory:
            path = Path(directory) / "report.json"
            other = Path(directory) / "different-run" / "other.json"
            other.parent.mkdir()
            report = dict(stages={"A0": dict(rows={"q01": {}})})
            write_report(path, report)
            database = self.database
            with contextlib.closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute(
                    "SELECT completed, recall_at_5, mrr_at_5, mean_retrieval_s FROM ablation_table"
                ).fetchone(), (1, None, None, None))
            write_report(other, dict(stages={"A1": dict(completed=40, recall_at_5=.75)}))
            report["stages"]["A0"].update(completed=40, recall_at_5=.825,
                                        mrr_at_5=.7333333333333333, mean_retrieval_s=.26187251999908767)
            write_report(path, report)
            write_report(path, report)
            with contextlib.closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM ablation_table").fetchone()[0], 2)
                self.assertEqual(connection.execute(
                    "SELECT completed, recall_at_5, mrr_at_5, mean_retrieval_s FROM ablation_table WHERE source_report = ?",
                    (str(path.resolve()),)
                ).fetchone(), (40, .825, .7333333333333333, .26187251999908767))

    def test_sqlite_failure_propagates_after_preserving_json(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".desk") as directory:
            path = Path(directory) / "report.json"
            report = dict(stages={"A0": dict(completed=40, recall_at_5=.825)})
            with patch("evaluate.store_ablation_table", side_effect=PermissionError("database locked")), self.assertRaisesRegex(PermissionError, "database locked"):
                write_report(path, report)
            self.assertEqual(json.loads(path.read_text()), report)
            self.assertEqual(list(Path(directory).glob("*-checkpoint-*.json")), [])

    def test_account_model_and_total_budget_cannot_silently_change_on_resume(self):
        report = dict(provider_model="original-Claude", provider_runs=[dict(requests=[{}]*14)], authorized_provider_total_cap=104)
        self.assertEqual(assert_provider_binding(report,"original-Claude","",90),14)
        for model,profile,cap in [("Kimi","default",1),("original-Claude","default",1),("original-Claude","",91)]:
            with self.assertRaises(DeskError):
                assert_provider_binding(report,model,profile,cap)
        with self.assertRaises(DeskError):
            assert_provider_binding(report,"original-Claude","",1,account="sugan")
    def test_budget_counts_real_attempts_and_stream_usage(self):
        sdk = Mock()
        sdk.converse_stream.return_value = dict(stream=iter([dict(metadata=dict(usage=dict(inputTokens=5,outputTokens=2)))]))
        with patch("evaluate.make_client", return_value=sdk):
            budget = BudgetClient(1)
        stream = budget.converse_stream(modelId="fixture",inferenceConfig=dict(maxTokens=100))["stream"]
        list(stream)
        self.assertEqual(budget.requests[0]["usage"]["inputTokens"],5)
        with self.assertRaisesRegex(DeskError,"budget"):
            budget.converse(modelId="fixture")
        sdk.converse.assert_not_called()

    def test_locked_windows_report_returns_actual_complete_checkpoint(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".desk") as directory:
            path=Path(directory)/"report.json"
            write_report(path,{"old":True})
            with patch.object(Path,"replace",side_effect=PermissionError("reader lock")),patch("evaluate.time.sleep"):
                actual=write_report(path,{"complete":True,"stages":{"A0":{"completed":40,"recall_at_5":.825}}})
            self.assertNotEqual(actual,path)
            self.assertTrue(json.loads(actual.read_text())["complete"])
            self.assertEqual(json.loads(path.read_text()),{"old":True})
            with contextlib.closing(sqlite3.connect(self.database)) as connection:
                self.assertEqual(connection.execute("SELECT source_report, recall_at_5 FROM ablation_table").fetchone(),
                                 (str(actual.resolve()), .825))
    def test_report_disk_failure_is_propagated_and_preserves_previous_json(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".desk") as directory:
            path = Path(directory) / "report.json"
            write_report(path, {"complete": False})
            with patch.object(Path, "replace", side_effect=OSError("disk failure")), self.assertRaises(OSError):
                write_report(path, {"complete": True})
            self.assertEqual(json.loads(path.read_text()), {"complete": False})
    def test_macro_recall_is_not_hit_rate_and_mrr_cutoff(self):
        value = metric(["wrong", "a"], ["a", "b"])
        self.assertEqual(value, dict(recall_at_5=.5, mrr_at_5=.5))
        self.assertEqual(metric(["x"] * 0, ["a"])["recall_at_5"], 0)
        with self.assertRaises(DeskError):
            metric(["a", "a"], ["a"])

    def test_judge_citation_alone_does_not_certify_support(self):
        text = json.dumps(dict(claims=[dict(text="45 days", verdict="supported", evidence="not a source quote")]))
        with self.assertRaises(ValueError):
            validate_judgment(text, ["30 days"])
        self.assertIsNone(validate_judgment('{"claims":[]}', ["30 days"])["faithfulness"])

    def test_frozen_set_covers_full_corpus_and_remains_draft(self):
        golden = load_golden()
        self.assertEqual(len(golden["cases"]), 40)
        self.assertEqual(golden["frozen_corpus"]["catalog_products"], 200)
        self.assertEqual(golden["frozen_corpus"]["policy_files"], 10)
        self.assertIn("not_human_reviewed", golden["label_status"])


if __name__ == "__main__":
    unittest.main()
