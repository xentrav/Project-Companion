"""File verification and security checks used by the app's Security page (same rules as Verify.bat)."""
import hashlib
import os
import subprocess

SKIP_TOP = {"python", "models", ".git"}
SKIP_FILES = {"SHA256SUMS.txt", "install-verification.txt", "config.json"}
RULE_NAME = "Project Companion block outbound (python.exe)"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest(root):
    """Compare every file in SHA256SUMS.txt with the real file. Returns a result dict."""
    result = {"ok": False, "count": 0, "bad": [], "extra": [], "manifest_hash": None, "error": None}
    manifest = os.path.join(root, "SHA256SUMS.txt")
    if not os.path.isfile(manifest):
        result["error"] = "SHA256SUMS.txt was not found, so the files cannot be verified."
        return result
    known = set()
    with open(manifest, encoding="ascii", errors="replace") as fh:
        for line in fh:
            digest, _, name = line.rstrip("\r\n").partition("  ")
            if len(digest) != 64 or not name:
                continue
            result["count"] += 1
            known.add(name.lower())
            path = os.path.join(root, *name.split("/"))
            if not os.path.isfile(path):
                result["bad"].append(f"MISSING   {name}")
            elif sha256_file(path) != digest.lower():
                result["bad"].append(f"MODIFIED  {name}")
    for folder, dirs, files in os.walk(root):
        rel_dir = os.path.relpath(folder, root).replace("\\", "/")
        top = rel_dir.split("/")[0]
        if top in SKIP_TOP:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if name in SKIP_FILES or name.endswith(".pyc") or rel.lower() in known:
                continue
            result["extra"].append(f"EXTRA     {rel}")
    result["manifest_hash"] = sha256_file(manifest)
    result["ok"] = result["count"] > 0 and not result["bad"]
    if result["count"] == 0:
        result["error"] = "The manifest is empty."
    return result


def firewall_rule_active():
    """True/False if the Windows Firewall block rule exists; None where it cannot be checked."""
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE_NAME}"],
            capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return out.returncode == 0
    except Exception:
        return None
