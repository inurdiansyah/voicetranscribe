"""
FFmpeg audio conversion utilities.
"""
import subprocess
import os

SUPPORTED_INPUT = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".wma", ".opus"}
TARGET_SR = 16000
TARGET_FORMAT = "wav"


def needs_conversion(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    # WAV at 16kHz is already optimal for Whisper
    if ext == ".wav":
        return False
    return ext in SUPPORTED_INPUT


def convert_to_wav(input_path, output_dir=None):
    """Convert any supported audio to 16kHz mono WAV. Returns output path."""
    if output_dir is None:
        output_dir = os.path.dirname(input_path)

    basename = os.path.splitext(os.path.basename(input_path))[0]
    output_path = os.path.join(output_dir, f"{basename}_converted.wav")

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-ar", str(TARGET_SR),
        "-ac", "1",
        "-sample_fmt", "s16",
        output_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {result.stderr.strip()}")

    return output_path


def get_audio_duration(input_path):
    """Get duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "csv=p=0",
        input_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return 0
    try:
        return round(float(result.stdout.strip()), 1)
    except ValueError:
        return 0
