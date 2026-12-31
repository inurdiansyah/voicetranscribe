import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("VT_DATA_DIR", tempfile.mkdtemp())
os.environ["VT_ADMIN_EMAILS"] = "boss@zero-one-group.com, evil@gmail.com"
import config, db, auth  # noqa: E402


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = (config.DB_PATH, config.ADMIN_EMAILS)
        config.DB_PATH = os.path.join(tempfile.mkdtemp(), "auth.db")
        config.ADMIN_EMAILS = ["boss@zero-one-group.com", "evil@gmail.com"]
        db.init_db(); auth.seed_admins()
        db.add_user("andi@zero-one-group.com")
        db.add_user("off@zero-one-group.com"); db.update_user("off@zero-one-group.com", status="disabled")

    @classmethod
    def tearDownClass(cls):
        config.DB_PATH, config.ADMIN_EMAILS = cls._old

    def test_seed_only_company_domain(self):
        self.assertEqual(db.get_user("boss@zero-one-group.com")["role"], "admin")
        self.assertIsNone(db.get_user("evil@gmail.com"))

    def test_evaluate(self):
        ev = auth.evaluate
        self.assertEqual(ev("andi@zero-one-group.com", True)[0], "ok")
        self.assertEqual(ev("ANDI@Zero-One-Group.com", True)[0], "ok")
        self.assertEqual(ev("andi@zero-one-group.com", False)[0], "unverified")
        self.assertEqual(ev("andi@zero-one-group.com", None)[0], "unverified")
        self.assertEqual(ev("budi@gmail.com", True)[0], "domain")
        self.assertEqual(ev("x@zero-one-group.com.evil.com", True)[0], "domain")
        self.assertEqual(ev("a@evil.com@zero-one-group.com", True)[0], "domain")
        self.assertEqual(ev("rina@zero-one-group.com", True)[0], "not_invited")
        self.assertEqual(ev("off@zero-one-group.com", True)[0], "not_invited")

    def test_history_scope(self):
        a = db.insert_uploaded("a", "a.mp3", "/x", 1, owner_email="andi@zero-one-group.com")
        b = db.insert_uploaded("b", "b.mp3", "/x", 1, owner_email="boss@zero-one-group.com")
        mine = {r["id"] for r in db.search_transcripts(owner_email="andi@zero-one-group.com")}
        self.assertEqual(mine, {a})
        self.assertTrue({a, b} <= {r["id"] for r in db.search_transcripts()})

    def test_last_admin_count(self):
        self.assertEqual(db.count_active_admins(), 1)

    def test_google_configured(self):
        self.assertFalse(auth.google_configured({}))
        self.assertTrue(auth.google_configured({"auth": {"client_id": "1", "client_secret": "2", "cookie_secret": "3", "redirect_uri": "4"}}))


if __name__ == "__main__":
    unittest.main()
