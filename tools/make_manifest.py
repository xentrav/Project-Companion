"""Regenerates SHA256SUMS.txt (SHA-256 of every tracked file except itself).
Run from the repo root before every commit:  python tools/make_manifest.py
"""
import hashlib
import os
import subprocess

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = "SHA256SUMS.txt"


def tracked_files():
    names = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                    cwd=ROOT).decode("utf-8").split("\0")
    return sorted(n for n in names if n and n != OUT and os.path.isfile(os.path.join(ROOT, n)))


def main():
    lines = []
    for name in tracked_files():
        with open(os.path.join(ROOT, name), "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        lines.append(f"{digest}  {name}")
    with open(os.path.join(ROOT, OUT), "w", newline="\n", encoding="ascii") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(ROOT, OUT), "rb") as fh:
        print(f"{len(lines)} files listed. {OUT} SHA-256: {hashlib.sha256(fh.read()).hexdigest()}")


if __name__ == "__main__":
    main()
