"""Separate full CSV catalog adapter; Markdown /ingest keeps its original contract."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import re

from model import DeskError
from naive_rag.rag_chunker import PolicySource
from .chunking import DocumentChunk


def load_catalog(path):
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        required = {"sku", "name", "category", "unit_price", "stock", "specs"}
        if not required <= set(reader.fieldnames or ()):
            raise ValueError("missing required CSV columns")
        rows, seen = [], set()
        for index, row in enumerate(reader, 1):
            if (None in row or any(row.get(key) is None for key in required)
                    or not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+", row["sku"])
                    or row["sku"] in seen or not row["name"].strip() or not row["specs"].strip()):
                raise ValueError(f"invalid or duplicate product at row {index}")
            price = Decimal(row["unit_price"])
            stock = int(row["stock"])
            if not price.is_finite() or price < 0 or stock < 0 or str(stock) != row["stock"]:
                raise ValueError(f"invalid price/stock at row {index}")
            seen.add(row["sku"])
            rows.append(row)
        return PolicySource(path.name, hashlib.sha256(raw).hexdigest(), text), rows
    except (OSError, UnicodeError, ValueError, InvalidOperation, csv.Error) as exc:
        raise DeskError(f"Cannot read full catalog {path}: {exc}") from exc


def catalog_chunks(source, rows, tokenizer):
    chunks = []
    for index, row in enumerate(rows, 1):
        # Preserve original decimal/string values; no float conversion or source writes.
        body = "\n".join(f"{key}: {value}" for key, value in row.items())
        text = f"Catalog product: {row['sku']} — {row['name']}\n" + body
        if len(tokenizer.encode(text).ids) > 512:
            raise DeskError(f"Catalog product {row['sku']} exceeds the embedding budget; no fields were truncated.")
        provenance = dict(kind="catalog", title=row["name"], section=row["category"], effective_date="",
                          version="", family="catalog", sku=row["sku"], row=index, body=body,
                          header=text[:-len(body)], start=None, end=None)
        chunks.append(DocumentChunk(f"{source.name}#{index}", source.name, index, source.sha256,
                                    len(tokenizer.encode(text).ids), text, provenance))
    return chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--db-dir")
    parser.add_argument("--strategy", choices=("fixed", "structure"), default="structure")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    from naive_rag.local_embeddings import configured_embeddings
    from .ingest import ingest_sources
    result = ingest_sources(args.source, kind="catalog", strategy=args.strategy, db_dir=args.db_dir,
                            embedder=configured_embeddings(offline=args.offline))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
