"""Bounded retrieve-20 / local cross-encoder / keep-5 integration seam."""

from dataclasses import dataclass
from itertools import islice
import math
import time

from model import DeskError
from naive_rag.retrieval import RetrievedChunk, retrieve_chunks
from .local_cross_encoder import configured_reranker
from .lexical import reciprocal_rank_fusion


@dataclass(frozen=True)
class RankedCandidate:
    chunk: RetrievedChunk
    retrieval_rank: int
    rerank_score: float
    pair_tokens: int


@dataclass(frozen=True)
class RerankResult:
    ranked: tuple[RankedCandidate, ...]
    fingerprint: dict
    elapsed_s: float
    load_s: float = 0.0
    inference_s: float = 0.0
    provider_requests: int = 0
    fallback_used: bool = False

    @property
    def selected(self):
        return self.ranked[:5]

    @property
    def chunks(self):
        """Original chunks for the existing citation/prompt helpers; scores stay separate."""
        return [item.chunk for item in self.selected]


def select_reranked_candidates(result):
    """Keep retrieval consensus alongside cross-encoder evidence, with bounded RRF.

    Raw logits remain available in result.ranked; they are not probabilities.
    Reduce dependence on a cross-encoder false negative using retrieval consensus.
    """
    retrieval = sorted(result.ranked, key=lambda item: item.retrieval_rank)
    fused = reciprocal_rank_fusion(
        [(item.chunk.chunk_id, item.chunk.score) for item in retrieval],
        [(item.chunk.chunk_id, item.rerank_score) for item in result.ranked], limit=5)
    by_id = {item.chunk.chunk_id: item.chunk for item in result.ranked}
    return [by_id[cid] for cid, _ in fused], [dict(id=cid, rank_score=score) for cid, score in fused]


def rerank_candidates(question, candidates, *, reranker=None):
    if not isinstance(question, str) or not question.strip():
        raise DeskError("Reranker question must not be empty.")
    candidates = tuple(islice(candidates, 21))
    if len(candidates) > 20:
        raise DeskError("Local reranking accepts at most 20 candidates; none were silently discarded.")
    seen = set()
    for chunk in candidates:
        if (not isinstance(chunk, RetrievedChunk) or not isinstance(chunk.source_file, str)
                or not chunk.source_file or type(chunk.chunk_index) is not int or chunk.chunk_index < 1
                or chunk.chunk_id != f"{chunk.source_file}#{chunk.chunk_index}"
                or not isinstance(chunk.text, str) or not chunk.text.strip()
                or isinstance(chunk.score, bool) or not isinstance(chunk.score, (int, float))
                or not math.isfinite(chunk.score)):
            raise DeskError("Reranker candidate has invalid source, citation ID, text or retrieval score.")
        if chunk.chunk_id in seen:
            raise DeskError(f"Duplicate reranker candidate ID: {chunk.chunk_id}.")
        seen.add(chunk.chunk_id)
    if not candidates:
        return RerankResult((), {}, 0.0)
    started = time.perf_counter()
    reranker = reranker if reranker is not None else configured_reranker()
    try:
        result = reranker.score_pairs(question, [chunk.text for chunk in candidates])
        if (len(result.scores) != len(candidates) or len(result.token_counts) != len(candidates)
                or any(isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score)
                       for score in result.scores)
                or any(type(count) is not int or not 1 <= count <= 512 for count in result.token_counts)):
            raise ValueError("reranker must return one finite score and valid pair-token count per candidate")
        ranked = tuple(sorted((RankedCandidate(chunk, index + 1, float(score), tokens)
            for index, (chunk, score, tokens) in enumerate(zip(candidates, result.scores, result.token_counts))),
            key=lambda item: (-item.rerank_score, item.retrieval_rank)))
        return RerankResult(ranked, dict(result.fingerprint), time.perf_counter() - started,
                            result.load_s, result.inference_s)
    except DeskError:
        raise
    except Exception as exc:
        raise DeskError(f"Local reranking failed: {type(exc).__name__}: {exc}. "
                        "LLM fallback is deferred; no cloud call was made.") from exc


def retrieve_and_rerank(question, *, db_dir=None, embedder=None, reranker=None):
    """Read existing dense candidates, then rerank. No indexing or answer-provider call.

    This isolated API does not change Desk /ask or claim hybrid/catalog retrieval.
    Oversized existing fixed-window chunks fail clearly rather than being trimmed.
    """
    candidates = retrieve_chunks(question, db_dir=db_dir, top_k=20, embedder=embedder)
    return rerank_candidates(question, candidates, reranker=reranker)
