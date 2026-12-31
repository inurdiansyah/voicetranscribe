"""
Wrapper pywhispercpp: transkripsi per chunk 30 detik (progress halus, bisa
di-stop & dilanjutkan). Model di-load SEKALI per proses lalu dipakai ulang.
"""
import os
import tempfile
import threading

import config
from audio_utils import extract_chunk, get_audio_duration

_model = None
_model_lock = threading.Lock()


def model_id():
    return f"{config.MODEL_NAME}-{config.MODEL_QUANT}"


def get_model():
    global _model
    with _model_lock:
        if _model is None:
            from pywhispercpp.model import Model
            _model = Model(
                model_id(),
                models_dir=config.MODELS_DIR,
                n_threads=config.N_THREADS,
                print_progress=False,
                print_realtime=False,
                print_timestamps=False,
            )
        return _model


class Cancelled(Exception):
    pass


def transcribe(wav_path, language=None, skip_chunks=0, on_progress=None, on_chunk=None, cancel=None):
    """
    Transkripsi `wav_path` (WAV 16 kHz mono).
    - skip_chunks : lewati N chunk pertama (resume)
    - on_progress(pos_sec, total_sec)
    - on_chunk(chunk_text, chunk_idx) : dipanggil tiap chunk selesai
    - cancel : threading.Event; bila set, berhenti di batas chunk berikutnya -> Cancelled
    Return teks gabungan dari chunk yang diproses di panggilan ini.
    """
    language = language or config.LANGUAGE
    total = get_audio_duration(wav_path)
    if total <= 0:
        raise RuntimeError("Durasi audio tidak terbaca (file rusak?)")
    n_chunks = int(total // config.CHUNK_SEC) + (1 if total % config.CHUNK_SEC else 0)

    model = get_model()
    parts = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(skip_chunks, n_chunks):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            start = i * config.CHUNK_SEC
            chunk_path = os.path.join(tmp, f"chunk_{i:05d}.wav")
            extract_chunk(wav_path, start, config.CHUNK_SEC, chunk_path)
            segs = model.transcribe(chunk_path, language=language)
            chunk_text = " ".join(s.text.strip() for s in segs if s.text.strip())
            os.remove(chunk_path)
            if chunk_text:
                parts.append(chunk_text)
            if on_progress:
                on_progress(min(start + config.CHUNK_SEC, total), total)
            if on_chunk:
                on_chunk(chunk_text, i)
    return " ".join(parts)
