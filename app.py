"""
VoiceTranscribe — Streamlit UI
Self-hosted STT using whisper.cpp + pywhispercpp
"""
import os
import sys
import threading
import time
import uuid
import streamlit as st

sys.path.insert(0, os.path.dirname(__file__))

from db import init_db, insert_uploaded, set_processing, finish_transcript, save_partial, search_transcripts, get_transcript, update_name, delete_transcript
from audio_utils import needs_conversion, convert_to_wav, get_audio_duration, SUPPORTED_INPUT
from transcriber import transcribe
from job_tracker import create_job, update_progress, update_partial, complete_job, fail_job, get_job, clear_job, is_running

# ── Page ────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="VoiceTranscribe", page_icon="🎤", layout="wide")
init_db()

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Session state ──────────────────────────────────────────────────────────
for key, default in [
    ("transcribing", False),
    ("result_text", ""), ("result_id", None),
    ("edit_id", None), ("show_result", False),
    ("view", "upload"),  # "upload" | "result"
]:
    if key not in st.session_state:
        st.session_state[key] = default


# ── Recover from reload ────────────────────────────────────────────────────
job = get_job()
if job:
    if job["status"] == "done" and job["result_id"]:
        rec = get_transcript(job["result_id"])
        if rec:
            st.session_state.result_text = rec["text"]
            st.session_state.result_id = rec["id"]
            st.session_state.show_result = True
            st.session_state.transcribing = False
            st.session_state.view = "result"
            clear_job()
    elif job["status"] == "error":
        st.session_state.transcribing = False
    elif job["status"] == "running":
        st.session_state.transcribing = True


