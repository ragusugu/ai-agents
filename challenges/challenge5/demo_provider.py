"""Opt-in actual Desk CLI/chat demos; maximum eight SDK requests including retries."""

import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT / "src"))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desk
from evaluate import BudgetClient, write_report, assert_provider_binding
from configuration import selected_account


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-provider",action="store_true")
    parser.add_argument("--evaluation",required=True,help="matching Kimi evaluation report")
    parser.add_argument("--ledger",required=True,help="the same 96-request ledger used by evaluation")
    parser.add_argument("--output-dir",required=True)
    args=parser.parse_args()
    if not args.allow_provider:
        parser.error("No provider requests without --allow-provider")
    os.environ["DESK_MAX_TOKENS"]="1024"
    account=selected_account()
    evaluation_path=Path(args.evaluation)
    evaluation=json.loads(evaluation_path.read_text(encoding="utf-8"))
    assert_provider_binding(evaluation,account.model,account.profile or "",0,account.name)
    from validation_budget import PersistedBudgetClient,kimi_binding,validate_ledger_reference
    validate_ledger_reference(evaluation,args.ledger,require_existing=True)
    folder=Path(args.output_dir)
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/"report.json").exists():
        prior=json.loads((folder/"report.json").read_text(encoding="utf-8"))
        if prior.get("requests"):
            raise RuntimeError("Provider demos have already been attempted; inspect saved requests before authorizing a repeat.")
    client=PersistedBudgetClient(args.ledger,kimi_binding(),phase="demos")
    report=dict(shared_total_cap=96,shared_ledger=str(Path(args.ledger).resolve()),requests=client.requests,cli=[],chat=None,
                model=account.model,account=account.name,profile=account.profile)
    client.after_change=lambda: write_report(folder/"report.json",report)
    original_client=desk.make_client
    desk.make_client=lambda **kwargs: client
    session_name="challenge5-live-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        questions=[
            ("exact-sku","What are the specifications and catalog base price of SKU MS-VLV-0200?"),
            ("out-of-scope","What is the favorite color of the CEO of Meridian Supply Co.?"),
            ("break-order","Where is order MS-10422 right now?"),
            ("break-arithmetic","What is a 12% bulk discount on 340 units at ₹1,875 each?"),
            ("break-cancel","Cancel that order."),
        ]
        # Four requests are reserved for this exact-SKU call and real two-turn chat.
        name,question=questions.pop(0)
        def ask(name,question):
            stdout=io.StringIO()
            argv=["ask",question,"--rag-mode","advanced","--debug"]
            with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stdout):
                code,result=desk._dispatch_cli(argv)
            path=folder/f"{name}.txt"; path.write_text(stdout.getvalue(),encoding="utf-8")
            report["cli"].append(dict(name=name,argv=argv,exit_code=code,result=result,transcript=path.name))
            write_report(folder/"report.json",report)
            if code != 0:
                raise RuntimeError(f"Desk demo failed: {name}; inspect {path}")
            print(f"{name}: {result['text']}",flush=True)
        ask(name,question)
        commands=[
            "/ask What is the current unopened stock return window and restocking fee? Identify the newer policy and effective date. --rag-mode advanced --debug",
            "/ask what about for bulk? --rag-mode advanced --debug",
            "/save "+session_name,"/reset","/load "+session_name,"/exit",
        ]
        stdout=io.StringIO()
        original_stdin=sys.stdin
        try:
            sys.stdin=io.StringIO("\n".join(commands)+"\n")
            with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stdout):
                code,_=desk._dispatch_cli(["chat"])
        finally:
            sys.stdin=original_stdin
        (folder/"chat.txt").write_text(stdout.getvalue(),encoding="utf-8")
        session=ROOT/"save"/(session_name+".json")
        report["chat"]=dict(commands=commands,exit_code=code,transcript="chat.txt",session_path=str(session),
                            session=json.loads(session.read_text(encoding="utf-8")) if session.exists() else None)
        write_report(folder/"report.json",report)
        if not session.exists() or len(report["chat"]["session"]["messages"]) != 4:
            raise RuntimeError("Actual chat did not persist the two successful /ask exchanges; inspect chat.txt")
        print("Actual two-turn chat/save/reset/load complete.",flush=True)
        for name,question in questions:
            ask(name,question)
    except Exception as exc:
        report["blocker"]=f"{type(exc).__name__}: {exc}"
        raise
    finally:
        desk.make_client=original_client
        actual=write_report(folder/"report.json",report)
        print(f"Evidence: {actual}",flush=True)


if __name__ == "__main__":
    main()
