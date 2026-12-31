"""Alur penuh dengan server Replicate palsu: python -m unittest discover tests"""
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import fake_replicate  # noqa: E402

SRV, BASE = fake_replicate.start()
_tmp = tempfile.mkdtemp()
os.environ.update(VT_DATA_DIR=_tmp, VT_REPLICATE_API_BASE=BASE, VT_SECRET_KEY="kunci-tes-rahasia")

import config, db, jobs, replicate_client, secrets_store, settings  # noqa: E402
import audio_utils  # noqa: E402

# config bisa sudah di-import modul tes lain: set eksplisit
config.REPLICATE_API_BASE = BASE
config.SECRET_KEY = "kunci-tes-rahasia"
os.makedirs(config.UPLOAD_DIR, exist_ok=True)


def wait(pred, t=20):
    end = time.time() + t
    while time.time() < end:
        if pred(): return True
        time.sleep(0.1)
    return False


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def _job(self):
        p = os.path.join(config.UPLOAD_DIR, os.urandom(3).hex() + ".wav")
        shutil.copy(os.environ.get("VT_TEST_WAV", "/tmp/vtest/jfk.wav"), p)
        return db.insert_uploaded("t", "t.wav", p, audio_utils.get_audio_duration(p))

    def test_1_token_encrypted_in_db(self):
        settings.put("replicate_token", fake_replicate.STATE["token"])
        raw = db.get_setting("replicate_token")
        self.assertNotIn(fake_replicate.STATE["token"], raw)
        self.assertEqual(settings.replicate_token(), fake_replicate.STATE["token"])
        self.assertEqual(replicate_client.verify(settings.replicate_token()), "tester")
        config.SECRET_KEY = "lain"
        with self.assertRaises(secrets_store.SecretError): settings.get("replicate_token")
        self.assertIsNone(settings.replicate_token())            # key salah -> tidak crash
        config.SECRET_KEY = "kunci-tes-rahasia"

    def test_2_success(self):
        tid = self._job(); self.assertTrue(jobs.enqueue(tid))
        self.assertTrue(wait(lambda: db.get_transcript(tid)["status"] == "done"))
        r = db.get_transcript(tid)
        self.assertEqual(r["text"], "[00:00:00] Selamat pagi semuanya.\n[00:01:05] SPEAKER_01: Kita mulai rapat.")
        self.assertEqual(fake_replicate.STATE["last_input"]["input"]["language"], "id")
        self.assertEqual(fake_replicate.STATE["last_input"]["version"], "v123")

    def test_3_cancel_calls_replicate(self):
        fake_replicate.STATE["slow"] = 30
        tid = self._job(); jobs.enqueue(tid)
        self.assertTrue(wait(lambda: (jobs.info(tid) or {}).get("stage") in ("queued", "running") and fake_replicate.STATE["preds"]))
        time.sleep(0.5); n = len(fake_replicate.STATE["preds"]); jobs.cancel(tid)
        self.assertTrue(wait(lambda: db.get_transcript(tid)["status"] == "uploaded"))
        self.assertTrue(fake_replicate.STATE["cancelled"])
        self.assertFalse(db.get_transcript(tid)["error"])
        fake_replicate.STATE["slow"] = 0

    def test_4_bad_token_and_missing_token(self):
        settings.put("replicate_token", "salah")
        tid = self._job(); jobs.enqueue(tid)
        self.assertTrue(wait(lambda: db.get_transcript(tid)["status"] == "uploaded" and db.get_transcript(tid)["error"]))
        self.assertIn("tidak valid", db.get_transcript(tid)["error"])
        settings.put("replicate_token", "")
        tid = self._job(); jobs.enqueue(tid)
        self.assertTrue(wait(lambda: db.get_transcript(tid)["error"]))
        self.assertIn("belum diisi", db.get_transcript(tid)["error"])

    def test_5_parallel(self):
        settings.put("replicate_token", fake_replicate.STATE["token"])
        ids = [self._job() for _ in range(3)]
        for i in ids: jobs.enqueue(i)
        self.assertTrue(wait(lambda: all(db.get_transcript(i)["status"] == "done" for i in ids), 30))


if __name__ == "__main__":
    unittest.main()
