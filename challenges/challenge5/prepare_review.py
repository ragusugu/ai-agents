"""Prepare source-backed human spot-check material; never approve it automatically."""
import json
import hashlib
from pathlib import Path

FOLDER=Path(__file__).resolve().parent
SPOT_CHECK=("q01","q02","q03","q07","q13","q16","q29","q30","q35","q37","q40")


def main():
    report=json.loads((FOLDER/"evidence/kimi-validation/report.json").read_text(encoding="utf-8"))
    golden=json.loads((FOLDER/"golden_set.json").read_text(encoding="utf-8"))
    offline_path=FOLDER/"evidence/kimi-offline-revalidation-v2/report.json"
    offline=json.loads(offline_path.read_text(encoding="utf-8")) if offline_path.exists() else None
    if offline:
        expected={key.replace("\\","/"):value for key,value in offline["protected_files_sha256_before"].items()}
        for source in (FOLDER/"evidence/kimi-validation/report.json",FOLDER/"golden_set.json"):
            relative=source.relative_to(FOLDER.parents[1]).as_posix()
            if hashlib.sha256(source.read_bytes()).hexdigest()!=expected[relative]:
                raise ValueError("Human packet inputs no longer match offline validation; preserve/revalidate the correct version first.")
    cases={c["id"]:c for c in golden["cases"]}
    lines=["# Human label and faithfulness review — pending","",
        "Reviewer: **pending**. Date: **pending**. The batch approval is not a human review. "
        "Labels are assistant drafts. Inspect source/version applicability, answer claims and exact citations independently of the model judge.","",
        "Model: `us.moonshotai.kimi-k3.1`, personal Sugan account. "
        "[Complete run, all answer contexts and raw judge assessments](evidence/kimi-validation/report.json). "
        "Historical Claude evidence remains separate.","",
        f"{len(SPOT_CHECK)} varied cases are expanded below, including residual q16. Correct labels only with source-grounded explanations and a new label version; "
        "do not tune them to retrieval. Record disagreements instead of checking a box automatically.",""]
    if offline:
        lines += ["Current offline validator: **format-aware-v2**, 39/40 accepted; q16 remains rejected. "
            "[Versioned before/after report and source spans](evidence/kimi-offline-revalidation-v2/report.json), "
            "[readable case table and preservation proof](evidence/kimi-offline-revalidation-v2/validation.md). "
            "The original run, raw outputs and 96-request ledger remain unchanged. Formatting equivalence does not certify semantic support.",""]
    for cid in SPOT_CHECK:
        case,saved=cases[cid],report["answers"].get(cid,{})
        lines += [f"## {cid}","","- [ ] Source label reviewed by a human",
            "- [ ] Answer, citations and judge assessment reviewed by a human","",
            "Question: "+case["question"],"",
            "Expected source anchors (draft):","```json",json.dumps(case["anchors"],ensure_ascii=False,indent=2),"```",""]
        if case["history"]:
            lines += ["Constructed history:","```json",json.dumps(case["history"],ensure_ascii=False,indent=2),"```",""]
        if "result" not in saved:
            lines += ["Actual answer/judgment: **not available**.",""]
            continue
        lines += ["Actual Kimi answer:","```text",saved["result"]["text"],"```","",
            f"[Full streaming capture](evidence/kimi-validation/{saved['transcript']}).","",
            "Actual judge assessment:","```json",json.dumps(saved.get("judgment",{"status":"pending_or_failed","attempts":saved.get("judge_attempts",[])}),ensure_ascii=False,indent=2),"```",""]
        if offline:
            row=offline["rows"][cid]
            lines += ["Offline validator decision (new rules; original model output unchanged):","```json",
                json.dumps(dict(before=row["before"]["decision"],after=row["after"]["decision"],
                    judgment=row["after"]["judgment"],evidence_matches=row["after"]["evidence_matches"],
                    error=row["after"]["error"],diagnostic=row.get("non_json_diagnostic")),ensure_ascii=False,indent=2),"```",""]
        for chunk in saved["result"]["retrieved_chunks"]:
            lines += [f"### Supplied source {chunk['chunk_id']}","","```text",chunk["text"],"```",""]
        lines += ["Human findings / disagreements: **pending**.",""]
    lines += ["## All forty cases","","| Case | Question | Actual answer | Judge |","| --- | --- | --- | --- |"]
    for case in golden["cases"]:
        saved=report["answers"].get(case["id"],{})
        answer=f"[capture](evidence/kimi-validation/{saved['transcript']})" if "result" in saved else "pending"
        if offline:
            row=offline["rows"][case["id"]]
            judgment=f"{row['before']['decision']} → {row['after']['decision']}; human review pending"
        else:
            judgment="complete; human review pending" if "judgment" in saved else "pending/failed"
        lines.append(f"| {case['id']} | {case['question'].replace('|',' / ')} | {answer} | {judgment} |")
    # Normalize presentation line endings only; raw source/model artifacts stay
    # immutable in evidence. Avoid CRCRLF when Windows writes embedded CRLF.
    document=("\n".join(lines)+"\n").replace("\r\n","\n").replace("\r","\n")
    (FOLDER/"review.md").write_bytes(document.encode("utf-8"))
    print(f"Prepared {len(SPOT_CHECK)} source-backed spot checks and forty-case index; all human decisions remain pending.")


if __name__=="__main__":main()
