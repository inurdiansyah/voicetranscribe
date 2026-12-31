"""
Antrean + worker transkripsi (Replicate). TANPA import streamlit / st.session_state.

- Beberapa worker thread (VT_WORKERS, default 3): job berjalan paralel karena kerja beratnya di cloud.
- State sementara (tahap, pesan, waktu mulai) di memori; state permanen (status, hasil, error) di SQLite
  -> tahan refresh browser. Restart service saat job jalan: job kembali ke 'uploaded' (tinggal klik ulang).
- Stop = set cancel Event -> worker membatalkan prediction di Replicate (berhenti ditagih) dan keluar.
"""
import queue
import threading
import time
import uuid

import config
import db
from transcriber import Cancelled, model_id, transcribe

_lock = threading.Lock()
_queue = queue.Queue()
_workers = []
_state = {}      # tid -> {"stage","message","started_at","cancel","token"}
_queued = []     # tid dalam antrean (urut)


def _ensure_workers():
    with _lock:
        _workers[:] = [w for w in _workers if w.is_alive()]
        while len(_workers) < config.WORKERS:
            w = threading.Thread(target=_loop, name=f"vt-worker-{len(_workers)}", daemon=True)
            w.start()
            _workers.append(w)


def enqueue(tid):
    """Masukkan ke antrean. False bila sudah antre/berjalan."""
    with _lock:
        if tid in _state or tid in _queued:
            return False
        _queued.append(tid)
    db.set_status(tid, "queued")
    _queue.put(tid)
    _ensure_workers()
    return True


def cancel(tid):
    with _lock:
        st = _state.get(tid)
        if st:
            st["cancel"].set()
            st["message"] = "Membatalkan…"
            return
        was_queued = tid in _queued
        if was_queued:
            _queued.remove(tid)
    if was_queued:
        db.set_status(tid, "uploaded")


def info(tid):
    with _lock:
        st = _state.get(tid)
        if st:
            return {"state": "running", "stage": st["stage"], "message": st["message"], "started_at": st["started_at"]}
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
        tid = _queue.get()
        with _lock:
            if tid not in _queued:      # dibatalkan saat masih antre
                continue
            _queued.remove(tid)
            st = _state[tid] = {"stage": "upload", "message": "Menyiapkan…", "started_at": time.time(),
                                "cancel": threading.Event(), "token": uuid.uuid4().hex[:8]}
        try:
            _run(tid, st)
        finally:
            with _lock:
                _state.pop(tid, None)


def _run(tid, st):
    token = st["token"]
    try:
        rec = db.get_transcript(tid)
        if not rec:
            return
        db.start_run(tid, token)
        text = transcribe(rec["file_path"], cancel=st["cancel"],
                          on_status=lambda stage, msg: _set(tid, stage=stage, message=msg))
        db.finish_transcript(tid, text, token, model_id())
    except Cancelled:
        db.set_status(tid, "uploaded")
    except Exception as e:  # noqa: BLE001 — simpan alasan, jangan matikan worker
        db.set_status(tid, "uploaded", error=str(e)[:500])
