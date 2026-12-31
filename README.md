<div align="center">
  <h1>🎤 VoiceTranscribe</h1>
  <p><strong>Self-Hosted Speech-to-Text with whisper.cpp</strong></p>
  <p>Upload audio → Transcribe → Lihat hasil — semua di VPS kamu sendiri, 100% gratis & privat</p>
  <br>
  <p>
    <img src="https://img.shields.io/badge/Python-3.11-blue?logo=python" alt="Python 3.11"/>
    <img src="https://img.shields.io/badge/whisper.cpp-large--v3--turbo-orange" alt="Whisper large-v3-turbo"/>
    <img src="https://img.shields.io/badge/Streamlit-1.58-red?logo=streamlit" alt="Streamlit"/>
    <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite" alt="SQLite"/>
    <img src="https://img.shields.io/badge/license-MIT-green" alt="License MIT"/>
  </p>
</div>

---

## ✨ Fitur

| Fitur | Status |
|-------|--------|
| Upload audio (MP3, M4A, WAV, OGG, FLAC, AAC, Opus, WMA) | ✅ |
| Auto-convert ke 16kHz WAV via FFmpeg | ✅ |
| Transkripsi dengan **large-v3-turbo** (akurasi tinggi) | ✅ |
| Progress bar real-time (chunked processing per 30 detik) | ✅ |
| **Stop & Resume** — stop di tengah, lanjut nanti | ✅ |
| **Preview real-time** — lihat teks sebelum selesai | ✅ |
| History + Search + Ganti nama | ✅ |
| Download .txt, Copy, Delete | ✅ |
| **Token guard** — aman dari overwrite antar sesi | ✅ |
| **File-based job tracker** — tahan refresh/reload | ✅ |
| Semua data di SQLite — privat di VPS kamu | ✅ |

## 🚀 Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/inurdiansyah/voicetranscribe.git /opt/voicetranscribe
cd /opt/voicetranscribe
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env      # WAJIB isi VT_PASSWORD
```

`ffmpeg` dipakai dari sistem (`apt install ffmpeg`); kalau tidak ada, otomatis pakai binary dari `imageio-ffmpeg`.
Model (`large-v3-turbo-q5_0`, ~550 MB) diunduh otomatis ke `data/models/` saat transkripsi pertama.

### 2. Jalankan

```bash
set -a; . ./.env; set +a
venv/bin/streamlit run app.py     # http://127.0.0.1:8502 (lihat .streamlit/config.toml)
```

### 3. Service (systemd)

```bash
sudo cp deploy/voicetranscribe.service /etc/systemd/system/voicetranscribe@.service
sudo systemctl enable --now voicetranscribe@$USER
```

### 4. Domain (Cloudflare Tunnel)

Public hostname `transcriber.immersive.biz.id` → `http://localhost:8502`. Aplikasi hanya listen di 127.0.0.1;
password via `VT_PASSWORD` (atau pasang Cloudflare Access di depannya).

## ⚙️ Konfigurasi (env)

| Variabel | Default | Keterangan |
|---|---|---|
| `VT_PASSWORD` | kosong | Password login. Kosong = tanpa login (jangan dipakai di publik) |
| `VT_DATA_DIR` | `./data` | DB, upload, model — satu-satunya lokasi data |
| `VT_MODEL` / `VT_MODEL_QUANT` | `large-v3-turbo` / `q5_0` | Model whisper.cpp |
| `VT_THREADS` | `2` | Thread CPU |
| `VT_LANGUAGE` | `id` | Bahasa audio |

## 🧱 Arsitektur (setelah stabilisasi)

- `jobs.py`: **satu worker thread + antrean FIFO**. Banyak upload boleh, jalan satu per satu. **Stop benar-benar menghentikan** worker (di batas chunk), teks parsial tersimpan.
- State permanen di SQLite (`status`, `last_chunk`, teks parsial). Restart service / refresh browser tidak menghilangkan progres; job yang terputus kembali ke `uploaded` dan bisa **dilanjutkan**.
- UI Streamlit tipis: tidak ada thread yang menyentuh `st.session_state`, tidak ada file tracker global.
- Model whisper di-load **sekali per proses**.

## 📊 Model Comparison

| Model | Ukuran | RAM | Akurasi | Kecepatan (21 menit audio) |
|-------|--------|-----|---------|---------------------------|
| **large-v3-turbo** (default) | 548 MB | ~800 MB | ⭐⭐⭐⭐⭐ Tertinggi | ~25-40 menit |
| small-q5_1 | 182 MB | ~400 MB | ⭐⭐⭐⭐ | ~10-15 menit |
| tiny-q5_1 | 31 MB | ~160 MB | ⭐⭐⭐ | ~5-8 menit |

Ubah model di `transcriber.py`:
```python
MODEL_NAME = "small"  # atau "tiny", "large-v3-turbo"
MODEL_QUAL = "q5_1"   # atau "q5_0"
```

## 🔧 Struktur File

```
/opt/voicetranscribe/
├── app.py              # UI Streamlit (tipis)
├── jobs.py             # Antrean + worker + cancel
├── transcriber.py      # whisper wrapper (chunked, resume, cache model)
├── db.py               # SQLite + migrasi skema
├── audio_utils.py      # ffmpeg helper
├── config.py           # path & env
├── deploy/             # unit systemd
└── data/               # transcripts.db, uploads/, models/
```

## 🔄 Alur Kerja

```
Upload file (.m4a, .mp3, dll)
    ↓
✅ Simpan ke DB (status: "uploaded") → langsung muncul di history
    ↓
Klik "Mulai Transkripsi" atau klik dari sidebar
    ↓
Antre → convert ke WAV 16 kHz → transkripsi per-chunk 30 detik
    ↓
Progress bar real-time + preview teks terus update
    ↓
⏹ Stop kapan saja → teks tersimpan → resume nanti
    ↓
✅ Selesai → status "done" → download hasil
```

## 📋 Persyaratan

- **OS:** Linux / macOS / Windows
- **Python:** 3.10+
- **RAM:** Minimal 2 GB (recommended 4 GB untuk large model)
- **Storage:** ~600 MB (model + code)
- **Ekstra:** ffmpeg (untuk konversi audio)

## 🛡️ Privasi

Semua transkripsi berjalan **100% di VPS/server kamu sendiri**. Tidak ada data yang dikirim ke pihak ketiga. Model whisper.cpp berjalan lokal dengan inference CPU-only.

## 📄 License

MIT — bebas pakai, ubah, dan distribusikan.

---

<div align="center">
  Built with ❤️ using <a href="https://github.com/ggerganov/whisper.cpp">whisper.cpp</a> & <a href="https://streamlit.io">Streamlit</a>
</div>
