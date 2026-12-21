"""Deterministic verification suite for Chapter 19 Arabic Hybrid RAG (BM25 + Vectors + RRF)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

RAG_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAG_DIR))

from hybrid_rrf import (  # noqa: E402
    POSTGRES_HYBRID_RRF_SQL,
    HybridArabicRetriever,
    KnowledgeChunk,
    mrr,
    recall_at_k,
    rrf,
)
from normalize_arabic import normalize_arabic, tokenize_hybrid  # noqa: E402


def test_normalize_arabic_unifies_variants_diacritics_tatweel_and_digits() -> None:
    """Normalization must fold Alef, Teh Marbuta, Alef Maksura, Tashkeel, Tatweel, and Arabic-Indic digits."""
    raw = "إرْجَاعُ المُنْتَجَاتِ خِلالَ ١٤ يَوْماً — سياسةُ الـإرجـاعِ لـِ ATL-SHIRT-L-NVY في الفروعِ الأخرى"
    norm = normalize_arabic(raw)

    assert "ارجاع" in norm
    assert "سياسه" in norm
    assert "14" in norm
    assert "الاخرى" not in norm
    assert "الاخري" in norm
    assert "atl-shirt-l-nvy" in norm
    # Ensure no Tatweel or diacritics remain
    assert "ـ" not in norm
    assert "\u064e" not in norm  # fatha


def test_normalize_arabic_matches_query_and_indexed_text_equally() -> None:
    """Variant spellings of the same Arabic query must produce identical normalized output."""
    indexed = "شروط استبدال الأحذية وإرجاع الفاتورة خلال ٧ أيام على مستوى الفروع"
    query = "شروط استبدال الاحذيه وارجاع الفاتوره خلال 7 ايام علي مستوي الفروع"
    assert normalize_arabic(indexed) == normalize_arabic(query)


def test_tokenize_hybrid_preserves_skus_and_arabic_terms() -> None:
    """Mixed Arabic + English SKU strings must preserve full SKU tokens for BM25 exact match."""
    tokens = tokenize_hybrid("كم سعر الصنف ATL-SHOE-42-BLK في فرع بغداد؟")
    assert "atl-shoe-42-blk" in tokens
    assert "بغداد" in tokens
    assert "سعر" in tokens


def test_rrf_boosts_documents_strong_in_both_signals() -> None:
    """A document ranked well by both BM25 and Vector search must outrank single-signal outliers."""
    bm25_list = ["doc_exact_only", "doc_both", "doc_noise_a"]
    vector_list = ["doc_semantic_only", "doc_both", "doc_noise_b"]

    fused = rrf([bm25_list, vector_list], k=60)
    top_id, top_score = fused[0]
    assert top_id == "doc_both"
    expected_score = (1.0 / 62.0) + (1.0 / 62.0)
    assert math.isclose(top_score, expected_score, rel_tol=1e-9)


def test_hybrid_retriever_beats_single_signal_and_enforces_tenant_isolation() -> None:
    """Hybrid retriever must find exact SKU + Arabic policy chunks while isolating tenants and soft deletes."""
    chunks = [
        KnowledgeChunk(
            id="chunk-return-policy",
            tenant_id="tenant-atlas",
            doc_slug="return-policy-2027",
            section_title="سياسة الإرجاع والاستبدال",
            context_prefix="هذا المقطع من دليل سياسات منصة أطلس 2027، قسم الإرجاع للفروع.",
            content_raw="يُقبل إرجاع الأحذية ذات الرمز ATL-SHOE-42-BLK خلال ١٤ يوماً مع أصل الفاتورة.",
            embedding=(0.82, 0.57, 0.0),
        ),
        KnowledgeChunk(
            id="chunk-shipping",
            tenant_id="tenant-atlas",
            doc_slug="shipping-fees-2027",
            section_title="رسوم التوصيل",
            context_prefix="دليل منصة أطلس 2027، قسم الشحن.",
            content_raw="رسوم التوصيل داخل بغداد 5,000 دينار عراقي ومجانية للطلبات فوق 100,000 دينار.",
            embedding=(0.15, 0.98, 0.0),
        ),
        KnowledgeChunk(
            id="chunk-soft-deleted",
            tenant_id="tenant-atlas",
            doc_slug="old-return-policy-2024",
            section_title="سياسة قديمة محذوفة",
            content_raw="سياسة قديمة: إرجاع ATL-SHOE-42-BLK خلال 30 يوماً.",
            embedding=(0.99, 0.10, 0.0),
            deleted_at="2026-12-01T00:00:00Z",
        ),
        KnowledgeChunk(
            id="chunk-rival-tenant",
            tenant_id="tenant-rival",
            doc_slug="rival-policy",
            section_title="سياسة متجر منافس",
            content_raw="إرجاع ATL-SHOE-42-BLK مجاني مدى الحياة.",
            embedding=(0.99, 0.10, 0.0),
        ),
    ]

    retriever = HybridArabicRetriever(chunks)
    results = retriever.search(
        tenant_id="tenant-atlas",
        query_text="ما مدة ارجاع الحذاء ATL-SHOE-42-BLK؟",
        query_embedding=(0.80, 0.60, 0.0),
        top_k=5,
    )

    returned_ids = [chunk.id for chunk, _ in results]
    assert returned_ids[0] == "chunk-return-policy"
    assert "chunk-soft-deleted" not in returned_ids
    assert "chunk-rival-tenant" not in returned_ids


def test_recall_at_k_and_mrr_metrics() -> None:
    """Evaluation metrics must compute exact Recall@k and Mean Reciprocal Rank."""
    assert math.isclose(recall_at_k(["a", "b", "c", "d", "e"], {"c", "e"}, k=5), 1.0)
    assert math.isclose(recall_at_k(["a", "b", "c", "d", "e"], {"c", "z"}, k=3), 0.5)
    assert math.isclose(recall_at_k(["a", "b", "c"], {"z"}, k=3), 0.0)

    score_mrr = mrr(
        [
            (["d1", "d2", "d3"], {"d1"}),  # rank 1 -> 1.0
            (["d1", "d2", "d3"], {"d2"}),  # rank 2 -> 0.5
            (["d1", "d2", "d3"], {"d9"}),  # not found -> 0.0
        ]
    )
    assert math.isclose(score_mrr, (1.0 + 0.5 + 0.0) / 3.0, rel_tol=1e-9)


def test_schema_sql_matches_locked_atlas_schema() -> None:
    """schema.sql and POSTGRES_HYBRID_RRF_SQL must align with locked docs/atlas_schema.md."""
    schema_text = (RAG_DIR / "schema.sql").read_text(encoding="utf-8")
    for token in [
        "CREATE TABLE IF NOT EXISTS knowledge_chunks",
        "tenant_id",
        "content_norm",
        "VECTOR(1536)",
        "tsv_arabic",
        "to_tsvector('simple', content_norm)",
        "USING GIN (tsv_arabic)",
        "USING hnsw (embedding vector_cosine_ops)",
        "deleted_at IS NULL",
    ]:
        assert token in schema_text, f"Missing expected schema token: {token}"

    for sql_token in ["FULL OUTER JOIN", "embedding <=>", "ts_rank_cd", "tenant_id = $1", "deleted_at IS NULL"]:
        assert sql_token in POSTGRES_HYBRID_RRF_SQL, f"Missing RRF SQL token: {sql_token}"
