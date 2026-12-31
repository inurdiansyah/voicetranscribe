"""
VoiceTranscribe — UI Streamlit (tipis).
Semua pekerjaan berat ada di jobs.py (worker thread), state permanen di SQLite.
UI hanya membaca DB + jobs.info(); st.session_state hanya untuk pilihan tampilan.
"""
import hmac
import os
import time
import uuid

import streamlit as st

import config
import db
import jobs
from audio_utils import SUPPORTED_INPUT, get_audio_duration

st.set_page_config(page_title="VoiceTranscribe", page_icon="🎤", layout="wide")


@st.cache_resource
def _boot():
    """Sekali per proses: siapkan DB & pulihkan job yang terputus (restart/crash)."""
    db.init_db()
    db.reset_interrupted()
    return True


_boot()

# ── Gate password (opsional, via VT_PASSWORD) ───────────────────────────────
if config.APP_PASSWORD and not st.session_state.get("auth_ok"):
    st.title("🎤 VoiceTranscribe")
    pw = st.text_input("Password", type="password")
    if st.button("Masuk", type="primary"):
        if hmac.compare_digest(pw.encode(), config.APP_PASSWORD.encode()):
            st.session_state.auth_ok = True
            st.rerun()
        else:
            st.error("Password salah")
    st.stop()

ss = st.session_state
ss.setdefault("selected", None)       # id transkrip yang sedang dilihat
ss.setdefault("upload_map", {})       # file_id uploader -> id transkrip (cegah insert dobel tiap rerun)
ss.setdefault("rename_id", None)
ss.setdefault("uploader_key", 0)


