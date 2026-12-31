"""
FFmpeg helper. Memakai ffmpeg sistem; fallback ke binary dari imageio-ffmpeg
kalau ffmpeg/ffprobe tidak ada di PATH.
"""
import os
import re
import shutil
import subprocess

SUPPORTED_INPUT = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".wma", ".opus", ".mp4", ".webm"}
TARGET_SR = 16000


def ffmpeg_bin():
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # pragma: no cover
        raise RuntimeError("ffmpeg tidak ditemukan (apt install ffmpeg atau pip install imageio-ffmpeg)") from e


def get_audio_duration(path):
    """Durasi (detik). 0 jika gagal dibaca."""
    probe = shutil.which("ffprobe")
    if probe:
        r = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=60,
        )
        try:
            return round(float(r.stdout.strip()), 1)
        except ValueError:
            return 0
    # Fallback tanpa ffprobe: parse "Duration: HH:MM:SS.xx" dari stderr ffmpeg
    r = subprocess.run([ffmpeg_bin(), "-i", path], capture_output=True, text=True, timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if not m:
        return 0
    h, mi, s = m.groups()
    return round(int(h) * 3600 + int(mi) * 60 + float(s), 1)


def compressed_path_for(path):
    return os.path.splitext(path)[0] + ".16k.mp3"


def ensure_compressed(path):
    """Mono 16 kHz mp3 ~32 kbps (1 jam ~ 14 MB) untuk upload ke Replicate. Cache di samping file asli."""
    out = compressed_path_for(path)
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return out
    tmp = out + ".part.mp3"
    r = subprocess.run(
        [ffmpeg_bin(), "-y", "-i", path, "-vn", "-ar", str(TARGET_SR), "-ac", "1", "-b:a", "32k", tmp],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        if os.path.exists(tmp):
            os.remove(tmp)
        lines = [l for l in r.stderr.strip().splitlines() if l.strip()]
        raise RuntimeError(f"FFmpeg gagal: {lines[-1] if lines else r.returncode}")
    os.replace(tmp, out)
    return out
