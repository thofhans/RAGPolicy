"""Fase 0a: Discover dokumen relevan dari listing JDIH Jabar via endpoint AJAX DataTables.

Output: scraper/discovered.json -> list of {doc_id, url, judul, nomor, tahun, jenis_id}
"""
import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://jdih.jabarprov.go.id"
AJAX_URL = f"{BASE}/page/ajax_produk_hukum_all"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PerizinanJabarRAG/0.1; "
    "+https://github.com/; riset-portofolio-non-komersial)"
}

# id_jenis: 11 = Peraturan Daerah Provinsi, 12 = Peraturan Gubernur
JENIS_MAP = {
    "11": "Peraturan Daerah Provinsi",
    "12": "Peraturan Gubernur",
}

KEYWORDS = [
    "izin",
    "perizinan",
    "usaha",
    "penanaman modal",
    "umkm",
    "oss",
    "berusaha",
]

OUTPUT_PATH = Path(__file__).parent / "discovered.json"


def fetch_listing(id_jenis: str) -> list[dict]:
    resp = requests.post(
        AJAX_URL, data={"id_jenis": id_jenis, "tahun": ""}, headers=HEADERS, timeout=30
    )
    resp.raise_for_status()
    payload = resp.json()
    rows = payload.get("data", [])

    items = []
    for row in rows:
        # row layout: [no, judul_html, nomor, tahun, tgl_penetapan, tgl_pengundangan, status_html, detail_html]
        judul_html, nomor, tahun = row[1], row[2], row[3]
        soup = BeautifulSoup(judul_html, "html.parser")
        link = soup.find("a")
        judul = link.get_text(strip=True) if link else ""
        href = link["href"] if link else ""

        match = re.search(r"/produk/(\d+)", href)
        if not match:
            continue
        doc_id = match.group(1)

        items.append(
            {
                "doc_id": doc_id,
                "url": f"{BASE}/page/info/produk/{doc_id}",
                "judul": judul,
                "nomor": nomor,
                "tahun": tahun,
                "jenis_id": id_jenis,
                "jenis": JENIS_MAP[id_jenis],
            }
        )
    return items


def is_relevant(judul: str) -> bool:
    judul_lower = judul.lower()
    return any(kw in judul_lower for kw in KEYWORDS)


def main():
    all_items = []
    for id_jenis in JENIS_MAP:
        print(f"Fetching listing id_jenis={id_jenis} ({JENIS_MAP[id_jenis]})...")
        items = fetch_listing(id_jenis)
        print(f"  total dokumen: {len(items)}")
        relevant = [it for it in items if is_relevant(it["judul"])]
        print(f"  relevan (keyword match): {len(relevant)}")
        all_items.extend(relevant)
        time.sleep(1)

    OUTPUT_PATH.write_text(json.dumps(all_items, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nTotal dokumen relevan: {len(all_items)}")
    print(f"Tersimpan ke {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
