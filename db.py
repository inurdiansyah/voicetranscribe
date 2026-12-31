"""
SQLite CRUD untuk VoiceTranscribe. Satu-satunya modul yang menyentuh DB.

Status: uploaded -> queued -> processing -> done
        (stop/gagal/restart kembali ke 'uploaded' dengan teks parsial tersimpan)
"""
import sqlite3

import config

# Kolom yang wajib ada; dipakai untuk migrasi DB lama (ALTER TABLE ADD COLUMN)
_COLUMNS = {
    "file_path": "TEXT",
    "status": "TEXT NOT NULL DEFAULT 'done'",
    "run_token": "TEXT",
    "last_chunk": "INTEGER NOT NULL DEFAULT 0",
    "error": "TEXT",
    "owner_email": "TEXT",
}


def get_conn():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transcripts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL DEFAULT 'Untitled',
            filename    TEXT,
            file_path   TEXT,
            duration_s  REAL,
            model       TEXT,
            text        TEXT NOT NULL DEFAULT '',
            status      TEXT NOT NULL DEFAULT 'done',
            run_token   TEXT,
            last_chunk  INTEGER NOT NULL DEFAULT 0,
            error       TEXT,
            created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            email      TEXT PRIMARY KEY,
            name       TEXT,
            role       TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('admin','member')),
            status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            last_login TEXT
        )
    """)
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(transcripts)")}
    for col, coltype in _COLUMNS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE transcripts ADD COLUMN {col} {coltype}")
    conn.commit()
    conn.close()


def _exec(sql, params=()):
    conn = get_conn()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur
    finally:
        conn.close()


def insert_uploaded(name, filename, file_path, duration_s, owner_email=None):
    """Simpan segera setelah upload (sebelum transkripsi). Return id."""
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO transcripts (name, filename, file_path, duration_s, text, status, owner_email) "
            "VALUES (?, ?, ?, ?, '', 'uploaded', ?)",
            (name, filename, file_path, duration_s, owner_email),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def set_status(tid, status, error=None):
    _exec("UPDATE transcripts SET status=?, error=? WHERE id=?", (status, error, tid))


def start_run(tid, token, restart=False):
    """Tandai processing. restart=True membuang progres lama; default melanjutkan."""
    if restart:
        _exec("UPDATE transcripts SET status='processing', run_token=?, last_chunk=0, text='', error=NULL WHERE id=?",
              (token, tid))
    else:
        _exec("UPDATE transcripts SET status='processing', run_token=?, error=NULL WHERE id=?", (token, tid))


def save_partial(tid, text, last_chunk, token):
    """Simpan progres. Hanya jika token masih cocok (run lain tidak menimpa)."""
    _exec("UPDATE transcripts SET text=?, last_chunk=? WHERE id=? AND run_token=?",
          (text, last_chunk, tid, token))


def finish_transcript(tid, text, token, model):
    _exec("UPDATE transcripts SET text=?, model=?, status='done', error=NULL WHERE id=? AND run_token=?",
          (text, model, tid, token))


def reset_interrupted():
    """Job yang tercatat queued/processing tapi tidak punya worker hidup -> 'uploaded' (bisa dilanjutkan)."""
    _exec("UPDATE transcripts SET status='uploaded' WHERE status IN ('queued','processing')")


def search_transcripts(query="", limit=100, offset=0, owner_email=None):
    """owner_email=None -> semua (admin); selain itu hanya milik email tsb (member)."""
    conn = get_conn()
    try:
        where, params = [], []
        if query:
            where.append("(name LIKE ? OR text LIKE ?)")
            params += [f"%{query}%"] * 2
        if owner_email is not None:
            where.append("owner_email = ?")
            params.append(owner_email)
        sql = "SELECT * FROM transcripts" + (" WHERE " + " AND ".join(where) if where else "")
        sql += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
        return [dict(r) for r in conn.execute(sql, params + [limit, offset]).fetchall()]
    finally:
        conn.close()


def get_transcript(tid):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM transcripts WHERE id=?", (tid,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_name(tid, name):
    _exec("UPDATE transcripts SET name=? WHERE id=?", (name, tid))


def delete_transcript(tid):
    _exec("DELETE FROM transcripts WHERE id=?", (tid,))


# ── Settings (nilai rahasia sudah dienkripsi oleh pemanggil) ─────────────────
def get_setting(key, default=None):
    conn = get_conn()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
    finally:
        conn.close()


def set_setting(key, value):
    _exec("INSERT INTO settings(key, value, updated_at) VALUES(?,?,datetime('now','localtime')) "
          "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at", (key, value))


def delete_setting(key):
    _exec("DELETE FROM settings WHERE key=?", (key,))


# ── Users (login Google) ─────────────────────────────────────────────────────
def get_user(email):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_users():
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY role, email").fetchall()]
    finally:
        conn.close()


def add_user(email, role="member", name=None):
    _exec("INSERT OR IGNORE INTO users(email, name, role) VALUES(?,?,?)", (email.lower(), name, role))


def update_user(email, role=None, status=None):
    if role:
        _exec("UPDATE users SET role=? WHERE email=?", (role, email.lower()))
    if status:
        _exec("UPDATE users SET status=? WHERE email=?", (status, email.lower()))


def touch_login(email, name=None):
    _exec("UPDATE users SET last_login=datetime('now','localtime'), name=COALESCE(?, name) WHERE email=?",
          (name, email.lower()))


def count_active_admins():
    conn = get_conn()
    try:
        return conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND status='active'").fetchone()[0]
    finally:
        conn.close()
