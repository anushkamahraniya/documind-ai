# Research Notes: Retrieval-Augmented Generation

## Why retrieval-augmented generation
Large language models store knowledge in their weights, which are frozen after training. They
cannot know private or recent documents and can produce fluent but unsupported answers.
Retrieval-augmented generation (RAG) retrieves relevant passages at question time and asks the
model to answer only from them, which makes every claim traceable to a source.

## Dense retrieval
A **bi-encoder** such as BGE encodes the query and each passage independently into vectors.
Passages are embedded once at indexing time, so search over millions of passages is fast.
The weakness is that a passage is compressed into one vector before the question is known.

## Sparse retrieval
BM25 ranks passages by matching query terms, weighting rare terms higher and normalising for
passage length. It excels at exact identifiers such as error codes and product names, but it
cannot match synonyms.

## Hybrid retrieval and fusion
Dense and sparse retrieval fail on different queries, so combining them usually improves recall.
Reciprocal Rank Fusion merges ranked lists using only ranks: each passage scores 1/(k + rank) in
every list, with k = 60 as a common default.

## Reranking
A **cross-encoder** reads the query and passage together, so every query token can attend to every
passage token. It is far more accurate than a bi-encoder but too slow for first-stage search, so it
is used to rerank the top 20 to 50 candidates.

## Open questions
- How much does semantic chunking improve over sentence-aware chunking on our data?
- What reranker score threshold best separates answerable from unanswerable questions?
