"""Hybrid Arabic RAG Engine: BM25 + Dense Vector Similarity + Reciprocal Rank Fusion (RRF).

Matches the locked `knowledge_chunks` schema in `docs/atlas_schema.md` (PostgreSQL 16 + pgvector)
and provides an offline-runnable pure-Python reference engine plus RAG evaluation metrics
(`recall_at_k` and `mrr`).
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Sequence

from normalize_arabic import normalize_arabic, tokenize_hybrid

# Exact production PostgreSQL 16 + pgvector + tsv_arabic + RRF query for Atlas Commerce
POSTGRES_HYBRID_RRF_SQL = """
WITH semantic AS (
    SELECT id,
           ROW_NUMBER() OVER (ORDER BY embedding <=> $3::vector) AS rank
    FROM knowledge_chunks
    WHERE tenant_id = $1
      AND deleted_at IS NULL
      AND embedding IS NOT NULL
    ORDER BY embedding <=> $3::vector
    LIMIT 50
),
lexical AS (
    SELECT id,
           ROW_NUMBER() OVER (
               ORDER BY ts_rank_cd(tsv_arabic, plainto_tsquery('simple', $2)) DESC
           ) AS rank
    FROM knowledge_chunks
    WHERE tenant_id = $1
      AND deleted_at IS NULL
      AND tsv_arabic @@ plainto_tsquery('simple', $2)
    ORDER BY ts_rank_cd(tsv_arabic, plainto_tsquery('simple', $2)) DESC
    LIMIT 50
),
fused AS (
    SELECT COALESCE(s.id, l.id) AS id,
           COALESCE(1.0 / (60 + s.rank), 0.0) + COALESCE(1.0 / (60 + l.rank), 0.0) AS rrf_score
    FROM semantic s
    FULL OUTER JOIN lexical l ON s.id = l.id
)
SELECT kc.id, kc.doc_slug, kc.section_title, kc.content_raw, kc.metadata, f.rrf_score
FROM fused f
JOIN knowledge_chunks kc ON kc.id = f.id
WHERE kc.tenant_id = $1
  AND kc.deleted_at IS NULL
ORDER BY f.rrf_score DESC
LIMIT $4;
""".strip()


@dataclass(frozen=True)
class KnowledgeChunk:
    """In-memory mirror of a `knowledge_chunks` row with optional Contextual Retrieval prefix."""

    id: str
    tenant_id: str
    doc_slug: str
    section_title: str
    content_raw: str
    embedding: tuple[float, ...]
    context_prefix: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    deleted_at: str | None = None

    @property
    def contextualized_text(self) -> str:
        if self.context_prefix:
            return f"{self.context_prefix.strip()} {self.content_raw.strip()}"
        return self.content_raw.strip()

    @property
    def content_norm(self) -> str:
        return normalize_arabic(self.contextualized_text)


def rrf(result_lists: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion (RRF) across ranked document ID lists.

    Returns a descending list of `(doc_id, rrf_score)` tuples.
    """
    if k <= 0:
        raise ValueError("RRF smoothing constant k must be positive")
    scores: dict[str, float] = {}
    for results in result_lists:
        for rank, doc_id in enumerate(results, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (k + rank))
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two dense embedding vectors."""
    if len(vec_a) != len(vec_b) or not vec_a:
        raise ValueError("Vectors must be non-empty and have identical dimensions")
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class BM25Index:
    """Pure-Python BM25Okapi lexical retriever over normalized Arabic + English tokens."""

    def __init__(self, docs: dict[str, list[str]], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_freqs: dict[str, Counter[str]] = {doc_id: Counter(tokens) for doc_id, tokens in docs.items()}
        self.doc_lens: dict[str, int] = {doc_id: len(tokens) for doc_id, tokens in docs.items()}
        self.num_docs = len(docs)
        self.avg_dl = (sum(self.doc_lens.values()) / self.num_docs) if self.num_docs else 1.0

        df: Counter[str] = Counter()
        for counts in self.doc_freqs.values():
            for term in counts:
                df[term] += 1
        self.idf: dict[str, float] = {
            term: math.log(1.0 + (self.num_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def search(self, query_tokens: Sequence[str], *, top_k: int = 50) -> list[tuple[str, float]]:
        scores: list[tuple[str, float]] = []
        for doc_id, freqs in self.doc_freqs.items():
            score = 0.0
            dl = self.doc_lens[doc_id]
            for term in query_tokens:
                tf = freqs.get(term, 0)
                if tf == 0:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_dl))
                score += idf * ((tf * (self.k1 + 1.0)) / denom)
            if score > 0.0:
                scores.append((doc_id, score))
        scores.sort(key=lambda item: (-item[1], item[0]))
        return scores[:top_k]


class HybridArabicRetriever:
    """Tenant-scoped hybrid retriever combining Arabic-normalized BM25, vector search, and RRF."""

    def __init__(self, chunks: Sequence[KnowledgeChunk]) -> None:
        self._chunks_by_id: dict[str, KnowledgeChunk] = {c.id: c for c in chunks}

    def search(
        self,
        *,
        tenant_id: str,
        query_text: str,
        query_embedding: Sequence[float],
        top_k: int = 5,
        candidate_k: int = 50,
        rrf_k: int = 60,
    ) -> list[tuple[KnowledgeChunk, float]]:
        active_chunks = [
            chunk
            for chunk in self._chunks_by_id.values()
            if chunk.tenant_id == tenant_id and chunk.deleted_at is None
        ]
        if not active_chunks:
            return []

        bm25 = BM25Index({c.id: tokenize_hybrid(c.contextualized_text) for c in active_chunks})
        bm25_ranked = [doc_id for doc_id, _ in bm25.search(tokenize_hybrid(query_text), top_k=candidate_k)]

        vector_scored = [
            (c.id, cosine_similarity(query_embedding, c.embedding))
            for c in active_chunks
        ]
        vector_scored.sort(key=lambda item: (-item[1], item[0]))
        vector_ranked = [doc_id for doc_id, _ in vector_scored[:candidate_k]]

        fused = rrf([bm25_ranked, vector_ranked], k=rrf_k)
        return [(self._chunks_by_id[doc_id], score) for doc_id, score in fused[:top_k]]


def recall_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    """Compute Recall@k: fraction of relevant documents retrieved in the top k results."""
    if not relevant_ids:
        raise ValueError("relevant_ids must be non-empty")
    top_slice = set(retrieved_ids[:k])
    return len(top_slice & relevant_ids) / len(relevant_ids)


def mrr(ranked_runs: Sequence[tuple[Sequence[str], set[str]]]) -> float:
    """Compute Mean Reciprocal Rank (MRR) across evaluation queries."""
    if not ranked_runs:
        raise ValueError("ranked_runs must be non-empty")
    reciprocal_sum = 0.0
    for retrieved_ids, relevant_ids in ranked_runs:
        rr = 0.0
        for rank, doc_id in enumerate(retrieved_ids, start=1):
            if doc_id in relevant_ids:
                rr = 1.0 / rank
                break
        reciprocal_sum += rr
    return reciprocal_sum / len(ranked_runs)
