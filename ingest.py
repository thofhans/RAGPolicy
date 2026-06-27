"""Fase 1: Chunk corpus.json (1 chunk = abstrak per dokumen) -> embed -> simpan ke ChromaDB."""
import json
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent
CORPUS_PATH = ROOT / "corpus.json"
CHROMA_DIR = ROOT / "chroma_db"
COLLECTION_NAME = "perizinan_jabar"
EMBED_MODEL = "intfloat/multilingual-e5-base"


def build_chunk_text(doc: dict) -> str:
    """v1: 1 chunk per dokumen = judul + abstrak (atau judul saja jika abstrak tidak tersedia)."""
    parts = [doc["judul"]]
    if doc.get("abstrak"):
        parts.append(doc["abstrak"])
    return "\n\n".join(parts)


def build_metadata(doc: dict) -> dict:
    return {
        "doc_id": doc["doc_id"],
        "jenis": doc.get("jenis") or "",
        "singkatan": doc.get("singkatan") or "",
        "nomor": doc.get("nomor") or "",
        "tahun": doc.get("tahun") or 0,
        "judul": doc.get("judul") or "",
        "status": doc.get("status") or "",
        "url": doc.get("url") or "",
        "abstrak_ocr_needed": bool(doc.get("abstrak_ocr_needed")),
    }


def main():
    corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    print(f"Memuat {len(corpus)} dokumen dari corpus.json")

    print(f"Memuat model embedding: {EMBED_MODEL} (mungkin download model dulu, sekali saja)...")
    model = SentenceTransformer(EMBED_MODEL)

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    # Recreate collection so re-running ingest is idempotent.
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})

    ids, texts, metadatas = [], [], []
    for doc in corpus:
        chunk_text = build_chunk_text(doc)
        ids.append(doc["doc_id"])
        # E5 models expect a "passage: " prefix for documents being indexed.
        texts.append(f"passage: {chunk_text}")
        metadatas.append(build_metadata(doc))

    print("Membuat embeddings...")
    embeddings = model.encode(texts, show_progress_bar=True, normalize_embeddings=True)

    print("Menyimpan ke ChromaDB...")
    collection.add(
        ids=ids,
        embeddings=embeddings.tolist(),
        documents=[build_chunk_text(doc) for doc in corpus],
        metadatas=metadatas,
    )

    print(f"Selesai. {collection.count()} chunk tersimpan di {CHROMA_DIR}")


if __name__ == "__main__":
    main()
