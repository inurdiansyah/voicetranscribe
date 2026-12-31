"""Jalankan: python -m unittest discover tests  (tanpa model/ffmpeg)."""
import os
import sqlite3
import sys
import tempfile
import unittest

_tmp = tempfile.mkdtemp()
os.environ["VT_DATA_DIR"] = _tmp
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import db  # noqa: E402


class DbTest(unittest.TestCase):
    def test_migrate_old_schema_then_run_cycle(self):
        c = sqlite3.connect(config.DB_PATH)  # skema lama: tanpa run_token/last_chunk/error
        c.execute("CREATE TABLE transcripts (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL DEFAULT 'Untitled', "
                  "filename TEXT, file_path TEXT, duration_s REAL, model TEXT, text TEXT NOT NULL DEFAULT '', "
                  "status TEXT NOT NULL DEFAULT 'done', created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')))")
        c.execute("INSERT INTO transcripts(name,text) VALUES('lama','x')")
        c.commit(); c.close()
        db.init_db(); db.init_db()  # idempoten
        tid = db.insert_uploaded("n", "f.wav", "/x.wav", 10)
        db.start_run(tid, "tok")                      # dulu: 'no such column run_token'
        db.save_partial(tid, "halo", 1, "tok")
        db.save_partial(tid, "TIMPA", 9, "lain")      # token beda tidak boleh menimpa
        self.assertEqual(db.get_transcript(tid)["text"], "halo")
        db.reset_interrupted()
        self.assertEqual(db.get_transcript(tid)["status"], "uploaded")
        self.assertEqual(db.get_transcript(tid)["last_chunk"], 1)   # resume tetap punya progres
        db.start_run(tid, "t2", restart=True)
        self.assertEqual((db.get_transcript(tid)["text"], db.get_transcript(tid)["last_chunk"]), ("", 0))


if __name__ == "__main__":
    unittest.main()
