import hashlib
from pathlib import Path
import tempfile
import unittest

from tool import verify


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.digest = hashlib.sha256(b"sample").hexdigest()
        (self.root / "ok").write_bytes(b"sample")

    def check(self, path):
        return verify(self.root, [{"path": path, "sha256": self.digest}])

    def test_good_then_modified(self):
        self.assertEqual(self.check("ok"), [])
        (self.root / "ok").write_bytes(b"changed")
        self.assertEqual(self.check("ok")[0]["error"], "digest mismatch")

    def test_missing_and_escape(self):
        for name in ("absent", "../ok", "/ok"):
            with self.subTest(name=name):
                self.assertTrue(self.check(name))

    def test_symlinks(self):
        (self.root / "link").symlink_to("ok")
        (self.root / "dirlink").symlink_to(self.root)
        for name in ("link", "dirlink/ok"):
            self.assertTrue(self.check(name))

    def test_duplicates(self):
        row = {"path": "ok", "sha256": self.digest}
        with self.assertRaises(ValueError):
            verify(self.root, [row, row])
