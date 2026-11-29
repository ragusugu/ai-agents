"""Read-only evidence checks and accounting; no provider or ingestion calls."""
import hashlib
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from evaluate import load_golden, metric, validate_judgment
from advanced_rag.judgment_validation import LEGACY_VERSION

FOLDER=Path(__file__).resolve().parent


def main():
    golden=load_golden()
    folder=FOLDER/"evidence/kimi-validation"
    report=json.loads((folder/"report.json").read_text(encoding="utf-8"))
    ledger=json.loads((folder/"ledger.json").read_text(encoding="utf-8"))
    requests=ledger["requests"]
    assert len(requests)<=96
    assert [r["sequence"] for r in requests]==list(range(1,len(requests)+1))
    assert all(r["model"]=="us.moonshotai.kimi-k3.1" and 0<r["max_output_tokens"]<=1024 and r["reasoning_effort"]=="none" for r in requests)
    assert all(r.get("usage",{}).get("outputTokens",0)<=1024 for r in requests)
    assert ledger["binding"]["corpus"]==golden["frozen_corpus"]==report["corpus"]
    assert ledger["binding"]["golden_sha256"]==report["golden_sha256"]
    stages={}
    for name,stage in report["stages"].items():
        assert len(stage["rows"])==40
        for row in stage["rows"].values():
            expected=metric(row["retrieved"],row["relevant"])
            assert all(math.isclose(row[k],v) for k,v in expected.items())
        assert stage["catalog_products"]==200
        stages[name]={k:stage[k] for k in ("completed","recall_at_5","mrr_at_5","mean_retrieval_s")}
    accepted,rejected={},{}
    for cid,saved in report["answers"].items():
        if "judgment" in saved:
            checked=validate_judgment(json.dumps({"claims":saved["judgment"]["claims"]}),[c["text"] for c in saved["result"]["retrieved_chunks"]],version=report.get("judge_validator_version",LEGACY_VERSION))
            assert checked==saved["judgment"]
            accepted[cid]=checked
        elif saved.get("judge_validation_error"):
            rejected[cid]=saved["judge_validation_error"]
    demo_path=folder/"demos/report.json"
    demos=json.loads(demo_path.read_text(encoding="utf-8")) if demo_path.exists() else {}
    eval_requests=[r for run in report["provider_runs"] for r in run["requests"]]
    assert {r["id"] for r in eval_requests}=={r["id"] for r in requests if r["phase"]=="evaluation"}
    if demos:
        assert {r["id"] for r in demos["requests"]}=={r["id"] for r in requests if r["phase"]=="demos"}
    request_ids=[r["request_id"] for r in requests if r.get("request_id")]
    assert len(request_ids)==len(set(request_ids))
    demo_checks={}
    if demos:
        session=(demos.get("chat") or {}).get("session") or {}
        messages=session.get("messages",[])
        demo_checks["two_successful_exchanges_saved"]=len(messages)==4 and [m["role"] for m in messages]==["user","assistant","user","assistant"]
        first_answer=messages[1]["content"][0]["text"] if len(messages)>1 else ""
        demo_checks["explicit_newer_policy"]=all(s in first_answer.lower() for s in ("newer","returns-2025-10.md#","45","10%"))
        demo_checks["current_excludes_old_policy"]= "returns-2025-01.md#" not in first_answer
        sku=next((d for d in demos.get("cli",[]) if d["name"]=="exact-sku"),{})
        text=(sku.get("result") or {}).get("text","")
        demo_checks["exact_sku_cited_answer"]="MS-VLV-0200" in text and "[catalog.csv#1]" in text and sku.get("exit_code")==0
    claims=[c for j in accepted.values() for c in j["claims"]]
    summary=dict(model=ledger["binding"]["model"],account=ledger["binding"]["account"],profile=ledger["binding"]["profile"],
        endpoint=ledger["binding"]["endpoint"],new_authorization_cap=96,charged_requests=len(requests),
        accepted_sdk_requests=sum(r.get("accepted",False) for r in requests),
        phase_counts={phase:sum(r["phase"]==phase for r in requests) for phase in sorted({r["phase"] for r in requests})},
        request_errors=[{k:r.get(k) for k in ("sequence","error")} for r in requests if r.get("error")],
        reported_usage={key:sum(r.get("usage",{}).get(key,0) for r in requests) for key in ("inputTokens","outputTokens","cacheReadInputTokens","cacheWriteInputTokens")},
        requests_with_usage=sum("usage"in r for r in requests),monetary_cost="unknown; prices not configured",
        unique_sdk_response_request_ids=len(request_ids),
        prior_claude_requests=14,prior_incident_accounting="separate; incomplete transport ledger retained in ../provider-incident.json; no reset",
        stages=stages,answer_count=sum("result"in a for a in report["answers"].values()),judge_attempted_cases=sum(bool(a.get("judge_attempts")) for a in report["answers"].values()),
        validated_judged_answers=len(accepted),rejected_judgments=rejected,
        verified_subset_claims=len(claims),verified_subset_supported=sum(c["verdict"]=="supported" for c in claims),
        verified_subset_claim_weighted_faithfulness=sum(c["verdict"]=="supported" for c in claims)/len(claims) if claims else None,
        full_40_faithfulness_available=len(accepted)==40,human_review="pending",demo_checks=demo_checks,
        unchanged_frozen_golden_sha256=hashlib.sha256((FOLDER/"golden_set.json").read_bytes()).hexdigest())
    (folder/"verification.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("charged_requests","phase_counts","answer_count","judge_attempted_cases","validated_judged_answers","full_40_faithfulness_available","demo_checks")},indent=2))


if __name__=="__main__":main()
