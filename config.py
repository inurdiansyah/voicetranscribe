"""
Satu sumber konfigurasi untuk semua path & parameter.
Semua bisa di-override lewat environment variable (lihat .env.example).
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Satu-satunya tempat data hidup (DB, upload, model). Default: <repo>/data
DATA_DIR = os.path.abspath(os.environ.get("VT_DATA_DIR", os.path.join(BASE_DIR, "data")))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
MODELS_DIR = os.path.join(DATA_DIR, "models")
DB_PATH = os.path.join(DATA_DIR, "transcripts.db")

MODEL_NAME = os.environ.get("VT_MODEL", "large-v3-turbo")
MODEL_QUANT = os.environ.get("VT_MODEL_QUANT", "q5_0")
N_THREADS = int(os.environ.get("VT_THREADS", "2"))
LANGUAGE = os.environ.get("VT_LANGUAGE", "id")
CHUNK_SEC = 30

# Kosong = tanpa password (HANYA aman jika sudah di belakang Cloudflare Access / localhost).
APP_PASSWORD = os.environ.get("VT_PASSWORD", "")

for _d in (DATA_DIR, UPLOAD_DIR, MODELS_DIR):
    os.makedirs(_d, exist_ok=True)
