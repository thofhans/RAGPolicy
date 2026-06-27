"""Retrieval API shaped for MCP adapter use: retrieve(), fetch_section(), sources().

Catatan keterbatasan (lihat audit): chunk = 1 dokumen (judul + abstrak),
BUKAN teks lengkap per Pasal. Jadi `citation` di sini level dokumen
(jenis/nomor/tahun), bukan level Pasal -- karena data Pasal tidak ada di
corpus saat ini. `fetch_section` juga hanya bisa mengembalikan abstrak
dokumen (chunk yang tersimpan), bukan isi Pasal spesifik.
"""
import json
from pathlib import Path

from rag import Retriever

ROOT = Path(__file__).parent
CORPUS_PATH = ROOT / "corpus.json"
META_PATH = ROOT / "corpus_meta.json"
SNIPPET_MAX_CHARS = 450

_retriever: Retriever | None = None


def _get_retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever


def _citation(m: dict) -> str:
    """Citation level dokumen, misal 'PERDA No. 4 Tahun 2025'. Tidak ada level Pasal."""
    return f"{m['singkatan']} No. {m['nomor']} Tahun {m['tahun']}"


def _snippet(text: str, max_chars: int = SNIPPET_MAX_CHARS) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "..."


def _score(distance: float) -> float:
    """Konversi cosine distance -> skor relevansi 0-1 (lebih tinggi = lebih relevan)."""
    return max(0.0, min(1.0, 1.0 - distance))


def retrieve(query: str, top_k: int = 6) -> list[dict]:
    chunks = _get_retriever().search(query, top_k=top_k)
    results = []
    for c in chunks:
        m = c["metadata"]
        results.append({
            "doc_id": m["doc_id"],
            "title": m["judul"],
            "citation": _citation(m),
            "snippet": _snippet(c["text"]),
            "score": _score(c["distance"]),
        })
    return results


def fetch_section(doc_id: str, section: str | None = None) -> dict:
    """Ambil teks lengkap chunk (judul+abstrak) untuk satu doc_id.

    `section` (misal nomor Pasal) belum didukung karena corpus tidak
    menyimpan teks per-Pasal -- parameter ini diterima untuk kompatibilitas
    bentuk return tapi diabaikan di v1.
    """
    collection = _get_retriever().collection
    result = collection.get(ids=[str(doc_id)])
    if not result["ids"]:
        raise KeyError(f"doc_id {doc_id!r} tidak ditemukan")

    m = result["metadatas"][0]
    text = result["documents"][0]
    return {
        "doc_id": m["doc_id"],
        "title": m["judul"],
        "citation": _citation(m),
        "text": text,
    }


def sources() -> list[dict]:
    if META_PATH.exists():
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        source_name = meta.get("source", "JDIH Provinsi Jawa Barat")
        last_updated = meta.get("last_scraped")
        doc_count = meta.get("doc_count")
    else:
        source_name = "JDIH Provinsi Jawa Barat"
        last_updated = None
        doc_count = None

    if doc_count is None and CORPUS_PATH.exists():
        doc_count = len(json.loads(CORPUS_PATH.read_text(encoding="utf-8")))

    return [{
        "source": source_name,
        "last_updated": last_updated,
        "doc_count": doc_count,
    }]


if __name__ == "__main__":
    import pprint

    pprint.pprint(retrieve("penanaman modal di Jawa Barat", top_k=3))
    print()
    pprint.pprint(sources())
