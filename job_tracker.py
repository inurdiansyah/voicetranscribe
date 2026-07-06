"""
Persistent job tracker — survives Streamlit reload.
Writes progress/result to a JSON file so even if user reloads,
the UI can recover the ongoing or completed job.
"""
import json
import os
import threading
import time
import uuid

TRACKER_DIR = os.path.join(os.path.dirname(__file__), "data")
TRACKER_PATH = os.path.join(TRACKER_DIR, "active_job.json")
LOCK = threading.Lock()


def _r():
    os.makedirs(TRACKER_DIR, exist_ok=True)


def _read():
    _r()
    try:
        with open(TRACKER_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _write(data):
    _r()
    with LOCK:
        with open(TRACKER_PATH, "w") as f:
            json.dump(data, f)


# ── Public API ──────────────────────────────────────────────────────────────

def create_job(name, duration_s):
    """Create a new job entry, return job_id."""
    job_id = uuid.uuid4().hex[:12]
    _write({
        "job_id": job_id,
        "name": name,
        "duration_s": duration_s,
        "status": "running",
        "progress": 0.0,
        "message": "Memuat model…",
        "result_id": None,
        "error": None,
        "started_at": time.time(),
    })
    return job_id


def update_progress(job_id, progress, message):
    job = _read()
    if job and job["job_id"] == job_id:
        job["progress"] = progress
        job["message"] = message
        _write(job)


def update_partial(job_id, text):
    """Store partial transcription text for real-time preview."""
    job = _read()
    if job and job["job_id"] == job_id:
        job["partial_text"] = text
        _write(job)


def complete_job(job_id, result_id):
    job = _read()
    if job and job["job_id"] == job_id:
        job["status"] = "done"
        job["progress"] = 1.0
        job["message"] = "✅ Selesai!"
        job["result_id"] = result_id
        _write(job)


def fail_job(job_id, error):
    job = _read()
    if job and job["job_id"] == job_id:
        job["status"] = "error"
        job["message"] = f"❌ Gagal: {error}"
        job["error"] = str(error)
        _write(job)


def get_job():
    """Return current job dict, or None."""
    return _read()


def clear_job():
    """Remove tracker file (called when user starts fresh)."""
    try:
        os.remove(TRACKER_PATH)
    except FileNotFoundError:
        pass


def is_running():
    job = _read()
    return job is not None and job["status"] == "running"
