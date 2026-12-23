# Restore Manifest Check

Which hosts have a recent restic snapshot but no recorded restore test? Compare your expected hosts with snapshot dates and SHA-256 file checks. Get a Markdown report for a drill review or JSON for CI.

## Install

Install from [PyPI](https://pypi.org/project/restore-manifest-check/) in a Python 3.9+ virtual environment on Linux or macOS.

```bash
python3 -m pip install restore-manifest-check
restore-manifest-check --help
restore-drill-report --help
```

To try the installed drill command without a checkout or credentials, run this example in a temporary directory. A recent backup with no restore evidence returns exit 1 and one `missing_restore` finding.

```bash
(
  set -e
  cd "$(mktemp -d)"
  echo '[{"system":"docs","snapshot_days":2,"restore_days":7}]' > systems.json
  echo '[{"hostname":"docs","time":"2026-04-09T06:00:00Z"}]' > snapshots.json
  restore-drill-report systems.json snapshots.json --as-of 2026-04-10 --format summary
)
```

## Try the sample offline

The sample uses synthetic files and needs no restic installation or backup credentials. [Download the source ZIP](https://github.com/prateek121/restore-manifest-check/archive/refs/heads/main.zip) or clone this repository, then run from its root.

```sh
python3 drill_report.py examples/drill/systems.json examples/drill/snapshots.json examples/drill/billing-check.json --as-of 2026-04-10
```

**Exit 1 is expected.** The snapshot for `docs` is current, but its restore check is missing. The third host, `directory`, has neither record.

### Backup drill report for 2026-04-10

| System | Latest snapshot (UTC) | Latest restore check (UTC) | Findings |
| --- | --- | --- | --- |
| `billing` | 2026-04-09 | 2026-04-07 | Healthy |
| `docs` | 2026-04-09 | Missing | missing restore |
| `directory` | Missing | Missing | missing snapshot, missing restore |

[Use your own restic export](#review-a-backup-drill) · [Check a specific backup job](#track-a-specific-backup-job-on-a-shared-host)

Use `--format summary` for a counts-only CI report. The sample has one healthy system, two missing restore checks and one missing snapshot. A system can have more than one finding. For a separate check of snapshot freshness, see the [Backup Age Check example](https://github.com/prateek121/backup-age-check/tree/main/examples/drill).

## GitHub Actions

Save this as `.github/workflows/restore-manifest-check.yml`. Replace the example paths with files from your checkout.

```yaml
name: Verify restored files against a SHA-256 manifest
on: workflow_dispatch
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
        with:
          persist-credentials: false
      - uses: prateek121/restore-manifest-check@v1.1.0
        id: review
        with:
          root: "examples/restored"
          manifest: "examples/inventory.json"
      - name: Read report
        env:
          REPORT: ${{ steps.review.outputs.report }}
        run: python3 -m json.tool "$REPORT" > /dev/null
```

The action runs locally on the runner. Read `steps.review.outputs.report` in a later step in the same job for the JSON file path. Status `0` means clean and `1` means findings. Findings fail the step by default. Set `fail_on_findings: "false"` to continue and inspect `steps.review.outputs.status`. Invalid inputs still fail.

## Verify restored files

During a restore drill, verify that the files you expected survived byte-for-byte. Supply a trusted SHA-256 inventory made before the restore and a local directory. Requires Python 3.9+ on Linux or macOS.

    python3 tool.py examples/restored examples/inventory.json

For a file named `hello.txt` containing exactly the three bytes `abc`, the inventory is:

    [{"path":"hello.txt","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}]

The JSON report lists missing, unreadable, unsafe or changed paths. Exit codes are 0 for a match, 1 for reported file issues and 2 for input errors. File reads reject symlinks, directory traversal and special files. Only listed file contents are checked. This does not authenticate the manifest, discover extra files, verify permissions, or establish application recoverability. Use a trusted, quiescent restore directory.

Run the tests with `python3 -m unittest -v`.

## Review a backup drill

Keep an inventory of expected hostnames, even for hosts with no backup evidence. Each system has a maximum snapshot age and a maximum restore-check age in UTC calendar days. Capture a snapshot inventory from your configured repository with `restic snapshots --json > snapshots.json`. After a restore, record the hostname and completion time alongside the manifest check:

    python3 tool.py ./restored inventory.json --system billing > billing-check.json

Use the saved JSON files to prepare a report offline. This three-system example includes a healthy system, a freshly backed-up system with no recorded restore drill, and a host with no evidence:

    python3 drill_report.py examples/drill/systems.json examples/drill/snapshots.json examples/drill/*-check.json --as-of 2026-04-10

The default Markdown report can go directly into a drill record. Add `--format json` for timestamps, ages and machine-readable flags. Unusual hostname characters are percent-encoded in the Markdown table.

Use the system names and age limits in `examples/drill/systems.json` as a template. Pass zero or more individual restore result files. The report compares each system's latest snapshot and latest dated check against its limits. Exit 0 means all expected systems satisfied both checks, 1 means at least one flag (expected for the example), and 2 means input errors. Missing evidence, stale snapshots, stale checks and failed checks produce separate flags. A successful check at the age limit is current. Records after the reference UTC date and records for other hostnames are excluded. Hostnames must match exactly.

A saved check attests only to the listed files tested at that time. The operator supplies the hostname. Evidence is unsigned and a check is not bound to a particular snapshot ID. Preserve these files with your drill records. If only an older undated check is available, run the verifier again with `--system` to capture fresh evidence.

### Track a specific backup job on a shared host

A daily log backup and a weekly database backup can share a hostname. To measure freshness for the database job, add an optional field to its system policy:

```json
{"system":"billing","snapshot_days":2,"restore_days":30,"required_snapshot_paths":["/srv/db","/etc/billing"]}
```

The report selects the latest snapshot listing every specified root together. Additional roots are allowed. Matching uses the exact strings from the restic snapshot export. A snapshot without path metadata cannot satisfy this policy. If no snapshot qualifies, the report flags `missing_snapshot`. Existing hostname-only policies continue to consider every snapshot on the host.

These paths describe the roots recorded by restic. A matching root alone cannot establish file coverage, account for exclusions, or link a restore drill to that snapshot. Restore evidence is still tracked by hostname. For a one-off investigation, restic also supports filtering the snapshot listing by host and path. [Restic snapshot filters](https://restic.readthedocs.io/en/stable/045_working_with_repos.html)

### Identify the manifest used in a drill

A dated check (`restore-manifest-check ./restored inventory.json --system billing`) includes `manifest_sha256`, the digest of the exact inventory file bytes. Two successful checks on one host can cover different files. To require a specific inventory, add `required_manifest_sha256` to the system policy. Replace the example digest below with the SHA-256 of an independently trusted manifest. Reformatting the inventory changes its digest.

```json
{"system":"billing","snapshot_days":2,"restore_days":30,"required_manifest_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
```

The report uses the latest check matching both the host and digest. A newer check of another inventory cannot make an older drill current. If the only checks have a different digest or no digest, the report flags `missing_restore` and `unmatched_manifest`. A malformed digest is an input error. Policies without the new field keep matching by hostname. This comparison cannot authenticate a saved report or prove which snapshot was restored.
