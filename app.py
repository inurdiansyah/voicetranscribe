"""
VoiceTranscribe — UI Streamlit (tipis).
Semua pekerjaan berat ada di jobs.py (worker thread), state permanen di SQLite.
UI hanya membaca DB + jobs.info(); st.session_state hanya untuk pilihan tampilan.
"""
import hmac
import os
import time
import uuid

import streamlit as st

import auth
import config
import db
import jobs
import replicate_client
import secrets_store
import settings
from audio_utils import SUPPORTED_INPUT, get_audio_duration

st.set_page_config(page_title="VoiceTranscribe", page_icon="🎤", layout="wide")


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

LOGIN_CSS = """
<style>
.vt-hero{max-width:460px;margin:8vh auto 0;text-align:center}
.vt-hero h1{font-size:2rem;margin-bottom:.2rem}
.vt-hero p{opacity:.75}
.vt-note{max-width:460px;margin:1.2rem auto 0;text-align:center;font-size:.85rem;opacity:.65}
.vt-steps{max-width:460px;margin:1.2rem auto;text-align:left;opacity:.85}
div[data-testid="stButton"] button[kind="primary"]{background:#fff;color:#1f1f1f;border:1px solid #dadce0;font-weight:600}
div[data-testid="stButton"] button[kind="primary"]:hover{background:#f6f9fe;border-color:#d2e3fc;color:#1f1f1f}
</style>
"""


def login_page(problem=None, email=None):
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    st.markdown('<div class="vt-hero"><h1>🎤 VoiceTranscribe</h1>'
                '<p>Rekaman rapat jadi teks, tanpa ribet.</p></div>', unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        if problem == "domain":
            st.error(f"**{email}** bukan akun @{config.ALLOWED_DOMAIN}. Masuk dengan akun kantor.")
        elif problem == "not_invited":
            st.warning(f"**{email}** belum terdaftar. Minta admin menambahkan akun Anda.")
        elif problem == "unverified":
            st.error("Email Google belum terverifikasi.")
        if problem:
            if st.button("Coba akun lain", use_container_width=True):
                st.logout()
        else:
            st.button("Masuk dengan Google", type="primary", use_container_width=True, on_click=st.login)
        st.markdown(f'<div class="vt-note">Hanya akun @{config.ALLOWED_DOMAIN}. '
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
    ME = {"email": _u["email"], "name": st.user.get("name") or _u["email"], "role": _u["role"]}
else:
    # Fallback (Google belum dikonfigurasi): password bersama; semua pengguna = admin.
    if config.APP_PASSWORD and not st.session_state.get("auth_ok"):
        st.title("🎤 VoiceTranscribe")
        pw = st.text_input("Password", type="password")
        if st.button("Masuk", type="primary"):
            if hmac.compare_digest(pw.encode(), config.APP_PASSWORD.encode()):
                st.session_state.auth_ok = True
                st.rerun()
            else:
                st.error("Password salah")
        st.stop()
    ME = {"email": "local", "name": "Lokal", "role": "admin"}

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
    st.title("📜 History")
    q = st.text_input("Cari", placeholder="Cari transkrip…", label_visibility="collapsed")
    if st.button("✚ Baru", use_container_width=True, type="primary"):
        ss.page = "main"
        ss.selected = None
        ss.uploader_key += 1
        st.rerun()
    for rec in db.search_transcripts(query=q, limit=100, owner_email=SCOPE):
        c1, c2 = st.columns([5, 1])
        label = f"{ICON.get(rec['status'], '')} {rec['name'][:30]}{'…' if len(rec['name']) > 30 else ''}"
        if c1.button(label, key=f"h{rec['id']}", use_container_width=True):
            ss.page = "main"
            ss.selected = rec["id"]
            st.rerun()
        if c2.button("🗑️", key=f"d{rec['id']}", help="Hapus"):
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
    st.divider()
    if GOOGLE:
        st.caption(f"👤 {ME['name']}  \n{ME['email']} · **{'Admin' if IS_ADMIN else 'Member'}**")
    if IS_ADMIN:
        if st.button("⚙️ Pengaturan", use_container_width=True):
            ss.page = "settings"
            st.rerun()
        if GOOGLE and st.button("👥 Pengguna", use_container_width=True):
            ss.page = "users"
            st.rerun()
    if GOOGLE and st.button("Keluar", use_container_width=True):
        st.logout()

st.title("🎤 VoiceTranscribe")
st.caption(f"Speech-to-text · {settings.model()} di Replicate")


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
    key = f"uploader_{ss.uploader_key}"
    f = st.file_uploader("Pilih file audio / video", key=key,
                         type=sorted(e.lstrip(".") for e in SUPPORTED_INPUT))
    if not f:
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


def show_record(tid):
    rec = db.get_transcript(tid)
    if not can_access(rec):
        ss.selected = None
        st.info("Transkrip tidak ditemukan.")
        return
    st.subheader(rec["name"])
    st.caption(f"**File:** {rec['filename']} · **Durasi:** {fmt_dur(rec['duration_s'])} · "
               f"**Dibuat:** {rec['created_at']}" + (f" · **Model:** {rec['model']}" if rec["model"] else ""))

    status = rec["status"]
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
        st.markdown("**Hasil Transkripsi**")
        st.text_area("hasil", rec["text"], height=350, label_visibility="collapsed")
        with st.expander("📋 Salin cepat (tombol copy di pojok kanan atas)"):
            st.code(rec["text"], language=None, wrap_lines=True)


def show_users():
    st.subheader("👥 Pengguna")
    st.caption(f"Hanya akun @{config.ALLOWED_DOMAIN} yang bisa masuk, dan harus terdaftar di sini.")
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
        c1.markdown(f"**{u['name'] or u['email']}**  \n{u['email']}" + (f"  \n_login terakhir {u['last_login']}_" if u["last_login"] else ""))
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
    st.subheader("⚙️ Pengaturan")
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
    hf_set = settings.has("hf_token")
    hf = st.text_input("Hugging Face token (opsional — aktifkan pemisahan pembicara)", type="password",
                       placeholder="terisi — kosongkan untuk tidak mengubah" if hf_set else "hf_…")
    if st.button("💾 Simpan pengaturan"):
        settings.put("replicate_model", model)
        settings.put("language", lang)
        if hf.strip():
            settings.put("hf_token", hf)
        st.success("Tersimpan.")
    if hf_set and st.button("Hapus HF token"):
        settings.put("hf_token", "")
        st.rerun()
    st.caption("Key tersimpan terenkripsi (AES-256-GCM) di DB; master key = `VT_SECRET_KEY` di server. "
               "Tarif Replicate dibayar per pemakaian di akun kamu.")


if ss.page == "settings" and IS_ADMIN:
    show_settings()
elif ss.page == "users" and IS_ADMIN and GOOGLE:
    show_users()
elif ss.selected is None:
    show_new()
else:
    show_record(ss.selected)

st.divider()
st.caption("VoiceTranscribe · Replicate · SQLite")
