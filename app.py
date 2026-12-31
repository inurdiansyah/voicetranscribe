"""
VoiceTranscribe — UI Streamlit (tipis).
Semua pekerjaan berat ada di jobs.py (worker thread), state permanen di SQLite.
UI hanya membaca DB + jobs.info(); st.session_state hanya untuk pilihan tampilan.
"""
import hmac
import html
import os
import time
import uuid

import json

import streamlit as st
import streamlit.components.v1 as components

import auth
import config
import db
import jobs
import live
import replicate_client
import secrets_store
import settings
import ui
from audio_utils import SUPPORTED_INPUT, get_audio_duration

st.set_page_config(page_title="Transcriber", page_icon="🎤", layout="wide")
ui.inject()


@st.cache_resource
def _boot():
    """Sekali per proses: siapkan DB & pulihkan job yang terputus (restart/crash)."""
    db.init_db()
    db.reset_interrupted()
    return True


_boot()

# ── Autentikasi ─────────────────────────────────────────────────────────────
GOOGLE = auth.google_configured(st.secrets)
auth.seed_admins()

def login_page(problem=None, email=None):
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        with st.container(key="aside"):
            st.markdown(f"""{ui.brand()}
<h1>Rekaman rapat jadi teks, tanpa ribet.</h1>
<p class="lead">Unggah rekaman, tunggu transkripsi selesai, lalu salin hasilnya ke Claude atau Outline.</p>
<div class="row"><div class="n">1</div><div><b>Unggah rekaman</b><span>mp3, m4a, wav, mp4 hingga 500 MB</span></div></div>
<div class="row"><div class="n">2</div><div><b>Transkripsi otomatis</b><span>WhisperX di Replicate, per segmen dengan timestamp</span></div></div>
<div class="row"><div class="n">3</div><div><b>Salin semua</b><span>Satu klik, siap ditempel ke Claude atau Outline</span></div></div>
<div class="foot">Khusus tim Zero One Group</div>""", unsafe_allow_html=True)
    with right:
        with st.container(key="logincard"):
            st.markdown(f'<div class="vt-mbrand"><div class="vt-logo">{ui.LOGO.format(s=26)}</div></div>'
                        '<h2>Masuk ke Transcriber</h2><p class="sub">Gunakan akun Google kantor Anda.</p>',
                        unsafe_allow_html=True)
            if problem == "domain":
                st.error(f"**Akun ini tidak diizinkan.** {email} bukan akun @{config.ALLOWED_DOMAIN}. "
                         "Pilih akun kantor Anda.")
            elif problem == "not_invited":
                st.warning(f"**Akun belum terdaftar.** {email} belum diundang. Minta admin menambahkan Anda.")
            elif problem == "disabled":
                st.warning(f"**Akun dinonaktifkan.** {email} tidak punya akses saat ini. Hubungi admin.")
            elif problem == "unverified":
                st.error("**Email Google belum terverifikasi.** Verifikasi email Anda di Google lalu coba lagi.")
            if problem:
                if st.button("Coba akun lain", key="google_login", use_container_width=True):
                    st.logout()
            else:
                st.button("Masuk dengan Google", key="google_login", use_container_width=True, on_click=st.login)
            st.markdown(f'<div class="vt-login-note">Hanya akun <code>@{config.ALLOWED_DOMAIN}</code><br><br>'
                        'Audio diproses oleh Replicate (pihak ketiga).</div>', unsafe_allow_html=True)


if GOOGLE:
    if not st.user.is_logged_in:
        login_page()
        st.stop()
    _status, _u = auth.evaluate(st.user.get("email"), st.user.get("email_verified"))
    if _status != "ok":
        login_page(_status, st.user.get("email"))
        st.stop()
    if not st.session_state.get("_login_logged"):
        db.touch_login(_u["email"], st.user.get("name"))
        st.session_state["_login_logged"] = True
    ME = {"email": _u["email"], "name": st.user.get("name") or _u["email"], "role": _u["role"],
          "picture": st.user.get("picture")}
else:
    # Fallback (Google belum dikonfigurasi): password bersama; semua pengguna = admin.
    if config.APP_PASSWORD and not st.session_state.get("auth_ok"):
        ui.topbar("", "", "", show_user=False)
        pw = st.text_input("Password", type="password")
        if st.button("Masuk", type="primary"):
            if hmac.compare_digest(pw.encode(), config.APP_PASSWORD.encode()):
                st.session_state.auth_ok = True
                st.rerun()
            else:
                st.error("Password salah")
        st.stop()
    ME = {"email": "local", "name": "Lokal", "role": "admin", "picture": None}

