"""Verify exact native source kit and independent history tests in relocation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

from package_history_study import MEMBERS, package_bytes

def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, timeout=120)

def verify(destination):
    first = package_bytes()
    if first != package_bytes():
        raise RuntimeError("Archive is not reproducible")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive_path = root / "study.tar.gz"
        archive_path.write_bytes(first)
        work = root / "relocated"
        work.mkdir()
        with tarfile.open(archive_path, "r:gz") as archive:
            members = archive.getmembers()
            expected = set(MEMBERS) | {"source-manifest.json"}
            if [m.name for m in members] != sorted(expected):
                raise RuntimeError("Unexpected archive member ordering")
            for member in members:
                if not member.isfile() or (member.mode, member.uid, member.gid, member.mtime) != (0o644,0,0,0):
                    raise RuntimeError("Unexpected archive metadata")
            archive.extractall(work, filter="data")
        manifest = json.loads((work / "source-manifest.json").read_text())
        if set(manifest) != set(MEMBERS):
            raise RuntimeError("Manifest member mismatch")
        for name, digest in manifest.items():
            if hashlib.sha256((work / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError("Manifest hash mismatch")
        rebuilt = root / "rebuilt.tar.gz"
        run(sys.executable, "tools/package_history_study.py", str(rebuilt), cwd=work)
        if rebuilt.read_bytes() != first:
            raise RuntimeError("Relocated package differs")
        (work / "build").mkdir()
        run("c++", "-O2", "-std=c++20", "-Wall", "-Wextra", "-Wpedantic",
            "src/main.cpp", "-o", "build/columnproof", cwd=work)
        run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p",
            "history_count_test.py", "-v", cwd=work)
    destination.write_bytes(first)
    print(f"Verified relocated native history kit bytes={len(first)} sha256={hashlib.sha256(first).hexdigest()}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: verify_history_study.py OUTPUT.tar.gz")
    verify(Path(sys.argv[1]))
