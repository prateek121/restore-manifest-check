# Contributor guide

The restic backup drill report shows which hosts have a recent snapshot and which have a verified restore. Status 1 flags the two hosts missing evidence.

Run `python3 -m unittest discover -v` from the repository root. The README’s first command exercises the public CLI with synthetic data and exits 1. Preserve the documented exit codes and output formats when changing the CLI. Use synthetic fixtures in tests.