# ── Transcribe runner ──────────────────────────────────────────────────────
def run_transcription(audio_path, original_name, original_filename, duration_s, tid):
    st.session_state.transcribing = True
    st.session_state.result_text = ""
    st.session_state.result_id = tid
    st.session_state.show_result = False

    # Generate unique token for this run
    run_token = uuid.uuid4().hex[:8]

    # Reset last_chunk to 0 for fresh start
    import sqlite3
    conn = sqlite3.connect('/opt/voicetranscribe/data/transcripts.db')
    conn.execute("UPDATE transcripts SET last_chunk=0, run_token=? WHERE id=?", (run_token, tid))
    conn.commit()
    conn.close()

    # Mark as processing
    set_processing(tid, run_token)

    job_id = create_job(original_name, duration_s)

    # Find original file path (before conversion)
    base = os.path.splitext(audio_path)[0]  # strip extension
    original_ext = audio_path  # default: use as-is
    # If path ends with _converted.wav, find the original
    if '_converted' in base:
        orig_base = base.replace('_converted', '')
        for ext in SUPPORTED_INPUT:
            candidate = f"{orig_base}{ext}"
            if os.path.exists(candidate):
                original_ext = candidate
                break

    def _progress(pos, total):
        if total > 0:
            pct = min(pos / total, 0.99)
            msg = f"Transkripsi… {pos:.0f}s / {total:.0f}s"
            update_progress(job_id, pct, msg)

    def _task(jid, pid, token):
        try:
            total_min = int(duration_s // 60)

            # Step 1: Convert audio if needed
            if needs_conversion(original_ext if original_ext else audio_path):
                update_progress(jid, 0.0, f"Mengonversi audio {total_min} menit ke WAV…")
                try:
                    real_wav = convert_to_wav(original_ext, output_dir=os.path.dirname(audio_path))
                    update_progress(jid, 0.0, f"Konversi selesai. Transkripsi {total_min} menit dalam {total_min*2} chunk...")
                except Exception as e:
                    real_wav = audio_path
                    update_progress(jid, 0.0, f"Transkripsi {total_min} menit dalam {total_min*2} chunk...")
            else:
                real_wav = audio_path

            # Update file_path to real WAV
            conn = sqlite3.connect('/opt/voicetranscribe/data/transcripts.db')
            conn.execute("UPDATE transcripts SET file_path=? WHERE id=?", (real_wav, pid))
            conn.commit()
            conn.close()

            # Heartbeat
            last_heartbeat = [time.time()]
            def _heartbeat():
                last_heartbeat[0] = time.time()
                job = get_job()
                current_pct = job["progress"] if job else 0.0
                update_progress(jid, current_pct, f"Chunk {int(current_pct*total_min*2)}/{total_min*2} — memproses {total_min} menit...")

            update_progress(jid, 0.0, f"Memproses {total_min} menit dalam {total_min*2} chunk...")

            def _chunk_done(text, chunk_idx):
                update_partial(jid, text)
                save_partial(pid, text, chunk_idx + 1, token)

            # Resume check
            rec = get_transcript(pid)
            skip = rec.get("last_chunk", 0) if rec else 0
            if skip > 0:
                update_progress(jid, 0.0, f"Melanjutkan dari chunk {skip}/{total_min*2}...")

            text = transcribe(real_wav, progress_callback=_progress, heartbeat_callback=_heartbeat, chunk_callback=_chunk_done, skip_chunks=skip)
            finish_transcript(pid, text, token)
            complete_job(jid, pid)
        except Exception as e:
            fail_job(jid, e)
        finally:
            st.session_state.transcribing = False

    threading.Thread(target=_task, args=(job_id, tid, run_token), daemon=True).start()


# ── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📜 History")
    search_q = st.text_input("🔍 Cari", placeholder="Cari transkrip…", label_visibility="collapsed")

    col1, col2 = st.columns([3, 1])
    with col1:
        refresh = st.button("🔄 Muat ulang", use_container_width=True)
    with col2:
        if st.button("✚ Baru", use_container_width=True, type="primary"):
            clear_job()
            for k in ["result_text", "result_id", "show_result", "edit_id"]:
                st.session_state[k] = "" if k == "result_text" else None if "id" in k else False
            st.session_state.view = "upload"
            st.rerun()

    records = search_transcripts(query=search_q, limit=100)
    for rec in records:
        c1, c2 = st.columns([4, 1])
        with c1:
            prefix = "⏳ " if rec["status"] == "processing" else ("📤 " if rec["status"] == "uploaded" else "")
            label = prefix + rec["name"][:32] + ("…" if len(rec["name"]) > 32 else "")
            if st.button(label, key=f"hist_{rec['id']}", use_container_width=True):
                if rec["status"] == "uploaded":
                    # Start transcription using saved file
                    fp = rec.get("file_path")
                    if fp and os.path.exists(fp):
                        st.session_state.view = "upload"
                        st.session_state.show_result = False
                        run_transcription(
                            audio_path=fp,
                            original_name=rec["name"],
                            original_filename=rec["filename"],
                            duration_s=rec["duration_s"],
                            tid=rec["id"],
                        )
                        st.rerun()
                    else:
                        st.error("File audio tidak ditemukan!")
                elif rec["status"] == "processing":
                    st.session_state.view = "upload"
                    st.rerun()
                else:
                    st.session_state.result_text = rec["text"]
                    st.session_state.result_id = rec["id"]
                    st.session_state.show_result = True
                    st.session_state.view = "result"
                    st.rerun()
        with c2:
            if st.button("🗑️", key=f"del_{rec['id']}"):
                delete_transcript(rec["id"])
                st.rerun()


# ── Main ────────────────────────────────────────────────────────────────────
st.title("🎤 VoiceTranscribe")
st.caption("Self-hosted speech-to-text · whisper.cpp large-v3-turbo")

# ── Navigation ──────────────────────────────────────────────────────────────
nav = st.columns(2)
with nav[0]:
    active = st.session_state.view == "upload"
    if st.button("📤 Upload & Transkripsi", use_container_width=True,
                 type="primary" if active else "secondary", disabled=active):
        st.session_state.view = "upload"
        st.rerun()
with nav[1]:
    active = st.session_state.view == "result"
    label = "📝 Hasil" + (" ✅" if st.session_state.show_result else "")
    if st.button(label, use_container_width=True,
                 type="primary" if active else "secondary", disabled=active):
        st.session_state.view = "result"
        st.rerun()

st.divider()

# ═══════════════════════════════════════════════════════════════════════════
# VIEW: UPLOAD
# ═══════════════════════════════════════════════════════════════════════════
if st.session_state.view == "upload":

    # Check if there's a pending uploaded file to show
    recent_uploaded = None
    for rec in search_transcripts(query="", limit=5):
        if rec["status"] == "uploaded" and rec.get("file_path") and os.path.exists(rec["file_path"]):
            recent_uploaded = rec
            break

    uploaded = st.file_uploader(
        "Pilih file audio",
        type=[e.replace(".", "") for e in SUPPORTED_INPUT],
        help=f"Format: {', '.join(sorted(SUPPORTED_INPUT))}",
    )

    # ── If user picks a new file ──
    if uploaded:
        uploaded_size = len(uploaded.getvalue())
        st.success(f"✅ **{uploaded.name}** terupload ({(uploaded_size/1024/1024):.1f} MB)")

        ext = os.path.splitext(uploaded.name)[1].lower()
        original_name = os.path.splitext(uploaded.name)[0][:100]
        ts = int(time.time())
        temp_path = os.path.join(UPLOAD_DIR, f"upload_{ts}{ext}")

        # Save file first (fast)
        with st.spinner("Menyimpan file…"):
            with open(temp_path, "wb") as f:
                f.write(uploaded.getbuffer())

        # Duration from original file
        duration = get_audio_duration(temp_path)
        
        # Save to DB immediately so it appears in history
        uploaded_id = insert_uploaded(
            name=original_name,
            filename=uploaded.name,
            file_path=temp_path.replace(ext, "_converted.wav"),  # placeholder path
            duration_s=duration,
        )
        st.session_state.result_id = uploaded_id

        st.success(f"✅ **{uploaded.name}** terupload ({(uploaded_size/1024/1024):.1f} MB)")
        st.markdown(f"**⏱️ Durasi:** {int(duration//60)}m {int(duration%60)}s ({duration:.0f}s)")
        st.audio(temp_path)

        if duration > 120:
            est = int(duration * 1.5)
            st.warning(
                f"⏳ Audio **{duration:.0f}s** — estimasi transkripsi "
                f"**~{est//60}-{int(est*1.3)//60} menit** (CPU-only)."
            )

        disabled = st.session_state.transcribing or is_running()
        if st.button(
            "🚀 Mulai Transkripsi" if not disabled else "⏳ Sedang transkripsi…",
            type="primary", use_container_width=True, disabled=disabled,
        ):
            run_transcription(temp_path, original_name, uploaded.name, duration, uploaded_id)
            st.rerun()

    # ── Or show existing pending file ──
    # Only show if user is NOT currently viewing a result from history
    elif recent_uploaded and not uploaded and not st.session_state.show_result:
        rec = recent_uploaded
        fp = rec["file_path"]
        dur = rec["duration_s"]
        fname = os.path.basename(fp)
        fsize = os.path.getsize(fp)
        
        st.info(f"📁 File lama: **{rec['name']}** — sudah pernah diupload, tinggal transkripsi")
        
        # Show resume info if partial progress exists
        if rec.get("last_chunk", 0) and rec["last_chunk"] > 0:
            total_chunks = int(dur / 30) + 1
            st.info(f"▶️ **{rec['last_chunk']}/{total_chunks}** chunk selesai — tinggal klik untuk lanjut")

        st.markdown(f"**⏱️ Durasi:** {int(dur//60)}m {int(dur%60)}s ({dur:.0f}s)")
        st.audio(fp)
        
        disabled = st.session_state.transcribing or is_running()
        if st.button(
            "🚀 Mulai Transkripsi" if not disabled else "⏳ Sedang transkripsi…",
            type="primary", use_container_width=True, disabled=disabled,
        ):
            run_transcription(fp, rec["name"], fname, dur, rec["id"])
            st.rerun()

    # ── Live progress ──
    active = get_job()
    if active and active["status"] == "running":
        st.divider()

        # Calculate percentage and ETA
        pct = active["progress"] * 100
        elapsed = time.time() - active["started_at"]
        if active["progress"] > 0.01:
            eta_sec = (elapsed / active["progress"]) * (1 - active["progress"])
            eta_min = int(eta_sec // 60)
            eta_s = int(eta_sec % 60)
            eta_str = f" · ⏳ Estimasi sisa: **~{eta_min}m{eta_s}s**"
        else:
            eta_str = ""

        st.progress(active["progress"])
        st.caption(f"**{pct:.0f}%** · {active['message']}{eta_str}")

        # Stop button
        if st.button("⏹ Stop Transkripsi", use_container_width=True, type="secondary"):
            # Keep partial text in DB, reset job tracker
            pid = st.session_state.result_id
            if pid:
                import sqlite3
                conn = sqlite3.connect('/opt/voicetranscribe/data/transcripts.db')
                conn.execute("UPDATE transcripts SET status='uploaded' WHERE id=?", (pid,))
                conn.commit()
                conn.close()
            clear_job()
            st.session_state.transcribing = False
            st.rerun()

        # Auto-refresh every 3s while running
        time.sleep(3)
        st.rerun()
    elif active and active["status"] == "error":
        st.divider()
        st.error(active["message"])
        if st.button("Tutup", use_container_width=True):
            clear_job()
            st.rerun()

# ═══════════════════════════════════════════════════════════════════════════
# VIEW: RESULT
# ═══════════════════════════════════════════════════════════════════════════
elif st.session_state.view == "result":

    if st.session_state.show_result and st.session_state.result_text:
        tid = st.session_state.result_id

        toolbar = st.columns(3)
        with toolbar[0]:
            if tid:
                st.download_button(
                    "⬇️ Download .txt", data=st.session_state.result_text,
                    file_name=f"transcript_{tid}.txt", mime="text/plain",
                    use_container_width=True,
                )
        with toolbar[1]:
            if tid:
                if st.button("✏️ Ganti nama", use_container_width=True):
                    st.session_state.edit_id = tid
                    st.rerun()
        with toolbar[2]:
            if tid:
                if st.button("🗑️ Hapus", use_container_width=True, type="secondary"):
                    st.session_state.result_text = ""
                    st.session_state.result_id = None
                    st.session_state.show_result = False
                    st.session_state.edit_id = None
                    st.session_state.view = "upload"
                    clear_job()
                    st.rerun()

        # Inline rename
        if st.session_state.edit_id and st.session_state.edit_id == tid:
            rec = get_transcript(tid)
            if rec:
                new_name = st.text_input("Nama baru", value=rec["name"], key="rename_input")
                if st.button("Simpan", key="rename_save"):
                    update_name(tid, new_name)
                    st.session_state.edit_id = None
                    st.rerun()

        # Transcript text
        st.markdown("**Hasil Transkripsi**")
        st.text_area(
            "teks", value=st.session_state.result_text,
            height=350, label_visibility="collapsed",
        )
        st.caption("💡 Seleksi teks & tekan Ctrl+C / Cmd+C untuk menyalin")

        if tid:
            rec = get_transcript(tid)
            if rec:
                st.caption(
                    f"**Model:** {rec['model']} · "
                    f"**File:** {rec['filename']} · "
                    f"**Dibuat:** {rec['created_at']}"
                )

    elif get_job() and get_job()["status"] == "done":
        # Recover: job completed but session state not yet updated
        rec = get_transcript(get_job()["result_id"])
        if rec:
            st.session_state.result_text = rec["text"]
            st.session_state.result_id = rec["id"]
            st.session_state.show_result = True
            clear_job()
            st.rerun()
    
    # ── Partial preview while processing ──
    elif get_job() and get_job()["status"] == "running":
        job = get_job()
        partial = job.get("partial_text", "")
        # If no partial text yet but skip_chunks > 0, show from DB
        if not partial and st.session_state.result_id:
            rec = get_transcript(st.session_state.result_id)
            if rec and rec.get("text"):
                partial = rec["text"]
        if partial:
            st.markdown(f"**⏳ Preview {job['message']}**")
            st.text_area(
                "preview", value=partial,
                height=250, label_visibility="collapsed",
            )
            st.caption(f"💡 Masih transkripsi… {len(partial)} karakter dari estimasi ~{int(job['duration_s']*10)} karakter")
            # Auto-refresh while processing
            time.sleep(5)
            st.rerun()
        else:
            st.info(f"⏳ Belum ada hasil — {job['message']}")
    
    else:
        st.info("Belum ada hasil. Upload audio dan klik transkripsi dulu.")

# ── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption("VoiceTranscribe · whisper.cpp large-v3-turbo · SQLite")
