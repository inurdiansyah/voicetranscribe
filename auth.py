"""
Autentikasi: Google OIDC (st.login) dibatasi domain, akun per orang di tabel `users`.

Urutan keputusan setelah Google mengembalikan identitas (SEMUA dicek di server, bukan hanya parameter `hd`):
  email_verified harus True -> domain email == VT_ALLOWED_DOMAIN -> email terdaftar & aktif di tabel users.
Admin pertama di-seed dari VT_ADMIN_EMAILS (hanya yang berdomain sama).
"""
import config
import db


def google_configured(secrets) -> bool:
    try:
        a = secrets["auth"]
        return bool(a.get("client_id") and a.get("client_secret") and a.get("cookie_secret") and a.get("redirect_uri"))
    except Exception:  # noqa: BLE001  (tidak ada secrets.toml / tidak ada bagian [auth])
        return False


def seed_admins():
    for e in config.ADMIN_EMAILS:
        if e.endswith("@" + config.ALLOWED_DOMAIN):
            db.add_user(e, role="admin")


def evaluate(email, email_verified):
    """Return (status, user). status: ok | unverified | domain | not_invited | disabled."""
    email = (email or "").strip().lower()
    if not email or email_verified not in (True, "true"):
        return "unverified", None
    if not email.endswith("@" + config.ALLOWED_DOMAIN) or email.count("@") != 1:
        return "domain", None
    u = db.get_user(email)
    if u is None and config.AUTO_MEMBER:
        db.add_user(email, role="member")        # login pertama: otomatis member
        u = db.get_user(email)
    if u is None:
        return "not_invited", None
    if u["status"] != "active":
        return "disabled", u
    return "ok", u
