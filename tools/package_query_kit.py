"""Build and verify a reproducible offline native query-campaign source kit."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[1]
MEMBERS=(
    "Makefile","docs/query-kit.md","data/workload.json",
    "src/main.cpp","src/board.hpp","src/history.hpp","src/search.hpp","src/checker.cpp",
    "tools/arena.py","tools/oracle.py","tools/holdout.py","tools/proof.py",
    "tools/query_receipt.py","tools/query_campaign.py","tools/root_campaign.py",
    "tools/package_query_kit.py",
    "tests/query_campaign_test.py","tests/query_receipt_test.py","tests/root_campaign_test.py",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive_bytes(root=ROOT):
    raw={name:(root/name).read_bytes() for name in MEMBERS}
    manifest={name:sha(data) for name,data in raw.items()}
    raw["source-manifest.json"]=(json.dumps(manifest,sort_keys=True,separators=(",",":"))+"\n").encode()
    target=io.BytesIO()
    with gzip.GzipFile(fileobj=target,filename="",mode="wb",mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode="w|") as tar:
            for name,data in sorted(raw.items()):
                member=tarfile.TarInfo(name)
                member.size=len(data)
                member.mode=0o644
                member.uid=member.gid=member.mtime=0
                tar.addfile(member,io.BytesIO(data))
    return target.getvalue()


def require(condition,message):
    if not condition:
        raise ValueError(message)


def call(cwd,*command):
    subprocess.run(command,cwd=cwd,check=True,timeout=150)


def verify_bundle(destination):
    archive=archive_bytes()
    require(archive==archive_bytes(),"source package is not reproducible")
    with tempfile.TemporaryDirectory(prefix="query-kit-") as temp:
        work=Path(temp)/"relocated"
        work.mkdir()
        expected=set(MEMBERS)|{"source-manifest.json"}
        with tarfile.open(fileobj=io.BytesIO(archive),mode="r:gz") as tar:
            entries=tar.getmembers()
            require([m.name for m in entries]==sorted(expected),"source archive membership mismatch")
            for m in entries:
                require(m.isfile() and (m.mode,m.uid,m.gid,m.mtime)==(0o644,0,0,0),
                        "source archive metadata mismatch")
            tar.extractall(work,filter="data")
        manifest=json.loads((work/"source-manifest.json").read_text())
        require(set(manifest)==set(MEMBERS),"source manifest membership mismatch")
        require(all(sha((work/name).read_bytes())==checksum for name,checksum in manifest.items()),
                "source manifest hash mismatch")
        rebuilt=Path(temp)/"rebuilt.tar.gz"
        call(work,sys.executable,"tools/package_query_kit.py","pack",str(rebuilt))
        require(rebuilt.read_bytes()==archive,"relocated source archive differs")
        call(work,"make","build/columnproof","build/columnproof-check")
        call(work,"make","query-receipt","MOVES=7663722372177157133642212515","RECEIPT=build/receipt.json")
        call(work,"make","verify-query-receipt","RECEIPT=build/receipt.json")
        call(work,"make","explain-query-receipt","RECEIPT=build/receipt.json")
        call(work,sys.executable,"tools/query_campaign.py","collect","build/ladder.json","--profile","ladder")
        call(work,sys.executable,"tools/query_campaign.py","verify","build/ladder.json")
        call(work,"make","root-campaign","PROFILE=full")
        replayed=subprocess.run([sys.executable,"tools/root_campaign.py","verify","build/root-campaign.json"],
                                cwd=work,check=True,timeout=150,text=True,capture_output=True)
        summary=json.loads(replayed.stdout)
        require(summary["distinct_canonical_positions"]==10240 and summary["recorded_summary_matches"]
                and sum(group["verified_exact"] for group in summary["groups"].values())==10240,
                "relocated full scalar root sample incomplete")
        print(replayed.stdout.strip())
    destination.write_bytes(archive)
    print(f"Verified relocated native query kit: {len(MEMBERS)} source files, "
          f"{len(archive)} bytes, SHA256 {sha(archive)}")


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("mode",choices=("pack","verify"))
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    if args.mode=="verify":
        verify_bundle(args.output)
    else:
        args.output.write_bytes(archive_bytes())


if __name__=="__main__":
    main()
