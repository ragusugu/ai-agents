"""Actual cached CPU embeddings/reranking and isolated full-corpus index checks."""

from dataclasses import asdict
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from advanced_rag.ingest import advanced_directory, index_config, inspect_snapshot
from advanced_rag.retrieval import retrieve_advanced
from advanced_rag.local_cross_encoder import LocalCrossEncoder
from naive_rag.local_embeddings import configured_embeddings
from naive_rag.vector_store import PolicyStore, ingest_lock
from evaluate import load_golden, write_report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-dir")
    parser.add_argument("--output",help="new evidence destination; historical smoke is not overwritten")
    args=parser.parse_args()
    golden = load_golden()
    directory, embedder, reranker = advanced_directory(args.db_dir), configured_embeddings(offline=True), LocalCrossEncoder()
    naive_manifest = ROOT / "src/naive_rag/rag_db/desk-policies.json"
    before = hashlib.sha256(naive_manifest.read_bytes()).hexdigest() if naive_manifest.exists() else None
    with ingest_lock(directory):
        store = PolicyStore(directory)
        files, records, provenance = inspect_snapshot(store, index_config(embedder, "structure"))
    products = {info["sku"] for info in provenance.values() if info["kind"] == "catalog"}
    assert len(products) == 200 and len(files) == 11
    shipping = (ROOT / "data/policies/shipping.md").read_bytes().decode("utf-8")
    table = shipping[shipping.index("| Carrier /"):shipping.index("\r\n\r\n", shipping.index("| Carrier /"))]
    assert sum(table in doc for doc, _ in records.values()) == 1
    questions = [
        ("exact-sku", "What are the specifications and catalog base price of SKU MS-VLV-0200?"),
        ("newer-policy", "What is the current unopened stock return window and restocking fee?"),
        ("historical", "For an order placed on September 15, 2025, what return window applies?"),
        ("comparison", "Compare January and October 2025 returns policies."),
        ("table", "What bulk discount applies to 250 selling units of one SKU?"),
        ("current-historical-order", "What is the current return window for an order placed on September 15, 2025?"),
        ("both-boxes-current", "What is the current return window for both unopened boxes?"),
    ]
    report = dict(model_path="real local CPU ONNX",provider_requests=0,catalog_products=len(products),
                  policy_files=len(files)-1,chunks=len(records),shipping_table_intact=True,queries=[])
    for name, question in questions:
        result = retrieve_advanced(question, db_dir=directory,embedder=embedder, reranker=reranker, rewrite=False)
        row = dict(name=name,question=question,trace=result.trace,selected=[asdict(c) for c in result.chunks])
        report["queries"].append(row)
        print(f"{name}: {', '.join(c.chunk_id for c in result.chunks)}",flush=True)
    sku = report["queries"][0]
    report["exact_sku_in_top5"] = any("sku: MS-VLV-0200\n" in c["text"] for c in sku["selected"])
    report["newer_policy_selected"] = any(c["source_file"] == "returns-2025-10.md" for c in report["queries"][1]["selected"])
    report["old_policy_excluded_for_current"] = all(c["source_file"] != "returns-2025-01.md" for c in report["queries"][1]["selected"])
    report["historical_policy_selected"] = any(c["source_file"] == "returns-2025-01.md" for c in report["queries"][2]["selected"])
    report["both_comparison_versions_selected"] = {"returns-2025-01.md","returns-2025-10.md"} <= {c["source_file"] for c in report["queries"][3]["selected"]}
    report["order_date_beats_current_word"] = (any(c["source_file"]=="returns-2025-01.md" for c in report["queries"][5]["selected"])
        and all(c["source_file"]!="returns-2025-10.md" for c in report["queries"][5]["selected"]))
    report["both_boxes_keeps_current_only"] = (any(c["source_file"]=="returns-2025-10.md" for c in report["queries"][6]["selected"])
        and all(c["source_file"]!="returns-2025-01.md" for c in report["queries"][6]["selected"]))
    after = hashlib.sha256(naive_manifest.read_bytes()).hexdigest() if naive_manifest.exists() else None
    report["naive_manifest_unchanged"] = before == after
    output = Path(args.output) if args.output else Path(__file__).resolve().parent / "evidence" / ("local-smoke-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")) / "report.json"
    output.parent.mkdir(parents=True,exist_ok=True)
    saved = write_report(output, report)
    print(f"Evidence: {saved}",flush=True)
    assert all(report[key] for key in ("exact_sku_in_top5","newer_policy_selected","old_policy_excluded_for_current",
                                      "historical_policy_selected","both_comparison_versions_selected","naive_manifest_unchanged",
                                      "order_date_beats_current_word","both_boxes_keeps_current_only"))


if __name__ == "__main__":
    main()
