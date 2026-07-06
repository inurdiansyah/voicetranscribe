"""
pywhispercpp wrapper with chunked processing for smooth progress.
Processes audio in 30-second chunks so progress bar updates
continuously instead of stalling during encode phase.
"""
import os
import subprocess
import tempfile
import threading
import time
from pywhispercpp.model import Model

CHUNK_SEC = 30
MODEL_NAME = "large-v3-turbo"
MODEL_QUAL = "q5_0"
N_THREADS = 2


def _get_duration(audio_path):
    """Get duration in seconds."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", audio_path],
        capture_output=True, text=True, timeout=30,
    )
    return float(r.stdout.strip())


def _split_chunk(audio_path, start_sec, chunk_sec, output_path):
    """Extract a chunk from audio using ffmpeg."""
    subprocess.run(
        ["ffmpeg", "-y", "-ss", str(start_sec), "-t", str(chunk_sec),
         "-i", audio_path, "-ar", "16000", "-ac", "1", output_path],
        capture_output=True, timeout=300,
    )


def transcribe(audio_path, progress_callback=None, language="id", heartbeat_callback=None, chunk_callback=None, skip_chunks=0):
    """
    Transcribe long audio in chunks for smooth progress updates.
    - progress_callback(chunk_pos, total_dur): called per segment
    - heartbeat_callback(): called every ~10s
    - chunk_callback(text, chunk_idx): called after each chunk completes
    - skip_chunks: number of chunks to skip (for resume)
    """
    total_dur = _get_duration(audio_path)
    n_chunks = int(total_dur // CHUNK_SEC) + 1

    model = Model(
        f"{MODEL_NAME}-{MODEL_QUAL}",
        n_threads=N_THREADS,
        print_progress=False,
        print_realtime=False,
        print_timestamps=False,
    )

    params = {}
    if language:
        params["language"] = language

    # Heartbeat
    stop_hb = threading.Event()
    if heartbeat_callback:
        def _hb():
            while not stop_hb.is_set():
                heartbeat_callback()
                stop_hb.wait(10)
        threading.Thread(target=_hb, daemon=True).start()

    all_text = []
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for i in range(n_chunks):
                # Skip already-processed chunks (resume support)
                if i < skip_chunks:
                    continue

                start = i * CHUNK_SEC
                chunk_path = os.path.join(tmpdir, f"chunk_{i:04d}.wav")

                # Extract chunk
                _split_chunk(audio_path, start, CHUNK_SEC, chunk_path)

                # Transcribe chunk
                for seg in model.transcribe(chunk_path, **params):
                    all_text.append(seg.text.strip())
                    if progress_callback and hasattr(seg, 't1'):
                        # Progress = position in audio
                        pos = start + seg.t1 / 100.0
                        progress_callback(pos, total_dur)

                # After chunk done, report position
                if progress_callback:
                    progress_callback(min(start + CHUNK_SEC, total_dur), total_dur)

                # Send partial text to callback
                if chunk_callback:
                    chunk_callback(" ".join(all_text), i)

    finally:
        stop_hb.set()

    return " ".join(all_text)
