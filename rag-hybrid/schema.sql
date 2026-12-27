-- Atlas Commerce Hybrid Arabic RAG Schema & RRF Query (Chapter 19 — 2027 Edition)
-- Aligned verbatim with `docs/atlas_schema.md` (PostgreSQL 16+ with pgcrypto and pgvector).

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    doc_slug          VARCHAR(128) NOT NULL,
    section_title     VARCHAR(200) NOT NULL,
    content_raw       TEXT NOT NULL,
    content_norm      TEXT NOT NULL,
    embedding         VECTOR(1536),
    tsv_arabic        TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content_norm)) STORED,
    metadata          JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by        UUID REFERENCES users(id),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at        TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_tenant_doc
    ON knowledge_chunks (tenant_id, doc_slug) WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_tsv
    ON knowledge_chunks USING GIN (tsv_arabic);

CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_embedding_hnsw
    ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    WHERE deleted_at IS NULL AND embedding IS NOT NULL;

-- Parameterized Hybrid Search Query (PostgreSQL FTS tsvector + pgvector + Reciprocal Rank Fusion)
-- Note: Native PostgreSQL `ts_rank_cd` is cover-density FTS (for true BM25 in Postgres, install `pg_search` / `VectorChord-BM25`).
-- Run `SET LOCAL hnsw.iterative_scan = strict_order;` (pgvector 0.8+) inside the transaction to prevent multi-tenant post-filter recall starvation.
-- $1 = tenant_id (UUID)
-- $2 = OR-joined normalized tokens from Python (e.g. 'ارجاع | حذاء | atl-shoe-42-blk' after stopword removal)
-- $3 = query embedding vector (VECTOR(1536))
-- $4 = top_k (e.g., 20 candidates sent to Reranker)
/*
SET LOCAL hnsw.iterative_scan = strict_order;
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
               ORDER BY ts_rank_cd(tsv_arabic, to_tsquery('simple', $2)) DESC
           ) AS rank
    FROM knowledge_chunks
    WHERE tenant_id = $1
      AND deleted_at IS NULL
      AND tsv_arabic @@ to_tsquery('simple', $2)
    ORDER BY ts_rank_cd(tsv_arabic, to_tsquery('simple', $2)) DESC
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
*/
