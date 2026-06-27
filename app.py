"""Fase 3: Streamlit UI - Cek Aturan Perizinan Usaha Jawa Barat (RAG)."""
import html
import json
from datetime import date
from pathlib import Path

import anthropic
import streamlit as st

from rag import Retriever, ask

ROOT = Path(__file__).parent
USAGE_FILE = ROOT / "usage_counter.json"
SESSION_QUESTION_LIMIT = 8
DAILY_QUESTION_CAP = 50

st.set_page_config(page_title="Cek Aturan Perizinan Usaha Jabar", page_icon="📋")

STATUS_COLORS = {
    "Berlaku": ("#EAF3DE", "#27500A"),  # c-green 50 / 800
    "Berlaku Sebagian": ("#FAEEDA", "#633806"),  # c-amber 50 / 800
    "Dicabut": ("#FCEBEB", "#791F1F"),  # c-red 50 / 800
    "Tidak Berlaku": ("#FCEBEB", "#791F1F"),
}

DISCLAIMER_BANNER = (
    "🧪 **Proyek eksperimen / portofolio.** Bukan layanan resmi Pemerintah Provinsi "
    "Jawa Barat. Jawaban dapat keliru — pembuat tidak bertanggung jawab atas kerugian "
    "akibat penggunaan informasi ini. Selalu verifikasi ke sumber resmi sebelum "
    "mengambil keputusan."
)

ANSWER_DISCLAIMER = (
    "⚠️ Ini bantuan triase awal, bukan nasihat hukum resmi. Untuk keputusan penting, "
    "verifikasi ke Biro Hukum dan HAM Provinsi Jawa Barat atau konsultan hukum."
)

API_ERROR_MESSAGE = (
    "🚧 **Layanan AI sedang tidak tersedia.** Kuota/kredit API sudah habis atau "
    "terjadi gangguan sementara. Coba lagi nanti, atau hubungi pembuat aplikasi "
    "untuk mengisi ulang kredit API."
)


@st.cache_resource
def get_retriever() -> Retriever:
    return Retriever()


def _read_daily_usage() -> int:
    today = date.today().isoformat()
    if not USAGE_FILE.exists():
        return 0
    try:
        data = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return 0
    return data.get("count", 0) if data.get("date") == today else 0


def _increment_daily_usage() -> int:
    today = date.today().isoformat()
    count = _read_daily_usage() + 1
    USAGE_FILE.write_text(json.dumps({"date": today, "count": count}), encoding="utf-8")
    return count


def status_badge(status: str) -> str:
    bg, fg = STATUS_COLORS.get(status, ("#F1EFE8", "#444441"))
    return (
        f'<span style="background:{bg}; color:{fg}; font-size:11px; '
        f'padding:2px 8px; border-radius:8px; white-space:nowrap;">{html.escape(status)}</span>'
    )


def render_dasar_hukum_cards(chunks: list[dict]) -> None:
    st.markdown("**Dasar hukum**")
    for c in chunks:
        m = c["metadata"]
        title = f"{m['jenis']} {m['singkatan']} No. {m['nomor']} Tahun {m['tahun']}"
        judul_singkat = m["judul"]
        badge = status_badge(m["status"])
        st.markdown(
            f"""
            <div style="border:0.5px solid rgba(128,128,128,0.3); border-radius:8px;
                        padding:10px 12px; margin-bottom:8px;">
              <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
                <div style="font-size:13px; font-weight:500; line-height:1.5;">
                  {html.escape(title)}<br/>
                  <span style="font-weight:400; color:gray;">{html.escape(judul_singkat)}</span>
                </div>
                {badge}
              </div>
              <a href="{html.escape(m['url'])}" target="_blank" style="font-size:12px;">
                Lihat di JDIH Jabar &#8599;
              </a>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_status_notes(chunks: list[dict]) -> None:
    flagged = [c for c in chunks if c["metadata"]["status"] in ("Dicabut", "Tidak Berlaku", "Berlaku Sebagian")]
    if not flagged:
        return
    notes = []
    for c in flagged:
        m = c["metadata"]
        title = f"{m['jenis']} {m['singkatan']} No. {m['nomor']} Tahun {m['tahun']}"
        if m["status"] in ("Dicabut", "Tidak Berlaku"):
            notes.append(f"- **{title}** sudah **{m['status']}** — sudah tidak berlaku.")
        else:
            notes.append(f"- **{title}** statusnya **Berlaku Sebagian** — sebagian ketentuan mungkin telah berubah.")
    st.warning("**Catatan status:**\n" + "\n".join(notes))


def render_source_chunks(chunks: list[dict]) -> None:
    with st.expander(f"Lihat sumber chunk ({len(chunks)})"):
        for c in chunks:
            m = c["metadata"]
            st.markdown(f"**{m['jenis']} {m['singkatan']} No. {m['nomor']} Tahun {m['tahun']}** ({m['status']})")
            st.text(c["text"][:600] + ("..." if len(c["text"]) > 600 else ""))
            st.divider()


def render_response(result: dict) -> None:
    st.markdown(result["answer"])
    if result.get("in_scope", True):
        render_dasar_hukum_cards(result["chunks"])
        render_status_notes(result["chunks"])
        render_source_chunks(result["chunks"])
    st.caption(ANSWER_DISCLAIMER)


st.title("Cek Aturan Perizinan Usaha Jawa Barat")
st.info(DISCLAIMER_BANNER, icon="🧪")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "question_count" not in st.session_state:
    st.session_state.question_count = 0

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "assistant":
            render_response(msg["result"])
        else:
            st.markdown(msg["content"])

question = st.chat_input("Tulis pertanyaan tentang perizinan usaha di Jawa Barat...")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        if st.session_state.question_count >= SESSION_QUESTION_LIMIT:
            st.warning(
                f"🛑 Sesi ini sudah mencapai batas {SESSION_QUESTION_LIMIT} pertanyaan "
                "(demo gratis, supaya kredit API tidak disalahgunakan). "
                "Refresh halaman untuk mulai sesi baru."
            )
            st.stop()

        if _read_daily_usage() >= DAILY_QUESTION_CAP:
            st.warning(
                f"🛑 Kuota harian demo ini ({DAILY_QUESTION_CAP} pertanyaan/hari) sudah habis. "
                "Coba lagi besok, atau hubungi pembuat aplikasi."
            )
            st.stop()

        with st.spinner("Mencari peraturan relevan..."):
            try:
                result = ask(question, retriever=get_retriever())
            except (anthropic.RateLimitError, anthropic.PermissionDeniedError, anthropic.BadRequestError) as e:
                st.warning(API_ERROR_MESSAGE)
                with st.expander("Detail error (untuk pembuat aplikasi)"):
                    st.code(str(e))
                st.stop()
            except anthropic.APIError as e:
                st.error("⚠️ Terjadi gangguan saat menghubungi Claude API. Coba lagi sebentar.")
                with st.expander("Detail error"):
                    st.code(str(e))
                st.stop()
        st.session_state.question_count += 1
        _increment_daily_usage()
        render_response(result)

    st.session_state.messages.append({"role": "assistant", "result": result})
