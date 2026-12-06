"""Fresh CPU corpus/retrieval plus labelled mocked-provider CLI/chat integration.

Both real SDK factories are blocked. Historical provider evidence/ledgers remain
immutable; saved Kimi standalone queries are replayed, never regenerated here.
"""
import argparse
from contextlib import ExitStack, redirect_stdout, redirect_stderr
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import traceback
from unittest.mock import patch
import uuid

ROOT=Path(__file__).resolve().parents[2]
FOLDER=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"src"))
sys.path.insert(0,str(FOLDER))
import desk
import chat_commands
from advanced_rag import catalog
from advanced_rag.retrieval import retrieve_advanced
from advanced_rag.local_cross_encoder import LocalCrossEncoder
from naive_rag.local_embeddings import configured_embeddings
from evaluate import load_golden, resolve_labels, metric, write_report
import smoke_local


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ControlledSDK:
    """Explicit fixtures only; these events are not live Kimi outputs."""
    def __init__(self):
        self.operations=[]

    def converse(self,**kwargs):
        payload=json.loads(kwargs["messages"][0]["content"][0]["text"])
        question=payload["question"]
        history=payload["history"]
        if question=="what fee applies for bulk?":
            assert len(history)==2 and all(question not in m["text"] for m in history)
            query="What restocking fee applies to bulk returns for an order placed on September 15, 2025?"
        else:
            query=question
        self.operations.append(dict(kind="mock_rewrite",question=question,history_messages=len(history),query=query))
        return dict(output=dict(message=dict(content=[dict(text=json.dumps(dict(query=query,clarification=None)))])),
                    usage=dict(inputTokens=1,outputTokens=1),stopReason="end_turn")

    def converse_stream(self,**kwargs):
        assert kwargs["modelId"]=="us.moonshotai.kimi-k3.1"
        prompt=kwargs["messages"][0]["content"][0]["text"]
        context=json.loads(prompt.split("<context>\n",1)[1].split("\n</context>",1)[0])
        question=json.JSONDecoder().raw_decode(prompt.split("\nQuestion: ",1)[1])[0]
        citations={c["citation"] for c in context}
        if question=="what fee applies for bulk?":
            assert "Resolved standalone search intent" in prompt and "September 15, 2025" in prompt
            assert "[returns-2025-01.md#2]" in citations
            assert not any("returns-2025-10.md" in c for c in citations)
            text="Controlled fixture: a 15% restocking fee applies after the original bulk discount [returns-2025-01.md#2]."
        elif "both unopened boxes" in question:
            assert "[returns-2025-10.md#1]" in citations
            assert not any("returns-2025-01.md" in c for c in citations)
            text="Controlled invalid draft [not-selected.md#999]"
        else:
            assert "[returns-2025-01.md#1]" in citations
            assert not any("returns-2025-10.md" in c for c in citations)
            text="Controlled fixture: the applicable window is 30 calendar days [returns-2025-01.md#1]."
        self.operations.append(dict(kind="mock_answer",original_question=question,citations=sorted(citations),text=text))
        return dict(stream=iter([dict(contentBlockDelta=dict(contentBlockIndex=0,delta=dict(text=text))),
            dict(messageStop=dict(stopReason="end_turn")),dict(metadata=dict(usage=dict(inputTokens=1,outputTokens=1)))]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",required=True)
    parser.add_argument("--db-dir",help="isolated fresh local index destination")
    parser.add_argument("--session-dir",help="isolated local session destination")
    parser.add_argument("--reuse-local-run",help="reuse completed real-local phases; keep original failed run intact")
    args=parser.parse_args()
    folder=Path(args.output_dir).resolve();folder.mkdir(parents=True,exist_ok=True)
    path=folder/"report.json"
    if path.exists():
        raise RuntimeError("Preserve the existing run; choose a fresh output directory for a new local E2E run.")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:6]
    db=Path(args.db_dir).resolve() if args.db_dir else ROOT/"src/advanced_rag/rag_db"/("e2e-"+stamp)
    if args.session_dir:
        import session as session_store
        session_store.SAVE_DIR=str(Path(args.session_dir).resolve())
    historical=json.loads((FOLDER/"evidence/kimi-validation/report.json").read_text(encoding="utf-8"))
    protected=json.loads((FOLDER/"evidence/kimi-offline-revalidation-v2/report.json").read_text(encoding="utf-8"))["protected_files_sha256_before"]
    naive=ROOT/"src/naive_rag/rag_db/desk-policies.json"
    before=sha(naive)
    report=dict(started_utc=datetime.now(timezone.utc).isoformat(),db_dir=str(db),
        real_inference_requests=0,provider_evidence="controlled mocks for CLI/chat; real cached CPU embeddings/reranker",
        saved_rewrite_attribution="Original approved Kimi outputs reused only as inputs to fresh local retrieval, not new provider calls",
        retrieval_rows={},status="running")
    if args.reuse_local_run:
        previous_path=Path(args.reuse_local_run).resolve()
        previous=json.loads(previous_path.read_text(encoding="utf-8"))
        assert len(previous["retrieval_rows"])==40 and previous["catalog_products"]==200
        db=Path(previous["db_dir"])
        for key in ("policy_ingest","catalog_ingest","catalog_products","index_fingerprint","retrieval_rows","retrieval_summary"):
            report[key]=previous[key]
        report.update(db_dir=str(db),reused_local_phase_report=str(previous_path),
            reused_phase_note="The completed fresh CPU build/retrieval phase is reused; only corrected mocked chat is rerun.")
        labels,fingerprint,products=resolve_labels(load_golden(),db,configured_embeddings(offline=True))
        assert fingerprint==report["index_fingerprint"] and products==200
    def save():return write_report(path,report)
    save()
    try:
        with ExitStack() as stack:
            for target in ("boto3.client","boto3.session.Session.client"):
                stack.enter_context(patch(target,side_effect=AssertionError("Live SDK clients forbidden in local E2E")))
            if not args.reuse_local_run:
                output=io.StringIO()
                argv=["ingest","data/policies","--rag-mode","advanced","--db-dir",str(db),"--offline"]
                with redirect_stdout(output),redirect_stderr(output):
                    code,result=desk._dispatch_cli(argv)
                (folder/"policy-ingest.txt").write_text(output.getvalue(),encoding="utf-8")
                assert code==0
                report["policy_ingest"]=dict(argv=argv,result=result)
                save()
                output=io.StringIO()
                argv=["advanced_rag.catalog","data/catalog.csv","--db-dir",str(db),"--offline"]
                with patch.object(sys,"argv",argv),redirect_stdout(output),redirect_stderr(output):catalog.main()
                (folder/"catalog-ingest.txt").write_text(output.getvalue(),encoding="utf-8")
                report["catalog_ingest"]=dict(argv=argv,result=json.loads(output.getvalue()))
                save()
                output=io.StringIO()
                with patch.object(sys,"argv",["smoke_local","--db-dir",str(db),"--output",str(folder/"smoke.json")]),redirect_stdout(output),redirect_stderr(output):smoke_local.main()
                (folder/"smoke-console.txt").write_text(output.getvalue(),encoding="utf-8")
                print("Fresh isolated full-corpus ingest and seven real CPU smoke queries passed.",flush=True)
                golden=load_golden();embedder=configured_embeddings(offline=True);reranker=LocalCrossEncoder()
                labels,fingerprint,products=resolve_labels(golden,db,embedder)
                report.update(catalog_products=products,index_fingerprint=fingerprint)
                for case in golden["cases"]:
                    query=historical["rewrites"].get(case["id"],{}).get("query",case["question"])
                    result=retrieve_advanced(query,db_dir=db,embedder=embedder,reranker=reranker,rewrite=False)
                    ids=[c.chunk_id for c in result.chunks]
                    report["retrieval_rows"][case["id"]]=dict(original_question=case["question"],query=query,
                        selected=[asdict(c) for c in result.chunks],trace=result.trace,**metric(ids,labels[case["id"]]))
                    if len(report["retrieval_rows"])%5==0:
                        save();print(f"Fresh real CPU retrieval: {len(report['retrieval_rows'])}/40",flush=True)
                rows=list(report["retrieval_rows"].values())
                report["retrieval_summary"]=dict(cases=len(rows),recall_at_5=sum(r["recall_at_5"] for r in rows)/40,
                    mrr_at_5=sum(r["mrr_at_5"] for r in rows)/40,q16_recall=report["retrieval_rows"]["q16"]["recall_at_5"])
                save()
            sdk=ControlledSDK();session="local-e2e-"+stamp
            commands=[f'/ask What is the current return window for an order placed on September 15, 2025? --rag-mode advanced --db-dir "{db}"',
                f'/ask what fee applies for bulk? --rag-mode advanced --db-dir "{db}"',
                "/save "+session,"/reset","/load "+session,
                f'/ask What is the current return window for both unopened boxes? --rag-mode advanced --db-dir "{db}"',
                "/save "+session,"/exit"]
            pending=iter(commands)
            def reader(prompt):
                command=next(pending);print(prompt+command);return command
            output=io.StringIO()
            try:
                with patch.object(desk,"make_client",return_value=sdk),patch.object(chat_commands,"chat_reader",return_value=reader),redirect_stdout(output),redirect_stderr(output):
                    code,_=desk._dispatch_cli(["chat"])
            finally:
                (folder/"mocked-chat.txt").write_text("CONTROLLED PROVIDER FIXTURES; real local retrieval.\n"+output.getvalue(),encoding="utf-8")
                report["mocked_chat_attempt"]=dict(commands=commands,operations=sdk.operations)
            from session import load_session
            saved=load_session(session)
            assert code==0 and len(saved["messages"])==4
            assert [m["role"] for m in saved["messages"]]==["user","assistant","user","assistant"]
            assert "Citation-format validation failed" in output.getvalue()
            assert all("not-selected.md" not in block.get("text","") for message in saved["messages"] for block in message["content"])
            report["mocked_chat"]=dict(commands=commands,operations=sdk.operations,session=saved,
                controlled_token_values=True,successful_exchanges=2,invalid_citation_rejected=True,
                original_question_and_resolved_intent_verified=True,save_reset_load_verified=True)
            report["naive_manifest_unchanged"]=before==sha(naive)
            report["protected_historical_files_unchanged"]=all(sha(ROOT/name)==value for name,value in protected.items())
            assert report["naive_manifest_unchanged"] and report["protected_historical_files_unchanged"]
            report["status"]="pass_local_and_mocked_only"
    except Exception:
        report["status"]="failed";report["error_traceback"]=traceback.format_exc();raise
    finally:
        report["finished_utc"]=datetime.now(timezone.utc).isoformat();saved=save();print(f"Evidence: {saved}",flush=True)


if __name__=="__main__":main()
