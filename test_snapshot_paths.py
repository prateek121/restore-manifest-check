from datetime import date
import unittest

from drill_report import build_report, markdown


class SnapshotPathsTests(unittest.TestCase):
    def report(self, required, *snapshots):
        policy = {"system": "app", "snapshot_days": 2, "restore_days": 30}
        if required is not None:
            policy["required_snapshot_paths"] = required
        rows = [dict(hostname="app", time=day + "T10:00:00Z", **fields)
                for day, fields in snapshots]
        checks = [dict(system="app", checked_at="2026-12-05T12:00:00Z", issues=[])]
        return build_report([policy], rows, checks, date(2026, 12, 6))

    def test_unrelated_backup_does_not_refresh_database(self):
        snapshots = [("2026-12-05", {"paths": ["/logs"]}), ("2026-11-20", {"paths": ["/db"]})]
        self.assertEqual(self.report(None, *snapshots)["systems"][0]["flags"], [])
        result = self.report(["/db"], *snapshots)
        row = result["systems"][0]
        self.assertEqual((row["snapshot_age_days"], row["flags"]), (16, ["stale_snapshot"]))
        self.assertIn("`/db`", markdown(result))

    def test_all_roots_must_appear_in_a_single_snapshot(self):
        roots = ["/db", "/config"]
        partial = [("2026-12-05", {"paths": [r]}) for r in roots]
        self.assertEqual(self.report(roots, *partial)["systems"][0]["flags"], ["missing_snapshot"])
        full = ("2026-12-05", {"paths": roots + ["/logs"]})
        self.assertEqual(self.report(roots, *partial, full)["systems"][0]["flags"], [])

    def test_absent_metadata_and_inexact_paths(self):
        for fields in ({}, {"paths": ["/database"]}, {"paths": ["/"]}):
            self.assertEqual(self.report(["/data"], ("2026-12-05", fields))["systems"][0]["flags"],
                             ["missing_snapshot"])

    def test_invalid_path_data(self):
        for required in ([], [""], "/db", ["/db", "/db"]):
            with self.assertRaises(ValueError):
                self.report(required)
        with self.assertRaises(ValueError):
            self.report(["/db"], ("2026-12-05", {"paths": "/db"}))
