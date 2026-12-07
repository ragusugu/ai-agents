"""Isolated advanced index, using shared guarded persistence and scoped synchronization."""

import hashlib
import json
import os
import time

from model import DeskError
from naive_rag.local_embeddings import configured_embeddings, project_path, validate_vectors
from naive_rag.rag_chunker import load_policies
from naive_rag.vector_store import PolicyStore, ingest_lock, fingerprint_id
from .chunking import policy_chunks, PARSER_VERSION, POLICY_FAMILIES
from .catalog import load_catalog, catalog_chunks

DEFAULT_ADVANCED_DB = "src/advanced_rag/rag_db"


def advanced_directory(value=None):
    directory = project_path(value or os.environ.get("DESK_ADVANCED_DB_DIR", DEFAULT_ADVANCED_DB))
    from naive_rag.local_embeddings import DEFAULT_RAG_DB_DIR
    if directory == project_path(DEFAULT_RAG_DB_DIR):
        raise DeskError("Advanced RAG requires a separate index; the Challenge 4 default database is protected.")
    return directory


def index_config(embedder, strategy):
    if strategy not in ("structure", "fixed"):
        raise DeskError("Advanced chunk strategy must be structure or fixed.")
    return dict(schema_version=1, advanced_schema=1, embedding=embedder.fingerprint,
                strategy=strategy, parser=PARSER_VERSION, target_tokens=240,
                policy_families=POLICY_FAMILIES, catalog="complete-csv-rows-v1")


def inspect_snapshot(store, config):
    files, records = store.inspect(config)
    expected = {item for entry in files.values() for item in entry["chunk_ids"]}
    if expected != set(records):
        raise DeskError("Advanced index has missing/stale chunks; re-ingest its sources.")
    provenance = {}
    for name, entry in files.items():
        details = entry.get("provenance", {})
        if set(details) != set(entry["chunk_ids"]):
            raise DeskError("Advanced index provenance is incomplete; re-ingest its sources.")
        for cid, info in details.items():
            doc, meta = records[cid]
            if (not isinstance(info, dict) or meta.get("source_file") != name
                    or meta.get("file_sha256") != entry["sha256"]
                    or meta.get("source_path") != entry["source_path"]
                    or cid != f"{name}#{meta.get('chunk_index')}"
                    or meta.get("fingerprint") != fingerprint_id(config)
                    or meta.get("document_sha256") != hashlib.sha256(doc.encode()).hexdigest()
                    or doc != info.get("header", "") + info.get("body", "")):
                raise DeskError("Advanced index source/provenance integrity check failed.")
            provenance[cid] = dict(info, source_path=entry["source_path"], file_sha256=entry["sha256"])
    return files, records, provenance


def ingest_sources(source, *, kind="policy", strategy="structure", db_dir=None, embedder=None, reset=False, progress=None,
                   store=None,source_identity=None):
    start = time.perf_counter()
    source_path, directory = project_path(source), advanced_directory(db_dir)
    identity=str(source_identity).rstrip('/') if source_identity is not None else None
    def emit(kind, message):
        if progress:
            progress(dict(kind=kind, message=message))
    emit("loading_sources", f"Reading advanced {kind} source: {source_path}")
    if kind == "policy":
        sources = load_policies(source_path)
        catalog_rows = None
    elif kind == "catalog" and source_path.is_file() and source_path.suffix.lower() == ".csv":
        catalog_source, catalog_rows = load_catalog(source_path)
        sources = [catalog_source]
    else:
        raise DeskError("Catalog adapter requires one CSV file; policy ingest requires UTF-8 Markdown.")
    embedder = embedder if embedder is not None else configured_embeddings()
    embedder.prepare()
    config = index_config(embedder, strategy)
    # Stage every document/token-budget check before the first persistent change.
    staged = {s.name: (policy_chunks(s, embedder.tokenizer, strategy=strategy) if kind == "policy"
                       else catalog_chunks(s, catalog_rows, embedder.tokenizer)) for s in sources}
    try:
        with ingest_lock(directory):
            store = store if store is not None else PolicyStore(directory)
            if reset:
                previous, records = store.inspect(config, reset=True)
            else:
                previous, records, _ = inspect_snapshot(store, config)
            selected = {s.name for s in sources}
            removed = {name for name, entry in previous.items() if source_path.is_dir()
                       and (entry['source_path'].rsplit('/',1)[0]==identity if identity is not None else project_path(entry["source_path"]).parent==source_path) and name not in selected}
            files = {name: entry for name, entry in previous.items() if name not in removed}
            changed, updated, unchanged, embedded = [], 0, 0, 0
            for s in sources:
                path = (identity+'/'+s.name if source_path.is_dir() else identity) if identity is not None else str(source_path/s.name if source_path.is_dir() else source_path)
                old = previous.get(s.name)
                if old and old["source_path"] != path:
                    raise DeskError(f"Filename collision for {s.name}; use a distinct source name/index.")
                if old and old["sha256"] == s.sha256:
                    unchanged += 1
                    continue
                chunks, vectors = staged[s.name], []
                emit("embedding", f"Embedding {len(chunks)} advanced chunks from {s.name}")
                batch_size = getattr(embedder, "batch_size", 8)
                for offset in range(0, len(chunks), batch_size):
                    part = chunks[offset:offset + batch_size]
                    vectors.extend(validate_vectors(embedder.embed_documents([c.text for c in part]), len(part), embedder.dimension))
                    emit("embedded_batch", f"Embedded {min(offset + batch_size, len(chunks))}/{len(chunks)} from {s.name}")
                files[s.name] = dict(source_path=path, sha256=s.sha256, chunk_ids=[c.chunk_id for c in chunks],
                                    provenance={c.chunk_id: c.provenance for c in chunks})
                changed.append((chunks, vectors))
                updated += 1
                embedded += len(chunks)
            expected = {cid for entry in files.values() for cid in entry["chunk_ids"]}
            stale = sorted(set(records) - expected)
            if changed or removed or reset or not store.manifest_path.exists():
                store.publish(config, files, changed, stale, reset=reset, progress=progress)
            inspect_snapshot(store, config)
        return dict(source=str(source_path), source_kind=kind, db_dir=str(directory), strategy=strategy,
            fingerprint=fingerprint_id(config),
            files_total=len(sources), indexed_files_total=len(files), files_updated=updated, files_unchanged=unchanged,
            files_removed=len(removed), chunks_total=len(expected), embedded_chunks=embedded, chunks_removed=len(stale),
            catalog_products=len(catalog_rows) if catalog_rows is not None else None,
            latency_s=round(time.perf_counter() - start, 3), embed_model=embedder.model_name, local_only=True)
    except DeskError:
        raise
    except Exception as exc:
        raise DeskError(f"Advanced ingest failed: {type(exc).__name__}: {exc}") from exc
