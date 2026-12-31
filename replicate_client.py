"""
Klien tipis Replicate (REST): upload file -> buat prediction -> poll -> ambil segmen.
Default model: victor-upmeet/whisperx (large-v3, timestamp per segmen, diarization opsional).
Token tidak pernah masuk log/URL; hanya dikirim sebagai header Authorization.
"""
import os
import time

import requests

import config

_version_cache = {}
_TIMEOUT = 60


class ReplicateError(Exception):
    pass


class RateLimited(ReplicateError):
    def __init__(self, msg, retry_after=10):
        super().__init__(msg)
        self.retry_after = retry_after


class Cancelled(Exception):
    pass


def _h(token):
    return {"Authorization": f"Bearer {token}", "User-Agent": "voicetranscribe/2"}


def _check(r, what):
    if r.status_code < 300:
        return r
    detail = ""
    try:
        j = r.json()
        detail = j.get("detail") or j.get("title") or ""
    except ValueError:
        detail = r.text[:200]
    if r.status_code == 401:
        raise ReplicateError("Token Replicate tidak valid / kedaluwarsa (cek di Pengaturan).")
    if r.status_code == 402:
        raise ReplicateError("Saldo Replicate habis — top up di replicate.com/account/billing.")
    if r.status_code == 404:
        raise ReplicateError(f"{what}: tidak ditemukan ({detail}). Cek nama model di Pengaturan.")
    if r.status_code == 429:
        try:
            wait = float(r.headers.get("Retry-After") or r.json().get("retry_after") or 10)
        except (ValueError, TypeError):
            wait = 10.0
        raise RateLimited("Replicate membatasi request (429). Coba lagi sebentar lagi.", wait)
    raise ReplicateError(f"{what}: HTTP {r.status_code} {detail}".strip())


def verify(token):
    """Cek token. Return username akun."""
    r = _check(requests.get(f"{config.REPLICATE_API_BASE}/account", headers=_h(token), timeout=_TIMEOUT), "Cek akun")
    return r.json().get("username") or "ok"


def _latest_version(token, model):
    if model in _version_cache:
        return _version_cache[model]
    if ":" in model:                       # owner/name:versionhash
        _version_cache[model] = model.split(":", 1)[1]
        return _version_cache[model]
    r = _check(requests.get(f"{config.REPLICATE_API_BASE}/models/{model}", headers=_h(token), timeout=_TIMEOUT),
               "Ambil model")
    ver = (r.json().get("latest_version") or {}).get("id")
    if not ver:
        raise ReplicateError(f"Model {model} tidak punya versi publik.")
    _version_cache[model] = ver
    return ver


def _retry(fn, cancel=None, tries=8):
    """Jalankan fn; bila kena batas laju (429) tunggu sesuai Retry-After lalu ulangi."""
    for i in range(tries):
        try:
            return fn()
        except RateLimited as e:
            if i == tries - 1:
                raise
            end = time.time() + max(e.retry_after, 2) + 0.5 * i
            while time.time() < end:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                time.sleep(0.5)


def upload(token, path):
    """Upload file ke Replicate Files API; return URL yang bisa dipakai sebagai input (berlaku 24 jam)."""
    with open(path, "rb") as f:
        r = requests.post(f"{config.REPLICATE_API_BASE}/files", headers=_h(token),
                          files={"content": (os.path.basename(path), f)}, timeout=600)
    _check(r, "Upload audio")
    return r.json()["urls"]["get"]


def _create(token, model, audio_url, language, hf_token):
    inp = {"audio_file": audio_url, "align_output": True}
    if language and language != "auto":
        inp["language"] = language
    if hf_token:
        inp.update(diarization=True, huggingface_access_token=hf_token)
    body = {"version": _latest_version(token, model), "input": inp}
    r = _check(requests.post(f"{config.REPLICATE_API_BASE}/predictions", headers=_h(token), json=body,
                             timeout=_TIMEOUT), "Mulai prediction")
    return r.json()


def _get(token, pid):
    return _check(requests.get(f"{config.REPLICATE_API_BASE}/predictions/{pid}", headers=_h(token),
                               timeout=_TIMEOUT), "Cek prediction").json()


def _cancel(token, pid):
    try:
        requests.post(f"{config.REPLICATE_API_BASE}/predictions/{pid}/cancel", headers=_h(token), timeout=_TIMEOUT)
    except requests.RequestException:
        pass


def _ts(sec):
    sec = int(sec or 0)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def format_segments(segments):
    """Segmen -> teks per baris: '[HH:MM:SS] (SPEAKER_00) kalimat'."""
    lines = []
    for s in segments or []:
        txt = (s.get("text") or "").strip()
        if not txt:
            continue
        spk = f" {s['speaker']}:" if s.get("speaker") else ""
        lines.append(f"[{_ts(s.get('start'))}]{spk} {txt}")
    return "\n".join(lines)


def run(path, token, model, language, hf_token=None, on_status=None, cancel=None, poll_sec=3):
    """Jalankan seluruh alur. on_status(stage, msg) stage: upload|queued|running. Return output model (dict)."""
    say = on_status or (lambda *_: None)

    def check_cancel(pid=None):
        if cancel is not None and cancel.is_set():
            if pid:
                _cancel(token, pid)
            raise Cancelled()

    say("upload", "Mengunggah audio ke Replicate…")
    check_cancel()
    url = _retry(lambda: upload(token, path), cancel)
    check_cancel()
    say("queued", "Menunggu Replicate…")
    pred = _retry(lambda: _create(token, model, url, language, hf_token), cancel)
    pid = pred["id"]
    errors = 0
    while True:
        check_cancel(pid)
        status = pred.get("status")
        if status == "succeeded":
            return pred.get("output") or {}
        if status in ("failed", "canceled"):
            raise ReplicateError(f"Replicate {status}: {str(pred.get('error') or '')[:300]}")
        say("running" if status == "processing" else "queued",
            "Diproses di Replicate…" if status == "processing" else "Menunggu GPU Replicate (cold start)…")
        time.sleep(poll_sec)
        try:
            pred = _get(token, pid)
            errors = 0
        except (requests.RequestException, ReplicateError) as e:
            errors += 1                         # gangguan jaringan sesaat: tetap coba lagi
            if errors >= 8 or (isinstance(e, ReplicateError) and "tidak valid" in str(e)):
                raise


def transcribe(path, token, model, language, hf_token=None, on_status=None, cancel=None, poll_sec=3):
    """Return (teks berformat, bahasa terdeteksi)."""
    out = run(path, token, model, language, hf_token, on_status, cancel, poll_sec)
    return format_segments(out.get("segments")), out.get("detected_language")
