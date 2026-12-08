import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ManifestIdentityTests(unittest.TestCase):
    def test_reports_identify_the_exact_manifest_used(self):
        tool = Path(__file__).with_name("tool.py").resolve()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "inventory.json"
            identities = set()
            for filename in ("logs", "database"):
                (root / filename).write_bytes(b"sample")
                data = json.dumps([{"path": filename, "sha256": hashlib.sha256(b"sample").hexdigest()}])
                manifest.write_bytes((data + "\r\n").encode())
                run = subprocess.run([sys.executable, str(tool), directory, str(manifest), "--system", "app"],
                                     check=True, capture_output=True)
                report = json.loads(run.stdout)
                self.assertEqual(report["issues"], [])
                self.assertEqual(report["manifest_sha256"], hashlib.sha256(manifest.read_bytes()).hexdigest())
                identities.add(report["manifest_sha256"])
            self.assertEqual(len(identities), 2)
