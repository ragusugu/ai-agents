# Challenge 5: step by step

1. **Step 1:** Load ten policies and all 200 catalog products, using separate ingestion for the catalog.
2. **Step 2:** Split policies on headings, keep tables whole, and preserve each product as one record.
3. **Step 3:** Store records and local search data in the separate advanced Chroma database.
4. **Step 4:** Choose advanced Ask mode for this pipeline; ordinary conversation uses Sonnet.
5. **Step 5:** Kimi can rewrite a follow-up using previous successful conversation, creating a standalone search question.
6. **Step 6:** Select the applicable policy version, then combine local keyword and meaning searches into at most twenty candidates.
7. **Step 7:** A local reranker chooses the best five passages, keeping their original source references.
8. **Step 8:** Kimi answers the original question using those passages and adds source citations.
9. **Step 9:** Check citation formatting; chat records accepted turns and visibly rejects failed or interrupted drafts.
10. **Step 10:** Separately, test forty fixed questions against expected source chunks, measuring retrieval results and asking Kimi Judge to assess answer support.
11. **Step 11:** Validate saved judge formatting and evidence offline, then obtain human review; judging is not performed on every chat reply.

Human review and the remaining q16 issue are pending. No output cleanup or fresh live-provider run has happened.
