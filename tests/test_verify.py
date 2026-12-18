import hashlib
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import verify  # noqa: E402


def make_release(d, files):
    lines = []
    for name, data in files.items():
        path = os.path.join(d, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    with open(os.path.join(d, "SHA256SUMS.txt"), "w", encoding="ascii") as fh:
        fh.write("\n".join(lines) + "\n")


class VerifyManifest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        make_release(self.d, {"main.py": b"print(1)", "tools/a.py": b"x = 1"})

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_clean_release_passes(self):
        r = verify.verify_manifest(self.d)
        self.assertTrue(r["ok"])
        self.assertEqual((r["count"], r["bad"], r["extra"]), (2, [], []))
        self.assertEqual(len(r["manifest_hash"]), 64)

    def test_modified_missing_and_extra_files_are_reported(self):
        with open(os.path.join(self.d, "main.py"), "ab") as fh:
            fh.write(b"# tampered")
        os.remove(os.path.join(self.d, "tools", "a.py"))
        with open(os.path.join(self.d, "evil.py"), "w") as fh:
            fh.write("x")
        r = verify.verify_manifest(self.d)
        self.assertFalse(r["ok"])
        self.assertIn("MODIFIED  main.py", r["bad"])
        self.assertIn("MISSING   tools/a.py", r["bad"])
        self.assertIn("EXTRA     evil.py", r["extra"])

    def test_private_python_models_and_generated_files_are_ignored(self):
        os.makedirs(os.path.join(self.d, "python"))
        os.makedirs(os.path.join(self.d, "models", "m"))
        for name in ("python/python.exe", "models/m/x.bin", "config.json", "install-verification.txt", "__pycache__/a.pyc"):
            path = os.path.join(self.d, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write("x")
        self.assertEqual(verify.verify_manifest(self.d)["extra"], [])

    def test_missing_manifest(self):
        os.remove(os.path.join(self.d, "SHA256SUMS.txt"))
        r = verify.verify_manifest(self.d)
        self.assertFalse(r["ok"])
        self.assertIn("not found", r["error"])

    def test_empty_manifest(self):
        with open(os.path.join(self.d, "SHA256SUMS.txt"), "w"):
            pass
        self.assertFalse(verify.verify_manifest(self.d)["ok"])

    def test_the_real_release_verifies(self):
        r = verify.verify_manifest(ROOT)
        self.assertTrue(r["ok"], r["bad"])

    def test_firewall_check_is_safe_off_windows(self):
        if os.name != "nt":
            self.assertIsNone(verify.firewall_rule_active())


if __name__ == "__main__":
    unittest.main()
