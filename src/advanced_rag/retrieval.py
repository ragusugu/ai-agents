"""Validated dense/BM25/RRF, local top-20 rerank, date selection and traces."""

from dataclasses import dataclass, asdict
import hashlib
import json
import time

from model import DeskError
from naive_rag.local_embeddings import configured_embeddings, validate_vectors
from naive_rag.retrieval import RetrievedChunk
from naive_rag.vector_store import PolicyStore, ingest_lock
from .ingest import advanced_directory, index_config, inspect_snapshot
from .lexical import bm25, reciprocal_rank_fusion
from .metadata import applicable_ids
from .reranking import rerank_candidates, select_reranked_candidates
from .rewriting import rewrite_query


@dataclass(frozen=True)
class RetrievalResult:
    chunks: list
    trace: dict
    usage: dict


def retrieve_advanced(question, *, db_dir=None, embedder=None, reranker=None, history=None,
                      model=None, rewrite=True, hybrid=True, rerank=True, filter_dates=True, client=None, progress=None,
                      policies_only=False):
    if not isinstance(question, str) or not question.strip():
        raise DeskError("The advanced RAG question must not be empty.")
    started = time.perf_counter()
    directory = advanced_directory(db_dir)
    if not (directory / "desk-policies.json").is_file():
        raise DeskError(f"Advanced index not found at {directory}; ingest policies with --rag-mode advanced and use the separate catalog adapter.")
    def emit(kind, message):
        if progress:
            progress(dict(kind=kind, message=message))
    if rewrite and history:
        emit("query_rewrite", "Resolving the follow-up from prior successful turns…")
    query, usage, rewritten = (rewrite_query(question, history, model=model, client=client) if rewrite else
                               (question, {"inputTokens": 0, "outputTokens": 0}, dict(used=False)))
    embedder = embedder if embedder is not None else configured_embeddings(offline=True)
    try:
        emit("candidate_search", "Searching the isolated advanced index…")
        with ingest_lock(directory):
            store = PolicyStore(directory)
            saved = json.loads(store.manifest_path.read_text(encoding="utf-8"))
            config = index_config(embedder, saved["config"]["strategy"])
            files, records, provenance = inspect_snapshot(store, config)
            eligible = applicable_ids(query, provenance) if filter_dates else set(records)
            if policies_only:
                eligible = {cid for cid in eligible if provenance[cid]["kind"] == "policy"}
            if not eligible:
                return RetrievalResult([], dict(query=query, rewrite=rewritten, elapsed_s=time.perf_counter() - started), usage)
            vector = validate_vectors([embedder.embed_query(query)], 1, embedder.dimension)[0]
            names = sorted({records[cid][1]["source_file"] for cid in eligible})
            result = store.collection.query(query_embeddings=[vector], n_results=min(20, len(eligible)),
                where={"source_file": {"$in": names}}, include=["distances"])
            dense = [(cid, float(1 - distance)) for cid, distance in zip(result["ids"][0], result["distances"][0])]
            if any(cid not in eligible for cid, _ in dense):
                raise DeskError("Dense search returned a candidate outside the selected source snapshot.")
            lexical = bm25(query, {cid: records[cid][0] for cid in eligible}) if hybrid else []
            pool = reciprocal_rank_fusion(dense, lexical) if hybrid else dense
            dense_scores = dict(dense)
            chunks = [RetrievedChunk(cid, records[cid][1]["source_file"], records[cid][1]["chunk_index"],
                                     dense_scores.get(cid, 0.0), records[cid][0]) for cid, _ in pool]
            # Copy provenance before releasing the index lock so all scoring uses one snapshot.
            snapshot = dict(corpus_fingerprint=saved["fingerprint"],
                sources={name: entry["sha256"] for name, entry in files.items()},
                provenance={cid: {**{key: value for key, value in provenance[cid].items() if key != "body"},
                    "body_sha256": hashlib.sha256(provenance[cid]["body"].encode()).hexdigest()} for cid, _ in pool})
        if rerank and chunks:
            emit("local_reranking", f"Scoring {len(chunks)} candidates with the local CPU cross-encoder…")
        ranked = rerank_candidates(query, chunks, reranker=reranker) if rerank else None
        selected, selection = select_reranked_candidates(ranked) if ranked else (chunks[:5], [])
        trace = dict(original=question, query=query, rewrite=rewritten, dense=dense, bm25=lexical,
            rrf=pool if hybrid else [], candidate_ids=[c.chunk_id for c in chunks],
            ranked=[dict(id=item.chunk.chunk_id, logit=item.rerank_score, pair_tokens=item.pair_tokens,
                         retrieval_rank=item.retrieval_rank) for item in ranked.ranked] if ranked else [],
            selected=[c.chunk_id for c in selected], reranker=ranked.fingerprint if ranked else None,
            selection_policy="retrieval_cross_encoder_rrf_k60" if ranked else "retrieval_order",
            selection_scores=selection,
            rerank_elapsed_s=ranked.elapsed_s if ranked else 0.0, filter_dates=filter_dates,
            elapsed_s=time.perf_counter() - started, provider_requests_for_reranking=0, **snapshot)
        if policies_only:
            trace["policies_only"] = True
        return RetrievalResult(selected, trace, usage)
    except DeskError:
        raise
    except Exception as exc:
        raise DeskError(f"Advanced retrieval failed: {type(exc).__name__}: {exc}. No fallback was used.") from exc
