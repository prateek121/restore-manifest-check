"""Verify restored files against a trusted JSON SHA-256 inventory."""
import argparse
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path


def checksum(root_fd, name):
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("paths must contain ordinary relative components")
    parent = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("expected a regular file")
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
            return digest.hexdigest()
    finally:
        os.close(parent)


def verify(root, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty JSON array")
    seen = set()
    issues = []
    root_fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("expected inventory objects")
            name = row.get("path")
            digest = row.get("sha256")
            if not isinstance(name, str) or name in seen or not isinstance(digest, str) or not re.fullmatch("[a-fA-F0-9]{64}", digest):
                raise ValueError("invalid or duplicate inventory entry")
            seen.add(name)
            try:
                if checksum(root_fd, name) != digest.lower():
                    issues.append({"path": name, "error": "digest mismatch"})
            except (ValueError, OSError) as exc:
                issues.append({"path": name, "error": str(exc)})
    finally:
        os.close(root_fd)
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument('--system', help='record this restic hostname and the completion time for drill reporting')
    args = parser.parse_args()
    if args.system is not None and not args.system.strip():
        parser.error('--system needs a nonblank name')
    try:
        manifest_bytes = args.manifest.read_bytes()
        issues = verify(args.root, json.loads(manifest_bytes.decode("utf-8")))
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    result = {"issues": issues}
    if args.system is not None:
        result.update(system=args.system, checked_at=datetime.now(timezone.utc).isoformat(),
                      manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest())
    print(json.dumps(result))
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
