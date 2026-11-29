"""Offline, versioned revalidation; never writes original Kimi evidence or calls AWS."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

FOLDER=Path(__file__).resolve().parent
ROOT=FOLDER.parents[1]
sys.path.insert(0,str(ROOT/"src"))
from advanced_rag.judgment_validation import assess_judgment, LEGACY_VERSION, VALIDATOR_VERSION, RULES


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    original=FOLDER/"evidence/kimi-validation"
    protected=sorted(p for p in original.rglob("*") if p.is_file())
    protected += [FOLDER/"golden_set.json",FOLDER/"corpus_manifest.json"]
    report=json.loads((original/"report.json").read_text(encoding="utf-8"))
    protected += [ROOT/e["path"] for e in report["corpus"]["sources"].values()]
    before={str(p.relative_to(ROOT)):digest(p) for p in protected}
    assert len(json.loads((original/"ledger.json").read_text(encoding="utf-8"))["requests"])==96
    assert digest(FOLDER/"golden_set.json")==report["golden_sha256"]
    rows={}
    for cid,saved in report["answers"].items():
        attempt=saved["judge_attempts"][-1]
        text=attempt["response"]
        chunks=saved["result"]["retrieved_chunks"]
        old=assess_judgment(text,chunks,version=LEGACY_VERSION)
        new=assess_judgment(text,chunks)
        assert (old["decision"]=="accepted")==("judgment" in saved),f"Historical decision mismatch: {cid}"
        if "judgment" in saved:
            assert old["judgment"]==saved["judgment"]
        if attempt["stop_reason"]!="end_turn":
            new.update(decision="rejected",judgment=None,error="incomplete provider response")
        rows[cid]=dict(original_saved_status=old["decision"],before=old,after=new,
            recovered=old["decision"]=="rejected" and new["decision"]=="accepted",
            judge_prompt_version=attempt["prompt_version"],stop_reason=attempt["stop_reason"],
            raw_response_sha256=hashlib.sha256(text.encode()).hexdigest(),
            original_context_sha256=hashlib.sha256(json.dumps(chunks,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
        if cid=="q16":
            # Diagnostic only: no JSON extraction policy is introduced or used
            # for acceptance. The prefixed raw response remains rejected.
            candidates=[]
            for start,char in enumerate(text):
                if char!="{":continue
                try:value,length=json.JSONDecoder().raw_decode(text[start:])
                except ValueError:continue
                if isinstance(value,dict) and set(value)=={"claims"}:
                    candidates.append((start,length,value))
            diagnostic=dict(acceptance_eligible=False,candidate_objects=len(candidates),
                policy="strict whole-response JSON unchanged; extraction is diagnostic only")
            if len(candidates)==1:
                start,length,value=candidates[0]
                diagnostic.update(start=start,end=start+length,
                    candidate_assessment=assess_judgment(json.dumps(value),chunks))
            rows[cid]["non_json_diagnostic"]=diagnostic
    assert len(rows)==40
    accepted=[r["after"]["judgment"] for r in rows.values() if r["after"]["decision"]=="accepted"]
    claims=[c for j in accepted for c in j["claims"]]
    matching={mode:sum(m["matching"]==mode for row in rows.values() for m in row["after"]["evidence_matches"])
              for mode in ("exact","whitespace","whitespace_and_paired_prose_bold")}
    after={str(p.relative_to(ROOT)):digest(p) for p in protected}
    assert before==after,"Original evidence changed during offline revalidation"
    result=dict(schema_version=1,created_utc=datetime.now(timezone.utc).isoformat(),
        validator_version=VALIDATOR_VERSION,validator_rules=RULES,
        validator_source_sha256=digest(ROOT/"src/advanced_rag/judgment_validation.py"),
        revalidation_script_sha256=digest(Path(__file__)),
        judge_prompt_version_unchanged=2,model_unchanged=report["provider_model"],
        provider_calls=0,ledger_requests_unchanged=96,original_evidence_unchanged=True,
        protected_files_sha256_before=before,protected_files_sha256_after=after,
        rows=rows,summary=dict(cases=40,before_accepted=sum(r["before"]["decision"]=="accepted" for r in rows.values()),
            after_accepted=len(accepted),recovered_cases=[cid for cid,r in rows.items() if r["recovered"]],
            rejected_cases={cid:r["after"]["error"] for cid,r in rows.items() if r["after"]["decision"]!="accepted"},
            matched_supported_claims_by_mode=matching,substantive_claims=len(claims),
            supported_claims=sum(c["verdict"]=="supported" for c in claims),
            claim_weighted_faithfulness=sum(c["verdict"]=="supported" for c in claims)/len(claims) if claims else None,
            full_40_faithfulness_available=len(accepted)==40,semantic_support="LLM-judged, not certified by quotation matching",human_review="pending"))
    output=FOLDER/"evidence/kimi-offline-revalidation-v2"
    output.mkdir(parents=True,exist_ok=True)
    test_log=FOLDER/"evidence/tests/judgment-revalidation-v2-suite.txt"
    if test_log.exists():
        result["focused_test_evidence"]=dict(path=str(test_log.relative_to(ROOT)),sha256=digest(test_log))
    path=output/"report.json"
    temporary=path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temporary.replace(path)
    print(json.dumps(result["summary"],indent=2))
    print("Original input hashes unchanged; zero provider calls; ledger remains96.")


if __name__=="__main__":main()
