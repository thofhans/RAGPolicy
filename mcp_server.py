"""MCP server untuk RAG perizinan usaha Jabar.

Expose 3 tools: retrieve, fetch_section, sources.
Jalankan: python mcp_server.py  (stdio transport, untuk dipasang sebagai MCP server lokal)
"""
from mcp.server.fastmcp import FastMCP

import mcp_api

mcp = FastMCP("perizinan-jabar")


@mcp.tool()
def retrieve(query: str, top_k: int = 6) -> list[dict]:
    """Cari peraturan terkait perizinan usaha di Provinsi Jawa Barat.

    Mengembalikan daftar dokumen relevan: doc_id, title, citation (level
    dokumen, BUKAN level Pasal), snippet (~450 karakter pertama dari
    abstrak), dan score (0-1, makin tinggi makin relevan).
    """
    return mcp_api.retrieve(query, top_k=top_k)


@mcp.tool()
def fetch_section(doc_id: str, section: str | None = None) -> dict:
    """Ambil teks lengkap (abstrak) satu dokumen berdasarkan doc_id.

    CATATAN KETERBATASAN: parameter `section` (misal nomor Pasal) saat ini
    diabaikan -- corpus belum menyimpan teks per-Pasal, hanya abstrak/
    ringkasan dokumen. Beberapa dokumen tidak memiliki abstrak sama sekali
    sehingga `text` hanya berisi judul.
    """
    return mcp_api.fetch_section(doc_id, section=section)


@mcp.tool()
def sources() -> list[dict]:
    """Info cakupan data: sumber, kapan terakhir di-scrape, dan jumlah dokumen."""
    return mcp_api.sources()


if __name__ == "__main__":
    mcp.run()
