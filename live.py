"""
Rekaman live dari browser: logika murni (TANPA import streamlit / starlette) supaya mudah dites.

Alur
  browser (recorder.html) memotong rekaman tiap ~20 dtk -> POST tiap potongan -> disimpan di disk + tabel live_chunks
  -> worker mengirim potongan ke Replicate (WhisperX) -> teks live tersusun dari segmen per potongan
  -> Stop (atau klien hilang > LIVE_IDLE_S) -> semua potongan digabung jadi 1 file -> dibuat transkrip di riwayat
  -> (opsional) transkripsi akhir seluruh audio lewat antrean biasa (lebih akurat); teks live tetap tersimpan bila gagal.

Keamanan: potongan dikirim dengan token bertanda tangan HMAC (email + kedaluwarsa) yang dibuat server saat halaman
dibuka; sesi hanya bisa dipakai pemilik token. Token Replicate tidak pernah sampai ke browser.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid

import audio_utils
import config
import db
import replicate_client as rc
import settings

SID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
MAX_CHUNK_BYTES = 15 * 1024 * 1024
MAX_SEQ = 4000                      # ~22 jam pada potongan 20 dtk
_EXT = {"webm": ".webm", "ogg": ".ogg", "mp4": ".m4a", "mpeg": ".mp3", "wav": ".wav", "aac": ".aac"}
_PROC_KEY = secrets.token_bytes(32)  # cadangan bila VT_SECRET_KEY kosong (token hangus saat restart)

_lock = threading.Lock()
_manage_lock = threading.Lock()   # manage_once tidak boleh jalan paralel (cegah finalize ganda)
_threads = []


# ── Token ───────────────────────────────────────────────────────────────────
def _key():
    return hashlib.sha256(b"vt-live|" + (config.SECRET_KEY.encode() if config.SECRET_KEY else _PROC_KEY)).digest()


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def make_token(email, ttl=8 * 3600, now=None):
    payload = _b64(json.dumps({"e": email, "x": int((now or time.time()) + ttl)}).encode())
    sig = hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_token(token, now=None):
    """Return email bila token sah & belum kedaluwarsa, selain itu None."""
    try:
        payload, sig = (token or "").split(".", 1)
        good = hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["x"] < (now or time.time()):
            return None
        return data["e"]
    except Exception:  # noqa: BLE001 — token rusak = tidak sah
        return None


# ── Penerimaan potongan ─────────────────────────────────────────────────────
def _ext_for(mime):
    m = (mime or "").lower()
    for k, v in _EXT.items():
        if k in m:
            return v
    return ".webm"


def store_chunk(email, sid, seq, dur, data, mime):
    """Simpan 1 potongan. Return (http_status, pesan)."""
    if not SID_RE.match(sid or ""):
        return 400, "sid tidak valid"
    if not (0 <= seq <= MAX_SEQ):
        return 400, "seq di luar batas"
    if not data or len(data) < 200:
        return 400, "potongan kosong"
    if len(data) > MAX_CHUNK_BYTES:
        return 413, "potongan terlalu besar"
    now = time.time()
    sess = db.live_get_session(sid)
    if sess is None:
        db.live_create_session(sid, email, now)
    elif sess["owner_email"] != email:
        return 403, "bukan sesi Anda"
    elif sess["status"] not in ("recording", "stopping"):
        return 409, "sesi sudah ditutup"
    d = os.path.join(config.LIVE_DIR, sid)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{seq:05d}{_ext_for(mime)}")
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    db.live_add_chunk(sid, seq, path, max(0.0, min(float(dur or 0), 180.0)), now)
    start()
    return 200, "ok"


def stop_session(email, sid, total, final_pass=True):
    if not SID_RE.match(sid or ""):
        return 400, "sid tidak valid"
    sess = db.live_get_session(sid)
    if sess is None:
        db.live_create_session(sid, email, time.time())
        db.live_set_session(sid, status="failed", error="Tidak ada audio terekam.", stop_ts=time.time())
        return 200, "kosong"
    if sess["owner_email"] != email:
        return 403, "bukan sesi Anda"
    if sess["status"] == "recording":
        db.live_set_session(sid, status="stopping", expected=int(total), stop_ts=time.time(),
                            final_pass=1 if final_pass else 0)
    start()
    return 200, "ok"


# ── Teks live ───────────────────────────────────────────────────────────────
def live_text(chunks):
    """Susun teks dari segmen tiap potongan; offset = jumlah durasi potongan sebelumnya."""
    segs, off = [], 0.0
    for c in sorted(chunks, key=lambda c: c["seq"]):
        if c.get("segments"):
            for s in json.loads(c["segments"]):
                segs.append({"start": off + float(s.get("start") or 0), "text": s.get("text")})
        off += c.get("dur") or 0
    return rc.format_segments(segs)


def status_view(email, sid):
    """Data untuk polling klien. None bila sesi bukan milik email."""
    sess = db.live_get_session(sid) if SID_RE.match(sid or "") else None
    if sess is None:
        return {"status": "none", "text": "", "total": 0, "done": 0, "pending": 0, "failed": 0}
    if sess["owner_email"] != email:
        return None
    ch = db.live_chunks(sid)
    count = lambda st: sum(1 for c in ch if c["status"] == st)  # noqa: E731
    errs = sorted({c["error"] for c in ch if c["status"] == "failed" and c["error"]})
    return {"status": sess["status"], "text": live_text(ch), "total": len(ch), "done": count("done"),
            "pending": count("pending") + count("processing"), "failed": count("failed"),
            "transcript_id": sess["transcript_id"], "error": sess["error"] or (errs[0] if errs else None)}


# ── Worker ──────────────────────────────────────────────────────────────────
def start():
    """Nyalakan worker potongan + manager sesi (idempoten)."""
    with _lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        names = {t.name for t in _threads}
        if "vt-live-manager" not in names:
            t = threading.Thread(target=_manager_loop, name="vt-live-manager", daemon=True)
            t.start()
            _threads.append(t)
        for i in range(config.LIVE_WORKERS):
            n = f"vt-live-worker-{i}"
            if n not in names:
                t = threading.Thread(target=_worker_loop, name=n, daemon=True)
                t.start()
                _threads.append(t)


def _worker_loop():
    while True:
        try:
            c = db.live_claim_chunk()
        except Exception:  # noqa: BLE001
            time.sleep(2)
            continue
        if not c:
            time.sleep(1)
            continue
        try:
            process_chunk(c)
        except Exception as e:  # noqa: BLE001 — satu potongan buruk tidak boleh mematikan worker
            db.live_fail_chunk(c["session_id"], c["seq"], str(e), retry=False)


def process_chunk(c):
    sid, seq = c["session_id"], c["seq"]
    token = settings.replicate_token()
    if not token:
        db.live_fail_chunk(sid, seq, "API key Replicate belum diisi (⚙️ Pengaturan).", retry=False)
        return
    try:
        path = audio_utils.ensure_compressed(c["path"])
        out = rc.run(path, token, settings.model(), settings.language())
    except (rc.ReplicateError, OSError, rc.requests.RequestException) as e:
        retry = c["attempts"] < 3 and "tidak valid" not in str(e) and "Saldo" not in str(e)
        db.live_fail_chunk(sid, seq, str(e), retry=retry)
        if retry:
            time.sleep(4)
        return
    except RuntimeError as e:      # ffmpeg gagal: potongan rusak, jangan diulang
        db.live_fail_chunk(sid, seq, str(e), retry=False)
        return
    segs = [{"start": s.get("start"), "text": (s.get("text") or "").strip()}
            for s in out.get("segments") or [] if (s.get("text") or "").strip()]
    db.live_finish_chunk(sid, seq, json.dumps(segs, ensure_ascii=False))


def _manager_loop():
    db.live_reset_interrupted()
    while True:
        try:
            manage_once()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)


def manage_once(now=None):
    with _manage_lock:
        _manage(now or time.time())


def _manage(now):
    for s in db.live_open_sessions():
        ch = db.live_chunks(s["id"])
        if s["status"] == "recording" and now - s["last_chunk_ts"] > config.LIVE_IDLE_S:
            # klien hilang (tab ditutup / baterai habis): selesaikan apa yang sudah masuk
            db.live_set_session(s["id"], status="stopping", expected=len(ch), stop_ts=now, final_pass=s["final_pass"])
            s = db.live_get_session(s["id"])
        if s["status"] != "stopping":
            continue
        busy = any(c["status"] in ("pending", "processing") for c in ch)
        have = {c["seq"] for c in ch}
        complete = s["expected"] is None or all(i in have for i in range(s["expected"]))
        if not busy and (complete or now - (s["stop_ts"] or now) > 60):
            finalize(s, ch)


def finalize(s, chunks):
    sid = s["id"]
    files = [c["path"] for c in sorted(chunks, key=lambda c: c["seq"]) if os.path.exists(c["path"])]
    if not files:
        db.live_set_session(sid, status="failed", error="Tidak ada audio terekam.")
        return
    text = live_text(chunks)
    stamp = time.strftime("%d %b %H:%M", time.localtime(s["created_ts"]))
    name = f"Live {stamp}"
    out = os.path.join(config.UPLOAD_DIR, f"{uuid.uuid4().hex}.mp3")
    err = None
    try:
        _concat(files, out)
        dur = audio_utils.get_audio_duration(out)
    except Exception as e:  # noqa: BLE001 — teks live tetap diselamatkan walau penggabungan audio gagal
        err, out, dur = f"Penggabungan audio gagal: {e}", None, sum(c.get("dur") or 0 for c in chunks)
    tid = db.insert_uploaded(name, f"{name}.mp3", out, dur, owner_email=s["owner_email"])
    live_model = f"live: {settings.model()}"
    run_final = bool(s["final_pass"]) and out and settings.replicate_token()
    if run_final:
        db.set_text(tid, text, model=live_model)       # status tetap 'uploaded' lalu masuk antrean
        import jobs                                     # impor lambat: jobs -> transcriber -> settings
        jobs.enqueue(tid)
    else:
        db.set_text(tid, text, model=live_model, status="done")
        if err:
            db.set_status(tid, "done", error=err)
    db.live_set_session(sid, status="done", transcript_id=tid, error=err)
    shutil.rmtree(os.path.join(config.LIVE_DIR, sid), ignore_errors=True)


def _concat(files, out):
    d = os.path.dirname(out)
    lst = os.path.join(d, f".concat-{uuid.uuid4().hex}.txt")
    with open(lst, "w") as f:
        for p in files:
            f.write("file '" + p.replace("'", "'\\''") + "'\n")
    try:
        r = subprocess.run([audio_utils.ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                            "-i", lst, "-vn", "-ar", "16000", "-ac", "1", "-b:a", "48k", out],
                           capture_output=True, text=True, timeout=600)
    finally:
        os.remove(lst)
    if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        raise RuntimeError((r.stderr.strip().splitlines() or ["ffmpeg gagal"])[-1])
