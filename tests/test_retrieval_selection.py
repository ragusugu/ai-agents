"""Generic relevance selection checks, independent of business source names."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from naive_rag.retrieval import RetrievedChunk
from advanced_rag.reranking import RankedCandidate, RerankResult, select_reranked_candidates


class Selection(unittest.TestCase):
    def result(self, order):
        return RerankResult(tuple(RankedCandidate(RetrievedChunk(f'fixture.md#{i}','fixture.md',i,.5,f'Original text {i}'),i,-float(rank),100)
                                 for rank,i in enumerate(order)),{},0)

    def test_consensus_retrieval_hit_survives_cross_encoder_false_negative(self):
        result=self.result([2,3,17,7,15,18,20,16,4,5,9,1,19,6,8,11,10,12,13,14])
        chunks,trace=select_reranked_candidates(result)
        self.assertEqual(len(chunks),5)
        self.assertIn('fixture.md#1',[c.chunk_id for c in chunks])
        self.assertEqual(chunks[0].chunk_id,'fixture.md#2')
        self.assertEqual(result.ranked[0].rerank_score,0)
        self.assertEqual([x['id'] for x in trace],[c.chunk_id for c in chunks])
        self.assertTrue(all(c.text==f'Original text {c.chunk_index}' for c in chunks))

    def test_agreement_short_pool_and_empty_pool_remain_bounded(self):
        for order in ([],[1],[1,2,3],list(range(1,21))):
            with self.subTest(order=order):
                chunks,_=select_reranked_candidates(self.result(order))
                self.assertEqual([c.chunk_index for c in chunks],order[:5])

if __name__=='__main__':unittest.main()
