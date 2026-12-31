"""Rekaman live: token, penerimaan potongan, transkripsi bertahap, penggabungan, transkripsi akhir."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import fake_replicate  # noqa: E402

SRV, BASE = fake_replicate.start()
os.environ.setdefault("VT_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("VT_SECRET_KEY", "kunci-tes-rahasia")

import audio_utils, config, db, live, settings  # noqa: E402

ME, OTHER = "a@zero-one-group.com", "b@zero-one-group.com"


def wait(pred, t=40):
    end = time.time() + t
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.2)
    return False


def tone(path, sec=2):
    subprocess.run([audio_utils.ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={sec}", path], check=True)
    with open(path, "rb") as f:
        return f.read()


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = (config.DB_PATH, config.UPLOAD_DIR, config.LIVE_DIR, config.REPLICATE_API_BASE, config.SECRET_KEY, config.LIVE_IDLE_S)
        cls.tmp = tempfile.mkdtemp()
        config.DB_PATH = os.path.join(cls.tmp, "t.db")
        config.UPLOAD_DIR = os.path.join(cls.tmp, "up"); config.LIVE_DIR = os.path.join(cls.tmp, "live")
        os.makedirs(config.UPLOAD_DIR); os.makedirs(config.LIVE_DIR)
        config.REPLICATE_API_BASE = BASE; config.SECRET_KEY = "kunci-tes-rahasia"
        db.init_db()
        settings.put("replicate_token", fake_replicate.STATE["token"])
        cls.wav = tone(os.path.join(cls.tmp, "tone.wav"))
        live.start()

    @classmethod
    def tearDownClass(cls):
        (config.DB_PATH, config.UPLOAD_DIR, config.LIVE_DIR, config.REPLICATE_API_BASE, config.SECRET_KEY, config.LIVE_IDLE_S) = cls._saved
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _send(self, sid, n=3, durs=(20, 20, 5), email=ME):
        for i in range(n):
            code, msg = live.store_chunk(email, sid, i, durs[i], self.wav, "audio/wav")
            self.assertEqual(code, 200, msg)

    # ── token ──
    def test_token(self):
        t = live.make_token(ME)
        self.assertEqual(live.verify_token(t), ME)
        self.assertIsNone(live.verify_token(t[:-2] + "00"))                  # tanda tangan salah
        self.assertIsNone(live.verify_token(live.make_token(ME, ttl=-5)))    # kedaluwarsa
        self.assertIsNone(live.verify_token("sampah"))
        self.assertIsNone(live.verify_token(""))
        p, sig = t.split(".")
        self.assertIsNone(live.verify_token(live.make_token(OTHER).split(".")[0] + "." + sig))  # payload ditukar

    # ── penerimaan ──
    def test_store_rules(self):
        self.assertEqual(live.store_chunk(ME, "../x", 0, 1, self.wav, "audio/wav")[0], 400)
        self.assertEqual(live.store_chunk(ME, "abcdefgh-1", -1, 1, self.wav, "audio/wav")[0], 400)
        self.assertEqual(live.store_chunk(ME, "abcdefgh-1", 0, 1, b"x", "audio/wav")[0], 400)
        self.assertEqual(live.store_chunk(ME, "ownersid-1", 0, 1, self.wav, "audio/wav")[0], 200)
        self.assertEqual(live.store_chunk(OTHER, "ownersid-1", 1, 1, self.wav, "audio/wav")[0], 403)
        self.assertIsNone(live.status_view(OTHER, "ownersid-1"))
        self.assertEqual(live.store_chunk(ME, "ownersid-1", 0, 1, self.wav, "audio/wav")[0], 200)   # kirim ulang: idempoten
        self.assertEqual(len(db.live_chunks("ownersid-1")), 1)

    # ── alur penuh ──
    def test_full_flow_with_final_pass(self):
        sid = "flow-final-1"
        self._send(sid)
        self.assertTrue(wait(lambda: live.status_view(ME, sid)["done"] == 3))
        v = live.status_view(ME, sid)
        self.assertIn("[00:00:00] Selamat pagi semuanya.", v["text"])
        self.assertIn("[00:00:20] Selamat pagi semuanya.", v["text"])        # offset potongan ke-2 = 20 dtk
        self.assertIn("[00:00:40] Selamat pagi semuanya.", v["text"])        # potongan ke-3 = 40 dtk
        self.assertIn("[00:01:45] Kita mulai rapat.", v["text"])  # 40 + 65,5
        self.assertEqual(live.stop_session(ME, sid, 3, True)[0], 200)
        self.assertTrue(wait(lambda: (db.live_get_session(sid) or {}).get("status") == "done"))
        tid = db.live_get_session(sid)["transcript_id"]
        # transkripsi akhir masuk antrean biasa dan menggantikan teks live
        self.assertTrue(wait(lambda: db.get_transcript(tid)["status"] == "done"))
        r = db.get_transcript(tid)
        self.assertEqual(r["owner_email"], ME)
        self.assertFalse(r["model"].startswith("live:"))
        self.assertTrue(os.path.exists(r["file_path"]))
        self.assertGreater(audio_utils.get_audio_duration(r["file_path"]), 5)    # 3 x 2 dtk digabung
        self.assertFalse(os.path.exists(os.path.join(config.LIVE_DIR, sid)))     # potongan sementara dibersihkan
        self.assertEqual(live.store_chunk(ME, sid, 3, 1, self.wav, "audio/wav")[0], 409)   # sesi tertutup

    def test_full_flow_without_final_pass(self):
        sid = "flow-nofinal-1"
        self._send(sid, 2, (20, 20))
        live.stop_session(ME, sid, 2, False)
        self.assertTrue(wait(lambda: (db.live_get_session(sid) or {}).get("status") == "done"))
        r = db.get_transcript(db.live_get_session(sid)["transcript_id"])
        self.assertEqual(r["status"], "done")
        self.assertTrue(r["model"].startswith("live:"))
        self.assertIn("[00:00:20]", r["text"])

    def test_client_vanishes_auto_close(self):
        sid = "flow-idle-1"
        self._send(sid, 2, (20, 20))
        self.assertTrue(wait(lambda: live.status_view(ME, sid)["done"] == 2))
        live.manage_once(now=time.time() + config.LIVE_IDLE_S + 5)           # tanpa Stop dari klien
        self.assertEqual(db.live_get_session(sid)["status"], "done")
        self.assertTrue(db.live_get_session(sid)["transcript_id"])

    def test_missing_chunk_waits_then_gives_up(self):
        sid = "flow-gap-1"
        self._send(sid, 1, (20,))
        live.stop_session(ME, sid, 3, False)                                  # klien bilang 3, baru 1 yang tiba
        self.assertTrue(wait(lambda: live.status_view(ME, sid)["done"] == 1))
        live.manage_once(now=time.time() + 5)
        self.assertEqual(db.live_get_session(sid)["status"], "stopping")      # masih menunggu potongan susulan
        live.manage_once(now=time.time() + 120)
        self.assertEqual(db.live_get_session(sid)["status"], "done")          # menyerah setelah 60 dtk

    def test_rate_limit_429_is_retried(self):
        sid = "flow-429-1"
        fake_replicate.STATE["throttle"] = 2
        self._send(sid, 1, (20,))
        self.assertTrue(wait(lambda: live.status_view(ME, sid)["done"] == 1, 60))
        self.assertEqual(live.status_view(ME, sid)["failed"], 0)

    def test_no_token_keeps_audio(self):
        sid = "flow-notoken-1"
        settings.put("replicate_token", "")
        try:
            self._send(sid, 1, (20,))
            self.assertTrue(wait(lambda: live.status_view(ME, sid)["failed"] == 1))
            self.assertIn("belum diisi", live.status_view(ME, sid)["error"])
            live.stop_session(ME, sid, 1, True)
            self.assertTrue(wait(lambda: (db.live_get_session(sid) or {}).get("status") == "done"))
            r = db.get_transcript(db.live_get_session(sid)["transcript_id"])
            self.assertEqual(r["status"], "done")                              # audio tersimpan walau tanpa teks
            self.assertTrue(os.path.exists(r["file_path"]))
        finally:
            settings.put("replicate_token", fake_replicate.STATE["token"])

    def test_empty_stop(self):
        self.assertEqual(live.stop_session(ME, "flow-empty-1", 0, True)[0], 200)
        self.assertEqual(db.live_get_session("flow-empty-1")["status"], "failed")


if __name__ == "__main__":
    unittest.main()
