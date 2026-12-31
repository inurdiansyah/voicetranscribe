"""
Satu sumber konfigurasi untuk semua path & parameter (override lewat env, lihat .env.example).
Transkripsi memakai model di Replicate (third party) — tidak ada model lokal.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Satu-satunya tempat data hidup (DB & upload). Default: <repo>/data
DATA_DIR = os.path.abspath(os.environ.get("VT_DATA_DIR", os.path.join(BASE_DIR, "data")))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
LIVE_DIR = os.path.join(DATA_DIR, "live")                 # potongan rekaman live sementara
DB_PATH = os.path.join(DATA_DIR, "transcripts.db")

# Default; semuanya bisa diubah dari halaman Pengaturan (tersimpan di DB)
REPLICATE_MODEL = os.environ.get("VT_REPLICATE_MODEL", "victor-upmeet/whisperx")
REPLICATE_API_BASE = os.environ.get("VT_REPLICATE_API_BASE", "https://api.replicate.com/v1")
LANGUAGE = os.environ.get("VT_LANGUAGE", "id")          # "auto" = deteksi otomatis
WORKERS = int(os.environ.get("VT_WORKERS", "3"))         # job paralel (cloud, bukan CPU lokal)
# Rekaman live: potongan audio dari browser dikirim tiap LIVE_SEGMENT_S detik dan ditranskripsi bertahap.
# Akun Replicate dengan saldo < $5 dibatasi 6 prediksi/menit -> 20 dtk (3/menit) aman; turunkan hanya bila saldo cukup.
LIVE_SEGMENT_S = int(os.environ.get("VT_LIVE_SEGMENT_S", "20"))
LIVE_WORKERS = int(os.environ.get("VT_LIVE_WORKERS", "2"))
LIVE_IDLE_S = int(os.environ.get("VT_LIVE_IDLE_S", "120"))   # klien diam selama ini -> sesi ditutup otomatis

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
os.makedirs(LIVE_DIR, exist_ok=True)
