"""
Satu sumber konfigurasi untuk semua path & parameter (override lewat env, lihat .env.example).
Transkripsi memakai model di Replicate (third party) — tidak ada model lokal.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Satu-satunya tempat data hidup (DB & upload). Default: <repo>/data
DATA_DIR = os.path.abspath(os.environ.get("VT_DATA_DIR", os.path.join(BASE_DIR, "data")))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "transcripts.db")

# Default; semuanya bisa diubah dari halaman Pengaturan (tersimpan di DB)
REPLICATE_MODEL = os.environ.get("VT_REPLICATE_MODEL", "victor-upmeet/whisperx")
REPLICATE_API_BASE = os.environ.get("VT_REPLICATE_API_BASE", "https://api.replicate.com/v1")
LANGUAGE = os.environ.get("VT_LANGUAGE", "id")          # "auto" = deteksi otomatis
WORKERS = int(os.environ.get("VT_WORKERS", "3"))         # job paralel (cloud, bukan CPU lokal)

# Login Google (st.login): kredensial ada di .streamlit/secrets.toml, BUKAN di kode.
ALLOWED_DOMAIN = os.environ.get("VT_ALLOWED_DOMAIN", "zero-one-group.com").lower().lstrip("@")
# Akun kantor yang belum terdaftar otomatis dibuat sebagai MEMBER saat login pertama (admin hanya dari VT_ADMIN_EMAILS / diubah admin).
AUTO_MEMBER = os.environ.get("VT_AUTO_MEMBER", "1") != "0"
ADMIN_EMAILS = [e.strip().lower() for e in os.environ.get("VT_ADMIN_EMAILS", "").split(",") if e.strip()]

# Fallback saat Google belum dikonfigurasi. Kosong = tanpa login (HANYA aman jika di belakang Cloudflare Access / localhost).
APP_PASSWORD = os.environ.get("VT_PASSWORD", "")
# Master key untuk enkripsi API key di DB (AES-256-GCM). Simpan di luar DB (env), cadangkan di password manager.
SECRET_KEY = os.environ.get("VT_SECRET_KEY", "")

os.makedirs(UPLOAD_DIR, exist_ok=True)
