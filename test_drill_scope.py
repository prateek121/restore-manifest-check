from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import unittest

from drill_report import build_report, summary


class DrillScopeTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"system": "private-host", "snapshot_days": 1, "restore_days": 7,
                       "required_manifest_sha256": "A" * 64}
        self.snapshot = {"hostname": "private-host", "time": "2026-04-10T00:00:00Z"}
        self.check = {"system": "private-host", "checked_at": "2026-04-09T00:00:00Z",
                      "manifest_sha256": "a" * 64, "issues": []}

    def report(self, *checks):
        return build_report([self.policy], [self.snapshot], list(checks), date(2026, 4, 10))

    def test_match_and_wrong_scope(self):
        self.assertEqual(summary(self.report(self.check))["healthy"], 1)
        for digest in ({}, {"manifest_sha256": "b" * 64}):
            check = dict(self.check)
            del check["manifest_sha256"]
            check.update(digest)
            result = summary(self.report(check))
            self.assertEqual(result["findings"], {"missing_restore": 1, "unmatched_manifest": 1})
            self.assertNotIn("private-host", json.dumps(result))
            self.assertNotIn("a" * 64, json.dumps(result))

    def test_another_inventory_cannot_hide_stale_failed_evidence(self):
        old = dict(self.check, checked_at="2026-03-01T00:00:00Z", issues=["failed"])
        other = dict(self.check, manifest_sha256="b" * 64)
        for records in ((old, other), (other, old)):
            flags = self.report(*records)["systems"][0]["flags"]
            self.assertEqual(flags, ["stale_restore", "failed_restore"])

    def test_future_report_does_not_count(self):
        record = dict(self.check, checked_at="2026-04-11T00:00:00Z", manifest_sha256="b" * 64)
        self.assertEqual(summary(self.report(record))["findings"], {"missing_restore": 1})

    def test_invalid_digests_fail(self):
        for value in ("0" * 63, "x" * 64, None, True):
            with self.assertRaises(ValueError):
                self.report(dict(self.check, manifest_sha256=value))
            with self.assertRaises(ValueError):
                build_report([dict(self.policy, required_manifest_sha256=value)], [], [], date.today())

    def test_summary_error_omits_input_path(self):
        script = Path(__file__).with_name("drill_report.py")
        run = subprocess.run([sys.executable, script, "private-host", "missing", "--format", "summary"],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stderr, "Invalid input\n")
        self.assertFalse(run.stdout)
