"""Endpoint HTTP rekaman live: autentikasi & kepemilikan (tanpa Streamlit)."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
os.environ.setdefault("VT_DATA_DIR", tempfile.mkdtemp())

import config, db, live, live_api  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

ME, OTHER = "a@zero-one-group.com", "b@zero-one-group.com"
AUDIO = b"RIFF" + b"\x00" * 600


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = (config.DB_PATH, config.UPLOAD_DIR, config.LIVE_DIR, config.SECRET_KEY, live.start)
        cls.tmp = tempfile.mkdtemp()
        config.DB_PATH = os.path.join(cls.tmp, "t.db")
        config.UPLOAD_DIR = os.path.join(cls.tmp, "up"); config.LIVE_DIR = os.path.join(cls.tmp, "live")
        os.makedirs(config.UPLOAD_DIR); os.makedirs(config.LIVE_DIR)
        config.SECRET_KEY = "kunci-tes-rahasia"
        db.init_db()
        db.add_user(ME); db.add_user(OTHER)
        db.update_user(OTHER, status="disabled")
        live.start = lambda: None            # tes ini hanya soal HTTP: jangan nyalakan worker
        cls.c = TestClient(Starlette(routes=live_api.routes()))

    @classmethod
    def tearDownClass(cls):
        config.DB_PATH, config.UPLOAD_DIR, config.LIVE_DIR, config.SECRET_KEY, live.start = cls._saved

    def h(self, email=ME, ct="audio/webm"):
        return {"Authorization": "Bearer " + live.make_token(email), "Content-Type": ct}

    def test_recorder_page_served(self):
        r = self.c.get("/live-api/recorder")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Mulai merekam", r.text)
        self.assertEqual(r.headers["cache-control"], "no-store")

    def test_requires_valid_token(self):
        self.assertEqual(self.c.post("/live-api/chunk?sid=abcdefgh1&seq=0", content=AUDIO).status_code, 401)
        bad = {"Authorization": "Bearer abc.def"}
        self.assertEqual(self.c.post("/live-api/chunk?sid=abcdefgh1&seq=0", content=AUDIO, headers=bad).status_code, 401)
        self.assertEqual(self.c.get("/live-api/status?sid=abcdefgh1", headers=bad).status_code, 401)
        self.assertEqual(self.c.post("/live-api/stop", json={"sid": "abcdefgh1"}, headers=bad).status_code, 401)

    def test_disabled_user_rejected(self):
        r = self.c.post("/live-api/chunk?sid=disabled-sid-1&seq=0", content=AUDIO, headers=self.h(OTHER))
        self.assertEqual(r.status_code, 401)

    def test_chunk_status_ownership(self):
        r = self.c.post("/live-api/chunk?sid=owned-sid-1&seq=0&dur=20.1", content=AUDIO, headers=self.h())
        self.assertEqual((r.status_code, r.json()["ok"]), (200, True))
        s = self.c.get("/live-api/status?sid=owned-sid-1", headers=self.h()).json()
        self.assertEqual((s["status"], s["total"]), ("recording", 1))
        db.update_user(OTHER, status="active")
        try:
            self.assertEqual(self.c.get("/live-api/status?sid=owned-sid-1", headers=self.h(OTHER)).status_code, 403)
            self.assertEqual(self.c.post("/live-api/chunk?sid=owned-sid-1&seq=1", content=AUDIO, headers=self.h(OTHER)).status_code, 403)
            self.assertEqual(self.c.post("/live-api/stop", json={"sid": "owned-sid-1", "total": 1}, headers=self.h(OTHER)).status_code, 403)
        finally:
            db.update_user(OTHER, status="disabled")
        self.assertEqual(self.c.post("/live-api/stop", json={"sid": "owned-sid-1", "total": 1}, headers=self.h()).status_code, 200)
        self.assertEqual(db.live_get_session("owned-sid-1")["status"], "stopping")

    def test_bad_input(self):
        h = self.h()
        self.assertEqual(self.c.post("/live-api/chunk?sid=abcdefgh1&seq=zzz", content=AUDIO, headers=h).status_code, 400)
        self.assertEqual(self.c.post("/live-api/chunk?sid=bad/../sid&seq=0", content=AUDIO, headers=h).status_code, 400)
        self.assertEqual(self.c.post("/live-api/chunk?sid=abcdefgh1&seq=0", content=b"", headers=h).status_code, 400)
        self.assertEqual(self.c.post("/live-api/stop", content=b"{bukan json", headers=h).status_code, 400)
        self.assertEqual(self.c.get("/live-api/status?sid=tidak-ada-1", headers=h).json()["status"], "none")


if __name__ == "__main__":
    unittest.main()
