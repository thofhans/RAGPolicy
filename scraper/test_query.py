import sys
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent.parent
CHROMA_DIR = ROOT / "chroma_db"
EMBED_MODEL = "intfloat/multilingual-e5-base"

query = sys.argv[1] if len(sys.argv) > 1 else "izin usaha mikro kecil"

model = SentenceTransformer(EMBED_MODEL)
client = chromadb.PersistentClient(path=str(CHROMA_DIR))
collection = client.get_collection("perizinan_jabar")

q_emb = model.encode([f"query: {query}"], normalize_embeddings=True)
results = collection.query(query_embeddings=q_emb.tolist(), n_results=5)

for doc_id, doc, meta, dist in zip(
    results["ids"][0], results["documents"][0], results["metadatas"][0], results["distances"][0]
):
    print(f"\n[{dist:.4f}] {meta['jenis']} {meta['singkatan']} No.{meta['nomor']}/{meta['tahun']} - Status: {meta['status']}")
    print(f"  {meta['judul'][:90]}")
    print(f"  {doc[:120]}...")
