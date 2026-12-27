"""Production Arabic & Multilingual Text Normalizer for Hybrid RAG (Chapter 19 — 2027 Edition).

Apply `normalize_arabic()` identically at BOTH index time (`knowledge_chunks.content_norm`)
and query time so Alef variants, Teh Marbuta, Alef Maksura, diacritics (Tashkeel), Tatweel,
and Eastern Arabic digits never fragment lexical recall while preserving English terms & SKUs.
"""

from __future__ import annotations

import re
import unicodedata

# Arabic diacritics / Tashkeel + Quranic annotation marks + superscript Alef
ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
TATWEEL_RE = re.compile(r"\u0640+")
WHITESPACE_RE = re.compile(r"\s+")

# Keep Arabic + Iraqi/Persian letters (پ چ ژ گ), Latin letters, digits, hyphens/underscores inside SKUs
TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[\u0621-\u064a\u067e\u0686\u0698\u06af0-9]+")

CHAR_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ة": "ه",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
        # Persian/Iraqi keyboard variants -> standard Arabic letters
        "\u06a9": "\u0643",  # ک -> ك
        "\u06cc": "\u064a",  # ی -> ي
        # Eastern Arabic-Indic digits -> ASCII digits
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
        # Extended Persian/Urdu Arabic-Indic digits -> ASCII digits
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
    }
)


def normalize_arabic(text: str) -> str:
    """Normalize Arabic & mixed Arabic/English text deterministically for indexing and search."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = ARABIC_DIACRITICS_RE.sub("", normalized)
    normalized = TATWEEL_RE.sub("", normalized)
    normalized = normalized.translate(CHAR_MAP)
    normalized = normalized.lower()
    normalized = WHITESPACE_RE.sub(" ", normalized).strip()
    return normalized


def tokenize_hybrid(text: str) -> list[str]:
    """Normalize and tokenize mixed Arabic + English + SKU text for BM25 scoring."""
    return TOKEN_RE.findall(normalize_arabic(text))