IS_ADMIN = ME["role"] == "admin"
SCOPE = None if IS_ADMIN else ME["email"]      # filter history: admin lihat semua, member hanya miliknya


def can_access(rec):
    return rec is not None and (IS_ADMIN or rec.get("owner_email") == ME["email"])


ss = st.session_state
ss.setdefault("selected", None)       # id transkrip yang sedang dilihat
ss.setdefault("upload_map", {})       # file_id uploader -> id transkrip (cegah insert dobel tiap rerun)
ss.setdefault("rename_id", None)
ss.setdefault("uploader_key", 0)
ss.setdefault("page", "main")      # "main" | "settings"


def fmt_dur(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def remove_files(path):
    if not path:
        return
    base = os.path.splitext(path)[0]
    for p in (path, base + ".16k.wav"):
        try:
            os.remove(p)
        except OSError:
            pass


ICON = {"uploaded": "📤", "queued": "🕒", "processing": "⏳", "done": "✅"}

# ── Sidebar: history ────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(ui.brand(), unsafe_allow_html=True)
    st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
    if st.button("＋  Transkripsi baru", use_container_width=True, type="primary"):
        ss.page = "main"
        ss.selected = None
        ss.uploader_key += 1
        st.rerun()
    if st.button("🎙️  Rekam live", use_container_width=True):
        ss.page = "live"
        ss.live_t0 = time.time()
        ss.live_token = None
        st.rerun()
    st.markdown(f'<div class="vt-sb-title">Riwayat{"" if IS_ADMIN else " saya"}</div>', unsafe_allow_html=True)
    q = st.text_input("Cari", placeholder="Cari transkrip…", label_visibility="collapsed")
    for rec in db.search_transcripts(query=q, limit=100, owner_email=SCOPE):
        c1, c2 = st.columns([6, 1], gap="small")
        label = f"{ICON.get(rec['status'], '')} {rec['name'][:30]}{'…' if len(rec['name']) > 30 else ''}"
        if c1.button(label, key=f"hist_{'sel_' if ss.selected == rec['id'] and ss.page == 'main' else ''}{rec['id']}", use_container_width=True):
            ss.page = "main"
            ss.selected = rec["id"]
            st.rerun()
        if c2.button("🗑️", key=f"del_{rec['id']}", help="Hapus"):
            jobs.cancel(rec["id"])
            if rec["status"] in ("queued", "processing"):
                st.warning("Job dihentikan; klik hapus sekali lagi setelah berhenti.")
            else:
                remove_files(rec.get("file_path"))
                db.delete_transcript(rec["id"])
                if ss.selected == rec["id"]:
                    ss.selected = None
                st.rerun()

with st.sidebar:
    st.markdown('<div class="vt-sb-title">Akun</div>', unsafe_allow_html=True)
    if IS_ADMIN:
        if st.button("⚙️ Pengaturan", use_container_width=True):
            ss.page = "settings"
            st.rerun()
        if GOOGLE and st.button("👥 Pengguna", use_container_width=True):
            ss.page = "users"
            st.rerun()
    if GOOGLE and st.button("Keluar", use_container_width=True):
        st.logout()

ui.topbar(ME["name"], ME["email"], "Admin" if IS_ADMIN else "Member", ME.get("picture"), show_user=GOOGLE)


# ── Panel progres: refresh otomatis HANYA bagian ini, tiap 3 detik ──────────
@st.fragment(run_every=3)
def job_panel(tid):
    rec = db.get_transcript(tid)
    if not can_access(rec):
        st.info("Transkrip tidak ditemukan.")
        return
    status = rec["status"]
    live = jobs.info(tid)

    if status in ("queued", "processing") and live:
        if live["state"] == "queued":
            st.info(f"🕒 Dalam antrean (urutan {live['position']}).")
        else:
            elapsed = int(time.time() - live["started_at"])
            st.info(f"⏳ {live['message']}  ·  {elapsed // 60}m{elapsed % 60:02d}s")
            st.caption("Boleh tutup halaman ini — proses jalan di server. Estimasi: beberapa menit untuk rapat 1 jam "
                       "(lebih lama jika Replicate cold start).")
        if st.button("⏹ Batalkan", key=f"stop{tid}"):
            jobs.cancel(tid)
            st.rerun()
    else:
        # Job selesai / berhenti / gagal: render ulang penuh (fragment tidak dirender lagi -> polling berhenti)
        st.rerun()


def show_new():
    st.markdown('<div class="vt-hero"><h1>Unggah rekaman rapat</h1>'
                '<p>Seret file ke sini atau pilih dari perangkat. Hasil transkripsi muncul di halaman ini dan tersimpan di riwayat.</p></div>',
                unsafe_allow_html=True)
    key = f"uploader_{ss.uploader_key}"
    f = st.file_uploader("Pilih file audio / video", key=key, label_visibility="collapsed",
                         type=sorted(e.lstrip(".") for e in SUPPORTED_INPUT))
    if not f:
        st.markdown(f"""<div class="vt-steps">
<div class="vt-step"><div class="n">1</div><b>Unggah rekaman</b><span>mp3, m4a, wav, mp4, webm hingga 500 MB</span></div>
<div class="vt-step"><div class="n">2</div><b>Transkripsi otomatis</b><span>{settings.model()} di Replicate, bertimestamp</span></div>
<div class="vt-step"><div class="n">3</div><b>Salin semua</b><span>Satu klik, siap ditempel ke Claude atau Outline</span></div></div>""",
                    unsafe_allow_html=True)
        return
    if f.file_id not in ss.upload_map:
        ext = os.path.splitext(f.name)[1].lower()
        path = os.path.join(config.UPLOAD_DIR, f"{uuid.uuid4().hex}{ext}")
        with st.spinner("Menyimpan file…"):
            with open(path, "wb") as out:
                out.write(f.getbuffer())
        dur = get_audio_duration(path)
        if dur <= 0:
            os.remove(path)
            st.error("File tidak bisa dibaca sebagai audio.")
            return
        tid = db.insert_uploaded(os.path.splitext(f.name)[0][:100], f.name, path, dur,
                                 owner_email=ME["email"] if GOOGLE else None)
        ss.upload_map[f.file_id] = tid
    ss.selected = ss.upload_map[f.file_id]
    ss.uploader_key += 1          # kosongkan uploader; file sudah aman di DB
    st.rerun()


def show_live():
    st.markdown('<div class="vt-hero"><h1>Rekam live</h1>'
                '<p>Bicara langsung dari browser: teks muncul bertahap, lalu seluruh rekaman disimpan ke riwayat.</p></div>',
                unsafe_allow_html=True)
    if not settings.replicate_token():
        st.warning("API key Replicate belum diisi — " + ("buka ⚙️ Pengaturan di sidebar." if IS_ADMIN else "minta admin mengisinya."))
    # Token HARUS stabil antar-rerun: kalau src iframe berubah, iframe dimuat ulang dan rekaman terputus.
    if not ss.get("live_token") or time.time() - ss.get("live_token_ts", 0) > 6 * 3600:
        ss.live_token, ss.live_token_ts = live.make_token(ME["email"]), time.time()
    st.iframe(f"/live-api/recorder?token={ss.live_token}&seg={settings.live_segment()}", height=760)
    live_watch()


@st.fragment(run_every=2)
def live_watch():
    """Setelah Stop & sesi selesai diproses server -> buka halaman hasil. Hanya bagian ini yang polling."""
    row = db.live_latest_done(ME["email"], ss.get("live_t0", time.time()) - 1)
    if not row:
        return
    if row["status"] == "done" and row["transcript_id"]:
        ss.selected, ss.page, ss.live_token = row["transcript_id"], "main", None
        st.rerun()
    elif row["status"] == "failed":
        st.warning(row["error"] or "Rekaman gagal disimpan.")


def show_record(tid):
    rec = db.get_transcript(tid)
    if not can_access(rec):
        ss.selected = None
        st.info("Transkrip tidak ditemukan.")
        return
    status = rec["status"]
    st.markdown(f'<div class="vt-hero"><h1>{html.escape(rec["name"])} &nbsp;{ui.status_pill(status)}</h1></div>',
                unsafe_allow_html=True)
    ui.pills([("File", rec["filename"]), ("Durasi", fmt_dur(rec["duration_s"])), ("Dibuat", rec["created_at"])]
             + ([("Model", rec["model"])] if rec["model"] else []))

    if status in ("queued", "processing") and tid not in jobs.active_ids():
        db.set_status(tid, "uploaded")      # worker tidak ada (crash) -> bisa dilanjutkan
        st.rerun()
    if rec.get("error"):
        st.error(f"Gagal sebelumnya: {rec['error']}")

    if status == "uploaded":
        if rec.get("file_path") and os.path.exists(rec["file_path"]):
            st.audio(rec["file_path"])
            if not settings.replicate_token():
                st.warning("API key Replicate belum diisi — " + ("buka ⚙️ Pengaturan di sidebar." if IS_ADMIN else "minta admin mengisinya."))
            label = "🔁 Coba lagi" if rec.get("error") else "🚀 Mulai Transkripsi"
            if st.button(label, type="primary", use_container_width=True):
                jobs.enqueue(tid)
                st.rerun()
        else:
            st.error("File audio tidak ditemukan di server.")

    if status in ("queued", "processing"):
        job_panel(tid)

    if status != "done" and rec.get("text"):
        st.markdown("##### Hasil live (sementara)")
        st.caption("Dari transkripsi live. Hasil akhir (lebih akurat) akan menggantikannya setelah selesai."
                   if status in ("queued", "processing") else
                   "Dari transkripsi live. Transkripsi akhir belum selesai — hasil live ini tetap tersimpan.")
        copy_button(rec["text"])
        st.text_area("hasil live", rec["text"], height=300, label_visibility="collapsed")

    if status == "done":
        t1, t2, t3 = st.columns(3)
        t1.download_button("⬇️ Download .txt", rec["text"], file_name=f"{rec['name']}.txt",
                           mime="text/plain", use_container_width=True)
        if t2.button("✏️ Ganti nama", use_container_width=True):
            ss.rename_id = tid
            st.rerun()
        if t3.button("🔁 Transkripsi ulang", use_container_width=True):
            jobs.enqueue(tid)
            st.rerun()
        if ss.rename_id == tid:
            new = st.text_input("Nama baru", value=rec["name"])
            if st.button("Simpan"):
                db.update_name(tid, new.strip() or rec["name"])
                ss.rename_id = None
                st.rerun()
        if (rec.get("model") or "").startswith("live:"):
            st.caption("Hasil dari transkripsi live (tanpa transkripsi akhir). Klik «Transkripsi ulang» untuk hasil yang lebih akurat.")
        st.markdown("##### Hasil transkripsi")
        copy_button(rec["text"])
        st.text_area("hasil", rec["text"], height=380, label_visibility="collapsed")


def copy_button(text):
    """Tombol 'Salin semua' (JS clipboard di iframe; fallback execCommand)."""
    payload = json.dumps(text)
    components.html(f"""
<button id="b" style="width:100%;height:44px;border-radius:10px;border:0;cursor:pointer;font:600 14px Inter,system-ui,sans-serif;
 color:#fff;background:linear-gradient(135deg,#6366f1,#8b5cf6);box-shadow:0 6px 18px rgba(99,102,241,.35)">📋 Salin semua</button>
<script>
const t={payload}, b=document.getElementById('b');
b.onclick=async()=>{{
  try{{await navigator.clipboard.writeText(t)}}catch(e){{
    const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();document.execCommand('copy');a.remove()}}
  b.textContent='✅ Tersalin';setTimeout(()=>b.textContent='📋 Salin semua',1800)}};
</script>""", height=52)


def show_users():
    st.markdown('<div class="vt-hero"><h1>Pengguna</h1></div>', unsafe_allow_html=True)
    st.caption(f"Akun @{config.ALLOWED_DOMAIN} otomatis menjadi Member saat login pertama. Di sini admin bisa menaikkan role atau menonaktifkan akses." if config.AUTO_MEMBER else f"Hanya akun @{config.ALLOWED_DOMAIN} yang terdaftar di sini yang bisa masuk.")
    with st.form("add_user", clear_on_submit=True):
        c1, c2, c3 = st.columns([3, 1, 1])
        email = c1.text_input("Email", placeholder=f"nama@{config.ALLOWED_DOMAIN}", label_visibility="collapsed")
        role = c2.selectbox("Role", ["member", "admin"], label_visibility="collapsed")
        if c3.form_submit_button("➕ Tambah", use_container_width=True):
            e = email.strip().lower()
            if not e.endswith("@" + config.ALLOWED_DOMAIN) or e.count("@") != 1:
                st.error(f"Email harus @{config.ALLOWED_DOMAIN}.")
            elif db.get_user(e):
                st.info("Sudah terdaftar.")
            else:
                db.add_user(e, role=role)
                st.rerun()
    for u in db.list_users():
        c1, c2, c3, c4 = st.columns([4, 1.4, 1.4, 2])
        c1.markdown(f'<div style="line-height:1.4"><b>{html.escape(u["name"] or u["email"].split("@")[0])}</b><br>'
                    f'<span style="color:#9aa1b2;font-size:13px">{html.escape(u["email"])}'
                    + (f' · login terakhir {u["last_login"]}' if u["last_login"] else " · belum pernah login")
                    + "</span></div>", unsafe_allow_html=True)
        me = u["email"] == ME["email"]
        new_role = c2.selectbox("role", ["member", "admin"], index=0 if u["role"] == "member" else 1,
                                key=f"r_{u['email']}", label_visibility="collapsed", disabled=me)
        active = u["status"] == "active"
        new_active = c3.toggle("Aktif", value=active, key=f"a_{u['email']}", disabled=me)
        if me:
            c4.caption("(Anda)")
        elif new_role != u["role"] or new_active != active:
            if (u["role"] == "admin" and active and (new_role != "admin" or not new_active)
                    and db.count_active_admins() <= 1):
                c4.error("Minimal 1 admin aktif.")
            elif c4.button("Simpan", key=f"s_{u['email']}"):
                db.update_user(u["email"], role=new_role, status="active" if new_active else "disabled")
                st.rerun()


def show_settings():
    st.markdown('<div class="vt-hero"><h1>Pengaturan</h1></div>', unsafe_allow_html=True)
    if not secrets_store.available():
        st.error("`VT_SECRET_KEY` belum diset di server (.env) — API key tidak bisa disimpan terenkripsi di DB.")
    try:
        cur = settings.replicate_token()
    except secrets_store.SecretError as e:
        cur = None
        st.error(str(e))
    src = "DB (terenkripsi)" if settings.has("replicate_token") else ("env REPLICATE_API_TOKEN" if cur else "")
    st.markdown("**Replicate API token**" + (f" — tersimpan: `{settings.mask(cur)}` ({src})" if cur else " — belum diisi"))
    tok = st.text_input("Token baru", type="password", placeholder="r8_…  (kosongkan = tidak diubah)")
    c1, c2, c3 = st.columns(3)
    if c1.button("💾 Simpan token", type="primary", use_container_width=True, disabled=not secrets_store.available()):
        if tok.strip():
            try:
                user = replicate_client.verify(tok.strip())
            except Exception as e:  # noqa: BLE001
                st.error(f"Token ditolak: {e}")
            else:
                settings.put("replicate_token", tok)
                st.success(f"Tersimpan (akun Replicate: {user}).")
                st.rerun()
        else:
            st.info("Isi token dulu.")
    if c2.button("🧪 Tes token tersimpan", use_container_width=True, disabled=not cur):
        try:
            st.success(f"OK — akun Replicate: {replicate_client.verify(cur)}")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    if c3.button("🗑️ Hapus token", use_container_width=True, disabled=not settings.has("replicate_token")):
        settings.put("replicate_token", "")
        st.rerun()

    st.divider()
    model = st.text_input("Model Replicate", value=settings.model(), help="owner/name atau owner/name:versi")
    langs = {"id": "Indonesia", "en": "English", "auto": "Deteksi otomatis"}
    cur_lang = settings.language() if settings.language() in langs else "auto"
    lang = st.selectbox("Bahasa audio", list(langs), index=list(langs).index(cur_lang), format_func=langs.get)
    seg = st.number_input("Rekaman live: panjang potongan (detik)", min_value=8, max_value=60, value=settings.live_segment(),
                          help="Tiap potongan dikirim ke Replicate sebagai 1 prediksi. Akun Replicate dengan saldo < $5 dibatasi "
                               "6 prediksi/menit: pakai 20 dtk atau lebih. Saldo ≥ $5 boleh 10 dtk (teks lebih cepat muncul).")
    hf_set = settings.has("hf_token")
    hf = st.text_input("Hugging Face token (opsional — aktifkan pemisahan pembicara)", type="password",
                       placeholder="terisi — kosongkan untuk tidak mengubah" if hf_set else "hf_…")
    if st.button("💾 Simpan pengaturan"):
        settings.put("replicate_model", model)
        settings.put("language", lang)
        settings.put("live_segment_s", str(int(seg)))
        if hf.strip():
            settings.put("hf_token", hf)
        st.success("Tersimpan.")
    if hf_set and st.button("Hapus HF token"):
        settings.put("hf_token", "")
        st.rerun()
    st.caption("Key tersimpan terenkripsi (AES-256-GCM) di DB; master key = `VT_SECRET_KEY` di server. "
               "Tarif Replicate dibayar per pemakaian di akun kamu.")


if ss.page == "live":
    show_live()
elif ss.page == "settings" and IS_ADMIN:
    show_settings()
elif ss.page == "users" and IS_ADMIN and GOOGLE:
    show_users()
elif ss.selected is None:
    show_new()
else:
    show_record(ss.selected)

st.markdown('<div style="height:30px"></div><div class="vt-login-note">Transcriber · Replicate · SQLite</div>', unsafe_allow_html=True)
