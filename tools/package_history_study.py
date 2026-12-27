"""Build a deterministic source-only archive of the native history study."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
MEMBERS = (
    "docs/history-source-kit.md",
    "src/board.hpp",
    "src/history.hpp",
    "src/main.cpp",
    "src/search.hpp",
    "tests/history_count_test.py",
    "tools/package_history_study.py",
    "tools/verify_history_study.py",
)

def package_bytes(root=ROOT):
    payloads = {name: (root / name).read_bytes() for name in MEMBERS}
    manifest = {name: hashlib.sha256(data).hexdigest()
                for name, data in sorted(payloads.items())}
    payloads["source-manifest.json"] = (
        json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, data in sorted(payloads.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o644
            member.uid = member.gid = member.mtime = 0
            archive.addfile(member, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0, compresslevel=0) as gz:
        gz.write(stream.getvalue())
    return out.getvalue()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: package_history_study.py OUTPUT.tar.gz")
    data = package_bytes()
    Path(sys.argv[1]).write_bytes(data)
    print(f"Native history archive bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}")
