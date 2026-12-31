<div align="center">
  <h1>🎤 VoiceTranscribe</h1>
  <p><strong>Upload rekaman → transkrip bertimestamp, via model di Replicate</strong></p>
</div>

---

## ✨ Fitur

- Upload audio/video (mp3, m4a, wav, ogg, flac, aac, opus, wma, mp4, webm), tersimpan langsung di history.
- Transkripsi di **Replicate** (default `victor-upmeet/whisperx`, large-v3): cepat, timestamp per segmen, pemisah pembicara opsional.
- Antrean + beberapa job paralel; tombol Batalkan benar-benar membatalkan prediction di Replicate (berhenti ditagih).
- History + cari + ganti nama + download .txt + salin cepat.
- Login **Google OAuth** dibatasi `@zero-one-group.com` (akun per orang, role admin/member (akun kantor baru otomatis Member; admin dari `VT_ADMIN_EMAILS`), history per pengguna; admin kelola user di menu 👥 Pengguna). Tanpa Google = fallback password; **API key disimpan terenkripsi (AES-256-GCM) di DB**, diatur dari menu ⚙️ Pengaturan — tidak ada key di kode/.env/browser.
- Biaya: dibayar per pemakaian di akun Replicate kamu (sekitar sen per rapat; cek halaman model).

## 🚀 Quick Start

```bash
git clone https://github.com/inurdiansyah/voicetranscribe.git /opt/voicetranscribe
cd /opt/voicetranscribe
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env       # isi VT_PASSWORD dan VT_SECRET_KEY
set -a; . ./.env; set +a
venv/bin/streamlit run app.py           # http://127.0.0.1:8502
```

Login Google: buat OAuth Client (Web) di Google Cloud Console, redirect URI `https://<domain>/oauth2callback`, salin `.streamlit/secrets.toml.example` ke `.streamlit/secrets.toml` dan isi. Admin pertama dari `VT_ADMIN_EMAILS`.

Buka app → **⚙️ Pengaturan** → tempel Replicate API token (replicate.com/account/api-tokens) → Simpan.
`ffmpeg` dipakai dari sistem; kalau tidak ada, otomatis pakai `imageio-ffmpeg`.

Service systemd: `deploy/voicetranscribe.service`. Domain: Cloudflare Tunnel → `http://localhost:8502`.

## ⚙️ Konfigurasi (env)

| Variabel | Default | Keterangan |
|---|---|---|
| `VT_ALLOWED_DOMAIN` | `zero-one-group.com` | Domain email yang boleh masuk |
| `VT_ADMIN_EMAILS` | kosong | Admin awal (pisah koma) |
| `VT_PASSWORD` | kosong | Fallback bila Google belum dikonfigurasi |
| `VT_SECRET_KEY` | kosong | Master key enkripsi API key di DB |
| `VT_DATA_DIR` | `./data` | DB & upload |
| `VT_REPLICATE_MODEL` | `victor-upmeet/whisperx` | Bisa diubah dari Pengaturan |
| `VT_LANGUAGE` | `id` | `id` / `en` / `auto` |
| `VT_WORKERS` | `3` | Job paralel |

## 🧱 Arsitektur

- `jobs.py` worker + antrean, `replicate_client.py` (upload → prediction → poll → cancel), `transcriber.py` (kompres audio mono 16 kHz mp3 lalu kirim).
- State permanen di SQLite (status, hasil, error); refresh browser tidak memutus job.
- UI Streamlit tipis; thread tidak menyentuh `st.session_state`.

## 🛡️ Privasi

Audio **dikirim ke Replicate** untuk diproses (file di Replicate Files API kedaluwarsa dalam 24 jam). Jangan upload rekaman yang tidak boleh keluar dari server.

## 📄 License

MIT
