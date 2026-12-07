"""Tenant PG snapshot adapter for the existing C5 hybrid/date/rerank pipeline."""
from advanced_rag.ingest import index_config,inspect_snapshot
from advanced_rag.lexical import bm25,reciprocal_rank_fusion
from advanced_rag.metadata import applicable_ids
from advanced_rag.reranking import rerank_candidates,select_reranked_candidates
from naive_rag.retrieval import RetrievedChunk
from production.ingest import PolicyStore
from model import DeskError


def search(store,p,c,query,embedder,vector,*,reranker=None):
    manifest=c.execute('SELECT config FROM sugan_advanced_policy_indexes').fetchone()
    if manifest is None:return None
    config=index_config(embedder,manifest['config']['strategy'])
    _,records,provenance=inspect_snapshot(PolicyStore(store,p,None,mode='advanced',read_only=True,connection=c),config)
    eligible=applicable_ids(query,provenance)
    if not eligible:return [],{'mode':'advanced','selected':[],'provider_requests':0}
    wire='['+','.join(str(x) for x in vector)+']'
    # Eligibility is applied in SQL before top-k, so obsolete versions cannot
    # crowd the correct historical/current version out of the dense pool.
    result=c.execute("SELECT citation_id,1-(embedding<=>%s::vector) AS score FROM sugan_documents WHERE name=ANY(%s) ORDER BY embedding<=>%s::vector,citation_id LIMIT 20",
        (wire,['advanced:'+cid for cid in sorted(eligible)],wire)).fetchall()
    dense=[(r['citation_id'],float(r['score'])) for r in result]
    lexical=bm25(query,{cid:records[cid][0] for cid in eligible})
    pool=reciprocal_rank_fusion(dense,lexical)
    chunks=[RetrievedChunk(cid,records[cid][1]['source_file'],records[cid][1]['chunk_index'],dict(dense).get(cid,0.0),records[cid][0]) for cid,_ in pool]
    ranked=rerank_candidates(query,chunks,reranker=reranker) if chunks else None
    selected,selection=select_reranked_candidates(ranked) if ranked else ([],[])
    return selected,{'mode':'advanced','dense_ids':[cid for cid,_ in dense],'lexical_ids':[cid for cid,_ in lexical],
        'selected':[r.chunk_id for r in selected],'selection_scores':selection,'provider_requests':0,'reranker':ranked.fingerprint if ranked else None}
