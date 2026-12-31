"""Transkripsi lewat Replicate. Audio dikompres dulu (mono 16 kHz mp3) agar upload kecil & cepat."""
import audio_utils
import replicate_client as rc
import settings
from replicate_client import Cancelled, ReplicateError  # noqa: F401  (diekspor untuk jobs.py)


def model_id():
    return settings.model()


def transcribe(path, on_status=None, cancel=None):
    token = settings.replicate_token()
    if not token:
        raise ReplicateError("API key Replicate belum diisi. Buka ⚙️ Pengaturan di sidebar.")
    try:
        upload_path = audio_utils.ensure_compressed(path)
    except Exception:  # noqa: BLE001 — konversi gagal: kirim file asli
        upload_path = path
    lang = settings.language()
    text, detected = rc.transcribe(upload_path, token, settings.model(), lang,
                                   hf_token=settings.hf_token(), on_status=on_status, cancel=cancel)
    if not text.strip():
        raise ReplicateError("Replicate mengembalikan transkrip kosong (audio sunyi?).")
    return text
