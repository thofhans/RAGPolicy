"""Fase 0b: Scrape halaman detail JDIH per dokumen + ekstrak teks abstrak dari PDF."""
import re
import subprocess
import tempfile
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://jdih.jabarprov.go.id"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PerizinanJabarRAG/0.1; "
    "+https://github.com/; riset-portofolio-non-komersial)"
}

STATUS_LABEL_MAP = {
    "berlaku": "Berlaku",
    "berlaku sebagian": "Berlaku Sebagian",
    "dicabut": "Dicabut",
    "tidak berlaku": "Tidak Berlaku",
}


def _meta_table(soup: BeautifulSoup) -> dict:
    """Parse the 'Metadata Dokumen' table into {label: value_text, label_cell: full_td}."""
    meta = {}
    meta_cells = {}
    for tr in soup.select("table.meta-table tr"):
        cells = tr.find_all("td")
        if len(cells) < 2:
            continue
        label = cells[0].get_text(strip=True)
        value = cells[1].get_text(" ", strip=True)
        meta[label] = value
        meta_cells[label] = cells[1]
    return meta, meta_cells


def _parse_riwayat_status(soup: BeautifulSoup) -> list[dict]:
    riwayat = []
    header = soup.find(lambda tag: tag.name == "h4" and "Riwayat Status" in tag.get_text())
    if not header:
        return riwayat

    container = header.find_parent("div", class_="sidebar-box") or header.parent
    for item in container.select("div"):
        style = item.get("style", "")
        if "border-left: 4px solid" not in style:
            continue
        span = item.find("span")
        a = item.find("a")
        p = item.find("p")
        if not span:
            continue
        relasi_match = re.search(r"STATUS:\s*(.+)", span.get_text(" ", strip=True))
        relasi = relasi_match.group(1).strip() if relasi_match else span.get_text(strip=True)
        target_judul = a.get_text(" ", strip=True) if a else None
        target_url = a["href"] if a and a.has_attr("href") else None
        tanggal = None
        if p:
            tgl_match = re.search(r"Tanggal\s*:\s*(.+)", p.get_text(" ", strip=True))
            tanggal = tgl_match.group(1).strip() if tgl_match else None

        riwayat.append(
            {
                "relasi": relasi,
                "target_judul": target_judul,
                "target_url": target_url,
                "tanggal": tanggal,
            }
        )
    return riwayat


def _normalize_status(raw_status: str) -> str:
    key = raw_status.strip().lower()
    return STATUS_LABEL_MAP.get(key, raw_status.strip())


def _extract_pdf_text(pdf_url: str) -> str | None:
    """Download a PDF and extract text via pdftotext. Returns None if empty/unavailable."""
    try:
        resp = requests.get(pdf_url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException:
        return None

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(resp.content)
        pdf_path = f.name

    try:
        result = subprocess.run(
            ["pdftotext", "-layout", pdf_path, "-"],
            capture_output=True,
            timeout=60,
        )
        text = result.stdout.decode("utf-8", errors="replace").strip()
        return text or None
    except (subprocess.SubprocessError, FileNotFoundError):
        return None
    finally:
        Path(pdf_path).unlink(missing_ok=True)


def _parse_dasar_hukum(abstrak_text: str | None) -> list[str]:
    """Heuristically extract 'Dasar Hukum' references from abstrak text."""
    if not abstrak_text:
        return []

    match = re.search(
        r"Dasar Hukum[^:]*:\s*(.*?)(?:\n\s*\n|\Z)", abstrak_text, re.IGNORECASE | re.DOTALL
    )
    if not match:
        return []

    block = match.group(1)
    block = re.sub(r"\s+", " ", block).strip()
    # Split on ';' which separates each "UU/PP/Perda No. X Tahun Y ..." entry.
    refs = [r.strip(" .") for r in block.split(";")]
    return [r for r in refs if r]


def scrape_detail(doc_id: str, listing_meta: dict | None = None) -> dict:
    url = f"{BASE}/page/info/produk/{doc_id}"
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    meta, meta_cells = _meta_table(soup)

    pdf_link = soup.find(
        lambda tag: tag.name == "a"
        and tag.has_attr("href")
        and "UNDUH PERATURAN" in tag.get_text(" ", strip=True).upper()
    )
    pdf_url = pdf_link["href"] if pdf_link else None

    abstrak_pdf_url = None
    abstrak_cell = meta_cells.get("Abstrak")
    if abstrak_cell:
        a = abstrak_cell.find("a")
        if a and a.has_attr("href") and not a["href"].endswith("/"):
            abstrak_pdf_url = a["href"]

    abstrak_text = _extract_pdf_text(abstrak_pdf_url) if abstrak_pdf_url else None
    dasar_hukum = _parse_dasar_hukum(abstrak_text)

    raw_status = meta.get("Status", "")

    doc = {
        "doc_id": doc_id,
        "url": url,
        "jenis": meta.get("Jenis Dokumen", (listing_meta or {}).get("jenis")),
        "singkatan": meta.get("Singkatan"),
        "nomor": meta.get("Nomor", (listing_meta or {}).get("nomor")),
        "tahun": int(meta.get("Tahun", (listing_meta or {}).get("tahun") or 0)) or None,
        "judul": meta.get("Judul", (listing_meta or {}).get("judul")),
        "tanggal_penetapan": meta.get("Tanggal Penetapan"),
        "tanggal_pengundangan": meta.get("Tanggal Pengundangan"),
        "status": _normalize_status(raw_status),
        "riwayat_status": _parse_riwayat_status(soup),
        "dasar_hukum": dasar_hukum,
        "abstrak": abstrak_text,
        "abstrak_pdf_url": abstrak_pdf_url,
        "abstrak_ocr_needed": abstrak_pdf_url is not None and abstrak_text is None,
        "pdf_url": pdf_url,
        "subjek": meta.get("Subjek"),
        "bidang_hukum": meta.get("Bidang Hukum"),
        "pemrakarsa": meta.get("Pemrakarsa"),
    }
    return doc


if __name__ == "__main__":
    import json
    import sys

    test_id = sys.argv[1] if len(sys.argv) > 1 else "53480"
    print(json.dumps(scrape_detail(test_id), indent=2, ensure_ascii=False))
