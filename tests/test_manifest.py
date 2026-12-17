import hashlib
import os
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class ManifestIsCurrent(unittest.TestCase):
    def test_sha256sums_matches_every_file(self):
        try:
            raw = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                          cwd=ROOT)
        except Exception:
            self.skipTest("git is not available")
        expected = {}
        for name in raw.decode("utf-8").split("\0"):
            path = os.path.join(ROOT, name)
            if name and name != "SHA256SUMS.txt" and os.path.isfile(path):
                with open(path, "rb") as fh:
                    expected[name] = hashlib.sha256(fh.read()).hexdigest()
        listed = {}
        with open(os.path.join(ROOT, "SHA256SUMS.txt"), encoding="ascii") as fh:
            for line in fh:
                digest, _, name = line.rstrip("\n").partition("  ")
                if name:
                    listed[name] = digest
        self.assertEqual(listed, expected, "SHA256SUMS.txt is stale: run  python tools/make_manifest.py")


if __name__ == "__main__":
    unittest.main()
