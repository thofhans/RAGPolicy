"""Fase 0: Orkestrasi penuh - discover + scrape detail untuk semua dokumen relevan -> corpus.json"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from detail import scrape_detail
from discover import JENIS_MAP, fetch_listing, is_relevant

ROOT = Path(__file__).parent
DISCOVERED_PATH = ROOT / "discovered.json"
CORPUS_PATH = ROOT.parent / "corpus.json"
META_PATH = ROOT.parent / "corpus_meta.json"
SOURCE_NAME = "JDIH Provinsi Jawa Barat (jdih.jabarprov.go.id)"
DELAY_SECONDS = 1.2


def discover_all() -> list[dict]:
    all_items = []
    for id_jenis in JENIS_MAP:
        print(f"Fetching listing id_jenis={id_jenis} ({JENIS_MAP[id_jenis]})...")
        items = fetch_listing(id_jenis)
        relevant = [it for it in items if is_relevant(it["judul"])]
        print(f"  total={len(items)} relevan={len(relevant)}")
        all_items.extend(relevant)
        time.sleep(DELAY_SECONDS)
    DISCOVERED_PATH.write_text(json.dumps(all_items, indent=2, ensure_ascii=False), encoding="utf-8")
    return all_items


def main():
    if DISCOVERED_PATH.exists():
        discovered = json.loads(DISCOVERED_PATH.read_text(encoding="utf-8"))
        print(f"Pakai discovered.json yang sudah ada ({len(discovered)} dokumen).")
    else:
        discovered = discover_all()

    corpus = []
    if CORPUS_PATH.exists():
        existing = {d["doc_id"]: d for d in json.loads(CORPUS_PATH.read_text(encoding="utf-8"))}
    else:
        existing = {}

    for i, item in enumerate(discovered, 1):
        doc_id = item["doc_id"]
        if doc_id in existing:
            print(f"[{i}/{len(discovered)}] {doc_id} sudah ada, skip")
            corpus.append(existing[doc_id])
            continue

        print(f"[{i}/{len(discovered)}] Scraping {doc_id}: {item['judul'][:70]}...")
        try:
            doc = scrape_detail(doc_id, listing_meta=item)
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        corpus.append(doc)

        # Save incrementally so progress isn't lost on interruption.
        CORPUS_PATH.write_text(json.dumps(corpus, indent=2, ensure_ascii=False), encoding="utf-8")
        time.sleep(DELAY_SECONDS)

    print(f"\nSelesai. {len(corpus)} dokumen tersimpan ke {CORPUS_PATH}")

    n_ocr = sum(1 for d in corpus if d.get("abstrak_ocr_needed"))
    n_status = {}
    for d in corpus:
        n_status[d["status"]] = n_status.get(d["status"], 0) + 1
    print(f"Butuh OCR (abstrak kosong): {n_ocr}")
    print(f"Distribusi status: {n_status}")

    meta = {
        "source": SOURCE_NAME,
        "last_scraped": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "doc_count": len(corpus),
    }
    META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Metadata scrape disimpan ke {META_PATH}")


if __name__ == "__main__":
    main()
