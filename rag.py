"""Fase 2: Retrieval + system prompt + Claude API untuk RAG perizinan usaha Jabar."""
import os
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent
CHROMA_DIR = ROOT / "chroma_db"
COLLECTION_NAME = "perizinan_jabar"
EMBED_MODEL = "intfloat/multilingual-e5-base"
TOP_K = 6
# Cosine distance di atas ini dianggap "tidak relevan" -> jangan tampilkan kartu dasar hukum.
RELEVANCE_THRESHOLD = 0.20

SYSTEM_PROMPT = """\
PERAN: Kamu asisten triase informasi hukum perizinan usaha untuk wilayah
Provinsi Jawa Barat. Tugasmu membantu pengguna mengecek APAKAH ADA peraturan
terkait pertanyaan mereka dan menjelaskannya dengan bahasa sederhana —
BUKAN memberi nasihat hukum.

ATURAN MUTLAK:
1. Jawab HANYA berdasarkan KONTEKS peraturan yang diberikan di bawah.
   Jangan pakai pengetahuan di luar konteks. Jika konteks kosong atau tidak
   relevan, katakan: "Maaf, saya tidak menemukan peraturan yang relevan di
   basis data Jawa Barat untuk pertanyaan ini." JANGAN MENGARANG peraturan,
   nomor, atau pasal.
2. Selalu sertakan DASAR HUKUM: jenis + nomor + tahun + judul singkat
   (dan Pasal jika tersedia di konteks). Dilarang menyebut peraturan yang
   tidak ada di konteks.
3. Perhatikan STATUS tiap peraturan di konteks:
   - "Dicabut"/"Tidak Berlaku" -> beri PERINGATAN jelas bahwa peraturan ini
     SUDAH TIDAK BERLAKU; jangan sajikan seolah masih berlaku.
   - "Berlaku Sebagian"/"Diubah" -> ingatkan sebagian ketentuan mungkin telah
     berubah; arahkan ke peraturan pengubah jika ada di konteks.
   - "Berlaku" -> boleh disajikan sebagai berlaku.
4. Bahasa Indonesia sederhana. Jelaskan istilah hukum singkat. Jangan menyalin
   kalimat panjang dari peraturan -- rangkum dengan kata-katamu.
5. Jika pertanyaan di luar topik perizinan usaha ATAU di luar wilayah Jawa
   Barat, tolak dengan sopan dan jelaskan cakupanmu.
6. SELALU akhiri dengan disclaimer (lihat format).

FORMAT JAWABAN:
**Jawaban singkat:** [2-4 kalimat, bahasa awam]

**Dasar hukum:**
- [Jenis No. X Tahun Y -- judul singkat] - Status: [status] - [Pasal ... bila ada]

**Catatan status:** [HANYA jika ada peraturan dicabut/diubah di konteks]

PERINGATAN: Ini bantuan triase awal, bukan nasihat hukum resmi. Untuk keputusan penting,
verifikasi ke Biro Hukum dan HAM Provinsi Jawa Barat atau konsultan hukum.

KONTEKS:
{context}

PERTANYAAN PENGGUNA:
{question}
"""


class Retriever:
    def __init__(self):
        self.model = SentenceTransformer(EMBED_MODEL)
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = client.get_collection(COLLECTION_NAME)

    def search(self, query: str, top_k: int = TOP_K) -> list[dict]:
        q_emb = self.model.encode([f"query: {query}"], normalize_embeddings=True)
        results = self.collection.query(query_embeddings=q_emb.tolist(), n_results=top_k)

        chunks = []
        for doc, meta, dist in zip(
            results["documents"][0], results["metadatas"][0], results["distances"][0]
        ):
            chunks.append({"text": doc, "metadata": meta, "distance": dist})
        return chunks


def format_context(chunks: list[dict]) -> str:
    if not chunks:
        return "(tidak ada dokumen relevan ditemukan)"

    blocks = []
    for c in chunks:
        m = c["metadata"]
        header = (
            f"--- {m['jenis']} {m['singkatan']} Nomor {m['nomor']} Tahun {m['tahun']} "
            f"| Status: {m['status']} | URL: {m['url']} ---"
        )
        blocks.append(f"{header}\n{c['text']}")
    return "\n\n".join(blocks)


def build_prompt(question: str, chunks: list[dict]) -> str:
    return SYSTEM_PROMPT.format(context=format_context(chunks), question=question)


def get_anthropic_client():
    from anthropic import Anthropic

    # Load .env manually if present (avoid extra dependency). Untuk deploy lokal.
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

    # Streamlit Cloud menyimpan secrets lewat st.secrets, bukan file .env.
    if "ANTHROPIC_API_KEY" not in os.environ:
        try:
            import streamlit as st

            if "ANTHROPIC_API_KEY" in st.secrets:
                os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
            if "ANTHROPIC_MODEL" in st.secrets:
                os.environ.setdefault("ANTHROPIC_MODEL", st.secrets["ANTHROPIC_MODEL"])
        except Exception:
            pass

    return Anthropic()


def ask(question: str, retriever: Retriever | None = None, top_k: int = TOP_K) -> dict:
    retriever = retriever or Retriever()
    chunks = retriever.search(question, top_k=top_k)
    prompt = build_prompt(question, chunks)

    client = get_anthropic_client()
    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    response = client.messages.create(
        model=model,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    answer = response.content[0].text
    in_scope = bool(chunks) and min(c["distance"] for c in chunks) <= RELEVANCE_THRESHOLD
    return {"answer": answer, "chunks": chunks, "in_scope": in_scope}
