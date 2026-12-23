"""Compare expected backup systems with saved snapshot and restore evidence."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def timestamp(value):
    """Read restic's RFC 3339 timestamps, including nanosecond fractions."""
    pattern = r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
    match = re.fullmatch(pattern, value) if isinstance(value, str) else None
    if not match:
        raise ValueError("expected a timestamp with a timezone")
    whole, fraction, offset = match.groups()
    micros = ((fraction or "") + "000000")[:6]
    return datetime.fromisoformat(whole + "." + micros + offset.replace("Z", "+00:00")).astimezone(timezone.utc)


def path_list(value):
    return isinstance(value, list) and all(isinstance(p, str) and p.strip() for p in value)


def manifest_id(value):
    if not isinstance(value, str) or not re.fullmatch("[a-fA-F0-9]{64}", value):
        raise ValueError("expected a 64-character SHA-256 manifest digest")
    return value.lower()


def latest(records, expected, name_field, time_field, as_of):
    if not isinstance(records, list):
        raise ValueError("expected an array of evidence records")
    selected = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get(name_field), str):
            raise ValueError("invalid system name in evidence")
        name = record[name_field]
        if name not in expected:
            continue
        when = timestamp(record.get(time_field))
        if when.date() > as_of:
            continue
        if name_field == "hostname" and "required_snapshot_paths" in expected[name]:
            paths = record.get("paths", [])
            if not path_list(paths):
                raise ValueError("invalid snapshot paths for " + name)
            if not set(expected[name]["required_snapshot_paths"]).issubset(paths):
                continue
        if name not in selected or when > selected[name][0]:
            selected[name] = (when, record)
        elif when == selected[name][0] and time_field == "checked_at" and record != selected[name][1]:
            raise ValueError("conflicting restore results at the same time for " + name)
    return selected


def build_report(systems, snapshots, checks, as_of):
    if not isinstance(systems, list) or not systems:
        raise ValueError("expected at least one system")
    policies = {}
    for system in systems:
        if not isinstance(system, dict):
            raise ValueError("expected a system policy object")
        name = system.get("system")
        if not isinstance(name, str) or not name.strip() or name in policies:
            raise ValueError("each expected system needs a unique name")
        for key in ("snapshot_days", "restore_days"):
            if type(system.get(key)) is not int or system[key] < 0:
                raise ValueError(f"{key} must be a nonnegative integer")
        if "required_snapshot_paths" in system:
            required = system["required_snapshot_paths"]
            if not path_list(required) or not required or len(set(required)) != len(required):
                raise ValueError("required_snapshot_paths must contain distinct nonempty path strings")
        if "required_manifest_sha256" in system:
            manifest_id(system["required_manifest_sha256"])
        policies[name] = system
    for check in checks:
        if not isinstance(check, dict) or not isinstance(check.get("issues"), list):
            raise ValueError("invalid saved restore check: expected an issues array")
    backups = latest(snapshots, policies, "hostname", "time", as_of)
    # A restore of another inventory on the same host must not refresh a drill.
    eligible = []
    unmatched = set()
    for check in checks:
        name = check.get("system")
        if not isinstance(name, str):
            raise ValueError("invalid system name in restore evidence")
        required = policies.get(name, {}).get("required_manifest_sha256")
        if required and timestamp(check.get("checked_at")).date() <= as_of:
            matches = ("manifest_sha256" in check and
                       manifest_id(check["manifest_sha256"]) == required.lower())
            if not matches:
                unmatched.add(name)
                continue
        eligible.append(check)
    restores = latest(eligible, policies, "system", "checked_at", as_of)
    rows = []
    for name, policy in policies.items():
        row = {"system": name, "flags": []}
        if "required_snapshot_paths" in policy:
            row["required_snapshot_paths"] = policy["required_snapshot_paths"]
        if "required_manifest_sha256" in policy:
            row["required_manifest_sha256"] = policy["required_manifest_sha256"].lower()
        for label, evidence, limit in (
            ("snapshot", backups, policy["snapshot_days"]),
            ("restore", restores, policy["restore_days"]),
        ):
            row[label + "_at"] = None
            row[label + "_age_days"] = None
            if name not in evidence:
                row["flags"].append("missing_" + label)
                if label == "restore" and name in unmatched:
                    row["flags"].append("unmatched_manifest")
                continue
            when, record = evidence[name]
            age = (as_of - when.date()).days
            row[label + "_at"] = when.isoformat()
            row[label + "_age_days"] = age
            if age > limit:
                row["flags"].append("stale_" + label)
            if label == "restore" and record["issues"]:
                row["flags"].append("failed_restore")
        rows.append(row)
    return {"as_of": as_of.isoformat(), "systems": rows}


def summary(report):
    counts = {}
    rows = report["systems"]
    for row in rows:
        for flag in row["flags"]:
            counts[flag] = counts.get(flag, 0) + 1
    return {"as_of": report["as_of"], "systems": len(rows),
            "healthy": sum(not row["flags"] for row in rows), "findings": counts}


def markdown(report):
    lines = [
        "## Backup drill report for " + report["as_of"],
        "",
        "| System | Latest snapshot (UTC) | Latest restore check (UTC) | Findings |",
        "| --- | --- | --- | --- |",
    ]
    for row in report["systems"]:
        # Percent encoding keeps arbitrary names inside one inert Markdown code span.
        name = quote(row["system"], safe="", errors="surrogatepass")
        if "required_snapshot_paths" in row:
            paths = ", ".join("`" + quote(p, safe="/", errors="surrogatepass") + "`"
                              for p in row["required_snapshot_paths"])
            name_cell = f"`{name}` ({paths})"
        else:
            name_cell = f"`{name}`"
        snapshot = (row["snapshot_at"] or "Missing")[:10]
        restore = (row["restore_at"] or "Missing")[:10]
        flags = ", ".join(flag.replace("_", " ") for flag in row["flags"]) or "Healthy"
        lines.append(f"| {name_cell} | {snapshot} | {restore} | {flags} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("systems", type=Path)
    parser.add_argument("snapshots", type=Path)
    parser.add_argument("checks", type=Path, nargs="*", help="one saved restore report per file")
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--format", choices=("markdown", "json", "summary"), default="markdown",
                        help="Use summary for JSON counts without names, paths or digests")
    args = parser.parse_args()
    try:
        report = build_report(read_json(args.systems), read_json(args.snapshots),
                              [read_json(path) for path in args.checks], args.as_of)
    except (OSError, ValueError, OverflowError) as exc:
        print("Invalid input" if args.format == "summary" else f"Invalid input: {exc}", file=sys.stderr)
        return 2
    if args.format == "summary":
        print(json.dumps(summary(report)))
    else:
        print(json.dumps(report, indent=2) if args.format == "json" else markdown(report))
    return int(any(row["flags"] for row in report["systems"]))


if __name__ == "__main__":
    sys.exit(main())
