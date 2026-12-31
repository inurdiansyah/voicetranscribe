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
    conn.execute("""
        CREATE TABLE IF NOT EXISTS live_sessions (
            id            TEXT PRIMARY KEY,
            owner_email   TEXT,
            status        TEXT NOT NULL DEFAULT 'recording',   -- recording|stopping|done|failed
            created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            created_ts    REAL NOT NULL,
            last_chunk_ts REAL NOT NULL,
            stop_ts       REAL,
            expected      INTEGER,                              -- jumlah potongan menurut klien saat Stop
            final_pass    INTEGER NOT NULL DEFAULT 1,
            transcript_id INTEGER,
            error         TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS live_chunks (
            session_id TEXT NOT NULL,
            seq        INTEGER NOT NULL,
            path       TEXT NOT NULL,
            dur        REAL NOT NULL DEFAULT 0,
            status     TEXT NOT NULL DEFAULT 'pending',        -- pending|processing|done|failed
            segments   TEXT,                                    -- JSON [{start,text}] relatif ke awal potongan
            attempts   INTEGER NOT NULL DEFAULT 0,
            error      TEXT,
            created_ts REAL NOT NULL,
            PRIMARY KEY (session_id, seq)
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


# ── Rekaman live (potongan audio dari browser, ditranskripsi bertahap) ───────
def live_get_session(sid):
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM live_sessions WHERE id=?", (sid,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def live_create_session(sid, owner_email, now):
    _exec("INSERT OR IGNORE INTO live_sessions(id, owner_email, created_ts, last_chunk_ts) VALUES(?,?,?,?)",
          (sid, owner_email, now, now))


def live_add_chunk(sid, seq, path, dur, now):
    """False bila potongan ini sudah ada (kiriman ulang dari klien)."""
    conn = get_conn()
    try:
        cur = conn.execute("INSERT OR IGNORE INTO live_chunks(session_id, seq, path, dur, created_ts) VALUES(?,?,?,?,?)",
                           (sid, seq, path, dur, now))
        conn.execute("UPDATE live_sessions SET last_chunk_ts=? WHERE id=?", (now, sid))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def live_claim_chunk():
    """Ambil 1 potongan 'pending' (urut waktu & seq) dan tandai 'processing'. None bila kosong."""
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        r = conn.execute("SELECT * FROM live_chunks WHERE status='pending' ORDER BY created_ts, seq LIMIT 1").fetchone()
        if r:
            conn.execute("UPDATE live_chunks SET status='processing', attempts=attempts+1 WHERE session_id=? AND seq=?",
                         (r["session_id"], r["seq"]))
        conn.commit()
        return dict(r) if r else None
    finally:
        conn.close()


def live_finish_chunk(sid, seq, segments_json):
    _exec("UPDATE live_chunks SET status='done', segments=?, error=NULL WHERE session_id=? AND seq=?",
          (segments_json, sid, seq))


def live_fail_chunk(sid, seq, error, retry):
    _exec("UPDATE live_chunks SET status=?, error=? WHERE session_id=? AND seq=?",
          ("pending" if retry else "failed", (error or "")[:300], sid, seq))


def live_chunks(sid):
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM live_chunks WHERE session_id=? ORDER BY seq", (sid,))]
    finally:
        conn.close()


def live_set_session(sid, **kw):
    cols = ", ".join(f"{k}=?" for k in kw)
    _exec(f"UPDATE live_sessions SET {cols} WHERE id=?", (*kw.values(), sid))


def live_open_sessions():
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM live_sessions WHERE status IN ('recording','stopping')")]
    finally:
        conn.close()


def live_latest_done(owner_email, since_ts):
    """Sesi live milik pengguna yang selesai dan menghasilkan transkrip sejak since_ts."""
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM live_sessions WHERE owner_email=? AND status IN ('done','failed') "
                         "AND created_ts>=? ORDER BY created_ts DESC LIMIT 1", (owner_email, since_ts)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def live_reset_interrupted():
    _exec("UPDATE live_chunks SET status='pending' WHERE status='processing'")


def set_text(tid, text, model=None, status=None):
    if status:
        _exec("UPDATE transcripts SET text=?, model=COALESCE(?, model), status=? WHERE id=?", (text, model, status, tid))
    else:
        _exec("UPDATE transcripts SET text=?, model=COALESCE(?, model) WHERE id=?", (text, model, tid))
