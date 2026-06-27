"""Fase 2: CLI sederhana untuk uji coba RAG perizinan usaha Jabar."""
import sys

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

from rag import Retriever, ask


def main():
    retriever = Retriever()

    if len(sys.argv) > 1:
        questions = [" ".join(sys.argv[1:])]
    else:
        questions = None

    if questions:
        for q in questions:
            run(q, retriever)
        return

    print("Cek Aturan Perizinan Usaha Jawa Barat (RAG) -- ketik 'exit' untuk keluar\n")
    while True:
        try:
            q = input("Pertanyaan> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q or q.lower() in ("exit", "quit"):
            break
        run(q, retriever)


def run(question: str, retriever: Retriever):
    print(f"\n=== {question} ===")
    result = ask(question, retriever=retriever)
    print(result["answer"])
    print("\n[Sumber chunk yang diambil]")
    for c in result["chunks"]:
        m = c["metadata"]
        print(f"  - {m['singkatan']} {m['nomor']}/{m['tahun']} ({m['status']}) dist={c['distance']:.4f}")
    print()


if __name__ == "__main__":
    main()
