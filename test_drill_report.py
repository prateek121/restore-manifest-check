from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import unittest

from drill_report import build_report, markdown


class BackupDrillTests(unittest.TestCase):
    def setUp(self):
        self.systems = [{"system": "svc", "snapshot_days": 2, "restore_days": 7}]
        self.day = date(2026, 4, 10)

    def row(self, snapshots, checks):
        return build_report(self.systems, snapshots, checks, self.day)["systems"][0]

    def test_empty_evidence(self):
        self.assertEqual(self.row([], [])["flags"], ["missing_snapshot", "missing_restore"])

    def test_latest_and_boundary(self):
        snaps = [{"hostname": "svc", "time": "2026-03-01T00:00:00Z"},
                 {"hostname": "svc", "time": "2026-04-07T22:30:00.129000017-02:00"}]
        checks = [{"system": "svc", "checked_at": "2026-04-03T10:00:00Z", "issues": []},
                  {"system": "svc", "checked_at": "2026-04-02T10:00:00Z", "issues": ["failed"]}]
        self.assertEqual(self.row(snaps, checks)["flags"], [])

    def test_stale_failed_and_future(self):
        checks = [{"system": "svc", "checked_at": "2026-04-01T10:00:00Z", "issues": ["failed"]},
                  {"system": "svc", "checked_at": "2026-05-01T10:00:00Z", "issues": []}]
        snaps = [{"hostname": "svc", "time": "2026-03-01T00:00:00Z"}]
        self.assertEqual(self.row(snaps, checks)["flags"], ["stale_snapshot", "stale_restore", "failed_restore"])

    def test_old_report_without_system_is_rejected(self):
        with self.assertRaises(ValueError):
            self.row([], [{"issues": []}])

    def test_dated_verifier_output(self):
        cwd = Path(__file__).parent
        run = subprocess.run([sys.executable, "tool.py", "examples/restored", "examples/inventory.json",
                              "--system", "svc"], cwd=cwd, capture_output=True, check=True)
        record = json.loads(run.stdout)
        self.assertEqual((record["system"], record["issues"]), ("svc", []))
        self.assertIn("checked_at", record)

    def test_demo(self):
        cwd = Path(__file__).parent
        data = cwd / "examples" / "drill"
        cmd = [sys.executable, str(cwd / "drill_report.py"), str(data / "systems.json"),
                              str(data / "snapshots.json"), *sorted(data.glob("*-check.json")),
                              "--as-of", "2026-04-10"]
        human = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(human.returncode, 1)
        self.assertIn("| `docs` | 2026-04-09 | Missing | missing restore |", human.stdout)
        run = subprocess.run(cmd + ["--format", "json"], capture_output=True)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual([r["flags"] for r in json.loads(run.stdout)["systems"]],
                         [[], ["missing_restore"], ["missing_snapshot", "missing_restore"]])

    def test_hostname_cannot_break_table(self):
        self.systems[0]["system"] = "bad|`\n<script>\x1b"
        report = markdown(build_report(self.systems, [], [], self.day))
        self.assertEqual(len(report.splitlines()), 5)
        self.assertIn("bad%7C%60%0A%3Cscript%3E%1B", report)
