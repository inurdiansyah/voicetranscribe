<div align="center">
  <h1>🎤 VoiceTranscribe</h1>
  <p><strong>Upload rekaman → transkrip bertimestamp, via model di Replicate</strong></p>
</div>

---

## ✨ Fitur

- Upload audio/video (mp3, m4a, wav, ogg, flac, aac, opus, wma, mp4, webm), tersimpan langsung di history.
- Transkripsi di **Replicate** (default `victor-upmeet/whisperx`, large-v3): cepat, timestamp per segmen, pemisah pembicara opsional.
- **Rekam live** dari browser (menu 🎙️ Rekam live): audio dipotong tiap ±20 dtk, ditranskripsi bertahap di Replicate sehingga teks muncul sambil bicara; setelah Stop, rekaman digabung, masuk riwayat, dan (opsional) ditranskripsi ulang utuh untuk hasil lebih akurat. Teks live tetap tersimpan bila transkripsi akhir gagal.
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
venv/bin/streamlit run server.py        # http://127.0.0.1:8502  (server.py = Streamlit + endpoint rekam live)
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
| `VT_LIVE_SEGMENT_S` | `20` | Panjang potongan rekaman live (dtk); bisa diubah dari Pengaturan |
| `VT_LIVE_WORKERS` | `2` | Potongan live yang diproses bersamaan |
| `VT_LIVE_IDLE_S` | `120` | Klien live diam selama ini → sesi ditutup & disimpan otomatis |

## 🧱 Arsitektur

- `jobs.py` worker + antrean, `replicate_client.py` (upload → prediction → poll → cancel), `transcriber.py` (kompres audio mono 16 kHz mp3 lalu kirim).
- State permanen di SQLite (status, hasil, error); refresh browser tidak memutus job.
- UI Streamlit tipis; thread tidak menyentuh `st.session_state`.
- Rekam live: `server.py` (`st.App`) memasang `live_api.py` (`/live-api/*`) pada port yang sama; `live_recorder.html` merekam dengan MediaRecorder dan mengirim potongan bertoken HMAC; `live.py` = penyimpanan potongan, worker, penggabungan (ffmpeg), dan transkripsi akhir. Status sesi/potongan ada di tabel `live_sessions` / `live_chunks`, jadi refresh atau restart server tidak menghilangkan potongan yang sudah masuk.
- **Batas Replicate:** akun dengan saldo < US$5 dibatasi 6 prediksi/menit (burst 1). Potongan 20 dtk = 3 prediksi/menit, aman; klien menangani 429 dengan menunggu `Retry-After`. Isi saldo ≥ $5 bila ingin potongan lebih pendek (teks live lebih cepat).
- Keterbatasan rekam live (browser): layar & tab harus tetap terbuka — perekaman saat HP terkunci butuh aplikasi native.

## 🛡️ Privasi

Audio **dikirim ke Replicate** untuk diproses (file di Replicate Files API kedaluwarsa dalam 24 jam). Jangan upload rekaman yang tidak boleh keluar dari server.

## 📄 License

MIT
