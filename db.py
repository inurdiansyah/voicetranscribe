"""
SQLite CRUD for VoiceTranscribe history.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "transcripts.db")


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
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
            created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Migrate old DBs
    for col, coltype in [("status", "TEXT NOT NULL DEFAULT 'done'"),
                         ("file_path", "TEXT")]:
        try:
            conn.execute(f"ALTER TABLE transcripts ADD COLUMN {col} {coltype}")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


def insert_uploaded(name, filename, file_path, duration_s):
    """Save immediately when file is uploaded (before transcribe starts). Returns id."""
    conn = get_conn()
    conn.execute(
        "INSERT INTO transcripts (name, filename, file_path, duration_s, text, status) VALUES (?, ?, ?, ?, '', 'uploaded')",
        (name, filename, file_path, duration_s),
    )
    conn.commit()
    row_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return row_id


def set_processing(tid, token):
    """Change status from 'uploaded' to 'processing' when transcribe starts."""
    conn = get_conn()
    conn.execute(
        "UPDATE transcripts SET status = 'processing', run_token = ? WHERE id = ?",
        (token, tid),
    )
    conn.commit()
    conn.close()


def finish_transcript(tid, text, token):
    """Update with completed transcription text. Only if token matches."""
    conn = get_conn()
    r = conn.execute("SELECT run_token FROM transcripts WHERE id=?", (tid,)).fetchone()
    if r and r["run_token"] == token:
        conn.execute(
            "UPDATE transcripts SET text = ?, status = 'done' WHERE id = ?",
            (text, tid),
        )
        conn.commit()
    conn.close()


def save_partial(tid, text, chunk_idx, token):
    """Save partial transcription progress. Only if token matches."""
    conn = get_conn()
    r = conn.execute("SELECT run_token FROM transcripts WHERE id=?", (tid,)).fetchone()
    if r and r["run_token"] == token:
        conn.execute(
            "UPDATE transcripts SET text = ?, last_chunk = ? WHERE id = ?",
            (text, chunk_idx, tid),
        )
        conn.commit()
    conn.close()


def search_transcripts(query="", limit=100, offset=0):
    conn = get_conn()
    if query:
        rows = conn.execute(
            "SELECT * FROM transcripts WHERE name LIKE ? OR text LIKE ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (f"%{query}%", f"%{query}%", limit, offset),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transcripts ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_transcript(tid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM transcripts WHERE id = ?", (tid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_name(tid, name):
    conn = get_conn()
    conn.execute("UPDATE transcripts SET name = ? WHERE id = ?", (name, tid))
    conn.commit()
    conn.close()


def delete_transcript(tid):
    conn = get_conn()
    conn.execute("DELETE FROM transcripts WHERE id = ?", (tid,))
    conn.commit()
    conn.close()
