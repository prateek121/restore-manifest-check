"""Run the README quickstart using only the distributed example inputs."""
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ReadmeExampleTest(unittest.TestCase):
    def test_quickstart(self):
        root = Path(__file__).resolve().parent
        command = re.search(r"```sh\n([^\n]+)\n```", (root / "README.md").read_text()).group(1)
        program, *arguments = shlex.split(command)
        self.assertEqual(program, "python3")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for path in root.glob("*.py"):
                shutil.copy(path, dest)
            shutil.copytree(root / "examples", dest / "examples")
            result = subprocess.run([sys.executable, *arguments], cwd=dest, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
