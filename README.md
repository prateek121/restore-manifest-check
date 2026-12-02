# Restore Manifest Check

During a restore drill, verify that the files you expected survived byte-for-byte. Supply a trusted SHA-256 inventory made before the restore and a local directory. Requires Python 3.9+ on Linux or macOS.

    python3 tool.py examples/restored examples/inventory.json

For a file named `hello.txt` containing exactly the three bytes `abc`, the inventory is:

    [{"path":"hello.txt","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}]

The JSON report lists missing, unreadable, unsafe or changed paths. Exit codes are 0 for a match, 1 for reported file issues and 2 for input errors. File reads reject symlinks, directory traversal and special files. Only listed file contents are checked. This does not authenticate the manifest, discover extra files, verify permissions, or establish application recoverability. Use a trusted, quiescent restore directory.

Run the tests with `python3 -m unittest -v`.
