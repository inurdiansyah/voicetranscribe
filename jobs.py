"""
Antrian + worker transkripsi. TANPA import streamlit dan tanpa st.session_state,
jadi aman dipanggil dari thread mana pun.

- Satu worker thread per proses -> satu transkripsi pada satu waktu (CPU/RAM terbatas),
  sisanya antre (status 'queued', urutan FIFO).
- State progres (persen, pesan) ada di memori worker; state permanen (status, teks
  parsial, last_chunk) ada di SQLite -> tahan refresh browser & restart service.
- Stop = set cancel Event -> worker benar-benar berhenti di batas chunk berikutnya.
"""
import queue
import threading
import time
import uuid

import db
from audio_utils import ensure_wav
from transcriber import Cancelled, model_id, transcribe

_lock = threading.Lock()
_queue = queue.Queue()
_worker = None
_state = {}      # tid -> {"progress", "message", "started_at", "cancel", "token"}
_queued = []     # tid dalam antrean (urut)


def _ensure_worker():
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_loop, name="vt-worker", daemon=True)
        _worker.start()


def enqueue(tid, restart=False):
    """Masukkan transkrip ke antrean. False bila sudah antre/berjalan."""
    with _lock:
        if tid in _state or tid in _queued:
            return False
        _queued.append(tid)
    db.set_status(tid, "queued")
    _queue.put((tid, restart))
    _ensure_worker()
    return True


def cancel(tid):
    """Stop job (berjalan atau antre). Teks parsial tetap tersimpan."""
    with _lock:
        st = _state.get(tid)
        if st:
            st["cancel"].set()
            st["message"] = "Menghentikan… (selesaikan chunk saat ini)"
            return
        was_queued = tid in _queued
        if was_queued:
            _queued.remove(tid)
    if was_queued:
        db.set_status(tid, "uploaded")


def info(tid):
    """Snapshot progres untuk UI, atau None bila tidak aktif di worker ini."""
    with _lock:
        st = _state.get(tid)
        if st:
            return {"state": "running", "progress": st["progress"], "message": st["message"],
                    "started_at": st["started_at"]}
        if tid in _queued:
            return {"state": "queued", "position": _queued.index(tid) + 1}
    return None


def active_ids():
    with _lock:
        return set(_state) | set(_queued)


def _set(tid, **kw):
    with _lock:
        if tid in _state:
            _state[tid].update(kw)


def _loop():
    while True:
        tid, restart = _queue.get()
        with _lock:
            if tid not in _queued:      # dibatalkan saat masih antre
                continue
            _queued.remove(tid)
            _state[tid] = {"progress": 0.0, "message": "Menyiapkan…", "started_at": time.time(),
                           "cancel": threading.Event(), "token": uuid.uuid4().hex[:8]}
            st = _state[tid]
        try:
            _run(tid, restart, st)
        finally:
            with _lock:
                _state.pop(tid, None)


def _run(tid, restart, st):
    token, cancel_ev = st["token"], st["cancel"]
    try:
        rec = db.get_transcript(tid)
        if not rec:
            return
        db.start_run(tid, token, restart=restart)
        rec = db.get_transcript(tid)
        prior_text, skip = rec["text"] or "", int(rec["last_chunk"] or 0)

        _set(tid, message="Mengonversi audio…")
        wav = ensure_wav(rec["file_path"])
        if cancel_ev.is_set():
            raise Cancelled()

        _set(tid, message="Memuat model (sekali per proses)…")
        acc = [prior_text] if prior_text else []

        def on_progress(pos, total):
            _set(tid, progress=min(pos / total, 0.99) if total else 0.0,
                 message=f"Transkripsi… {pos:.0f}s / {total:.0f}s"
                         + (f" (lanjut dari chunk {skip})" if skip else ""))

        def on_chunk(text, idx):
            if text:
                acc.append(text)
            db.save_partial(tid, " ".join(acc), idx + 1, token)

        transcribe(wav, skip_chunks=skip, on_progress=on_progress, on_chunk=on_chunk, cancel=cancel_ev)
        db.finish_transcript(tid, " ".join(acc), token, model_id())
    except Cancelled:
        db.set_status(tid, "uploaded")
    except Exception as e:  # noqa: BLE001 — simpan alasan, jangan matikan worker
        db.set_status(tid, "uploaded", error=str(e)[:500])