def fmt_dur(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def remove_files(path):
    if not path:
        return
    base = os.path.splitext(path)[0]
    for p in (path, base + ".16k.wav"):
        try:
            os.remove(p)
        except OSError:
            pass


ICON = {"uploaded": "📤", "queued": "🕒", "processing": "⏳", "done": "✅"}

# ── Sidebar: history ────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📜 History")
    q = st.text_input("Cari", placeholder="Cari transkrip…", label_visibility="collapsed")
    if st.button("✚ Baru", use_container_width=True, type="primary"):
        ss.selected = None
        ss.uploader_key += 1
        st.rerun()
    for rec in db.search_transcripts(query=q, limit=100):
        c1, c2 = st.columns([5, 1])
        label = f"{ICON.get(rec['status'], '')} {rec['name'][:30]}{'…' if len(rec['name']) > 30 else ''}"
        if c1.button(label, key=f"h{rec['id']}", use_container_width=True):
            ss.selected = rec["id"]
            st.rerun()
        if c2.button("🗑️", key=f"d{rec['id']}", help="Hapus"):
            jobs.cancel(rec["id"])
            if rec["status"] in ("queued", "processing"):
                st.warning("Job dihentikan; klik hapus sekali lagi setelah berhenti.")
            else:
                remove_files(rec.get("file_path"))
                db.delete_transcript(rec["id"])
                if ss.selected == rec["id"]:
                    ss.selected = None
                st.rerun()

st.title("🎤 VoiceTranscribe")
st.caption(f"Self-hosted speech-to-text · whisper.cpp {config.MODEL_NAME} ({config.MODEL_QUANT})")


# ── Panel progres: refresh otomatis HANYA bagian ini, tiap 3 detik ──────────
@st.fragment(run_every=3)
def job_panel(tid):
    rec = db.get_transcript(tid)
    if rec is None:
        st.info("Transkrip tidak ditemukan.")
        return
    status = rec["status"]
    live = jobs.info(tid)

    if status in ("queued", "processing") and live:
        if live["state"] == "queued":
            st.info(f"🕒 Dalam antrean (urutan {live['position']}). Akan jalan otomatis setelah job sebelumnya selesai.")
        else:
            elapsed = time.time() - live["started_at"]
            eta = ""
            if live["progress"] > 0.02:
                rem = elapsed / live["progress"] * (1 - live["progress"])
                eta = f" · sisa ±{int(rem // 60)}m{int(rem % 60):02d}s"
            st.progress(live["progress"])
            st.caption(f"**{live['progress'] * 100:.0f}%** · {live['message']}{eta}")
        if st.button("⏹ Stop", key=f"stop{tid}"):
            jobs.cancel(tid)
            st.rerun()
        if rec["text"]:
            st.markdown("**Preview (terus bertambah)**")
            st.text_area("preview", rec["text"], height=250, label_visibility="collapsed", key=f"pv{tid}_{rec['last_chunk']}")
    else:
        # Job selesai / berhenti / gagal: render ulang penuh (fragment tidak dirender lagi -> polling berhenti)
        st.rerun()


def show_new():
    key = f"uploader_{ss.uploader_key}"
    f = st.file_uploader("Pilih file audio / video", key=key,
                         type=sorted(e.lstrip(".") for e in SUPPORTED_INPUT))
    if not f:
        return
    if f.file_id not in ss.upload_map:
        ext = os.path.splitext(f.name)[1].lower()
        path = os.path.join(config.UPLOAD_DIR, f"{uuid.uuid4().hex}{ext}")
        with st.spinner("Menyimpan file…"):
            with open(path, "wb") as out:
                out.write(f.getbuffer())
        dur = get_audio_duration(path)
        if dur <= 0:
            os.remove(path)
            st.error("File tidak bisa dibaca sebagai audio.")
            return
        tid = db.insert_uploaded(os.path.splitext(f.name)[0][:100], f.name, path, dur)
        ss.upload_map[f.file_id] = tid
    ss.selected = ss.upload_map[f.file_id]
    ss.uploader_key += 1          # kosongkan uploader; file sudah aman di DB
    st.rerun()


def show_record(tid):
    rec = db.get_transcript(tid)
    if rec is None:
        ss.selected = None
        st.info("Transkrip sudah dihapus.")
        return
    st.subheader(rec["name"])
    st.caption(f"**File:** {rec['filename']} · **Durasi:** {fmt_dur(rec['duration_s'])} · "
               f"**Dibuat:** {rec['created_at']}" + (f" · **Model:** {rec['model']}" if rec["model"] else ""))

    status = rec["status"]
    if status in ("queued", "processing") and tid not in jobs.active_ids():
        db.set_status(tid, "uploaded")      # worker tidak ada (crash) -> bisa dilanjutkan
        st.rerun()
    if rec.get("error"):
        st.error(f"Gagal sebelumnya: {rec['error']}")

    if status == "uploaded":
        if rec.get("file_path") and os.path.exists(rec["file_path"]):
            st.audio(rec["file_path"])
            resume = int(rec["last_chunk"] or 0)
            if rec["duration_s"] and rec["duration_s"] > 120:
                est = int(rec["duration_s"] * 1.0)
                st.warning(f"⏳ Audio {fmt_dur(rec['duration_s'])} — estimasi ±{est // 60}–{int(est * 1.5) // 60} menit (CPU).")
            c1, c2 = st.columns(2)
            if c1.button("▶️ Lanjutkan transkripsi" if resume else "🚀 Mulai Transkripsi", type="primary",
                         use_container_width=True):
                jobs.enqueue(tid)
                st.rerun()
            if resume and c2.button("🔁 Ulangi dari awal", use_container_width=True):
                jobs.enqueue(tid, restart=True)
                st.rerun()
            if resume:
                st.info(f"Progres tersimpan: {resume} chunk selesai.")
        else:
            st.error("File audio tidak ditemukan di server.")
        if rec["text"]:
            st.markdown("**Teks parsial**")
            st.text_area("parsial", rec["text"], height=250, label_visibility="collapsed")

    if status in ("queued", "processing"):
        job_panel(tid)

    if status == "done":
        t1, t2, t3 = st.columns(3)
        t1.download_button("⬇️ Download .txt", rec["text"], file_name=f"{rec['name']}.txt",
                           mime="text/plain", use_container_width=True)
        if t2.button("✏️ Ganti nama", use_container_width=True):
            ss.rename_id = tid
            st.rerun()
        if t3.button("🔁 Transkripsi ulang", use_container_width=True):
            jobs.enqueue(tid, restart=True)
            st.rerun()
        if ss.rename_id == tid:
            new = st.text_input("Nama baru", value=rec["name"])
            if st.button("Simpan"):
                db.update_name(tid, new.strip() or rec["name"])
                ss.rename_id = None
                st.rerun()
        st.markdown("**Hasil Transkripsi**")
        st.text_area("hasil", rec["text"], height=350, label_visibility="collapsed")
        with st.expander("📋 Salin cepat (tombol copy di pojok kanan atas)"):
            st.code(rec["text"], language=None, wrap_lines=True)


if ss.selected is None:
    show_new()
else:
    show_record(ss.selected)

st.divider()
st.caption("VoiceTranscribe · whisper.cpp · SQLite")
