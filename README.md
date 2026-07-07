<div align="center">
  <img src="https://raw.githubusercontent.com/inurdiansyah/voicetranscribe/main/assets/icon.png" width="80" alt="VoiceTranscribe Logo"/>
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
git clone https://github.com/inurdiansyah/voicetranscribe.git
cd voicetranscribe
pip install streamlit pywhispercpp
```

### 2. Download Model

```bash
python3 -c "
from pywhispercpp.model import Model
m = Model('large-v3-turbo-q5_0', n_threads=2)
print('Model ready!')
"
```

### 3. Jalankan

```bash
streamlit run app.py --server.port 8502 --server.headless true
```

Buka `http://localhost:8502` di browser.

### 4. (Opsional) Systemd Service

```ini
# /etc/systemd/system/voicetranscribe.service
[Unit]
Description=VoiceTranscribe
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/voicetranscribe
ExecStart=/usr/local/bin/streamlit run app.py --server.port 8502 --server.headless true --server.address 127.0.0.1
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now voicetranscribe
```

## 🖥️ Screenshots

<div align="center">
  <img src="https://raw.githubusercontent.com/inurdiansyah/voicetranscribe/main/assets/screenshot-upload.png" width="600" alt="Upload view"/>
  <br><br>
  <img src="https://raw.githubusercontent.com/inurdiansyah/voicetranscribe/main/assets/screenshot-result.png" width="600" alt="Result view"/>
</div>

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
├── app.py              # Streamlit UI
├── transcriber.py      # Whisper wrapper (chunked + resume)
├── db.py               # SQLite CRUD
├── audio_utils.py      # FFmpeg conversion
├── job_tracker.py      # File-based progress tracker
├── data/
│   ├── transcripts.db  # SQLite database
│   └── models/         # GGML model files
└── uploads/            # Temporary upload files
```

## 🔄 Alur Kerja

```
Upload file (.m4a, .mp3, dll)
    ↓
✅ Simpan ke DB (status: "uploaded") → langsung muncul di history
    ↓
Klik "Mulai Transkripsi" atau klik dari sidebar
    ↓
Convert ke WAV (background) + transkripsi per-chunk 30 detik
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
