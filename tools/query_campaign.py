"""Frozen arbitrary-query bound campaign; reports unknowns rather than hiding them."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

import arena
from holdout import frozen
from query_receipt import (CHECKER, ENGINE, FIELDS, claim_obligations, digest,
                           file_digest, require)

FORMAT = "columnproof-bound-campaign-v1"
SPEC = {"cache": 18, "ms": 100, "nodes": 100000,
        "check_ms": 100, "check_nodes": 50000, "batch_size": 64}


def workload(profile):
    require(profile in ("quick","full"), "unsupported campaign profile")
    spec = arena.config()
    known = [dict(row, reference="scalar", budget="ordinary") for row in
             arena.cases(spec, quick_mode=(profile == "quick"))]
    mirrors = [dict(row, group="reflection", moves=row["moves"].translate(arena.MIRROR))
               for row in known[::spec["mirror_step"]]]
    holdout = [(phase, moves) for phase, moves in frozen()]
    if profile == "quick":
        holdout = [row for phase in range(4) for row in
                   [x for x in holdout if x[0] == phase][:4]]
    extra = [dict(group=f"unfiltered-{phase}", moves=moves, score=None,
                  reference="independent-threshold-only", budget="ordinary")
             for phase, moves in holdout]
    zero = [dict(row, group="zero-budget", budget="zero") for row in known[:8]]
    return known + mirrors + extra + zero


def chunks(rows):
    for start in range(0,len(rows),SPEC["batch_size"]):
        yield rows[start:start+SPEC["batch_size"]]


def native_claims(cases):
    values = []
    for batch in chunks(cases):
        # Zero-budget cases remain separate even across an ordinary chunk.
        for mode in ("ordinary","zero"):
            positions = [row for row in batch if row["budget"] == mode]
            if not positions:
                continue
            command = [str(ENGINE),"batch","--cache",str(SPEC["cache"]),
                       "--ms",str(SPEC["ms"]),"--nodes",str(0 if mode == "zero" else SPEC["nodes"])]
            proc = subprocess.run(command,input="".join(row["moves"]+"\n" for row in positions),
                                  text=True,capture_output=True,check=True,timeout=90)
            raw = [json.loads(line) for line in proc.stdout.splitlines()]
            require(len(raw)==len(positions),"native campaign omitted a query")
            for case, row in zip(positions,raw,strict=True):
                require(row.get("moves")==case["moves"],"native campaign moved a witness")
                values.append({"case":case,"claim":{key:row[key] for key in FIELDS}})
    # Within each frozen chunk ordinary rows precede the final zero controls.
    require([row["case"] for row in values]==cases,"campaign order disagrees")
    return values


def verify_rows(rows, cases):
    require(type(rows) is list and len(rows)==len(cases),"campaign denominator mismatch")
    for row, case in zip(rows,cases,strict=True):
        require(type(row) is dict and set(row)=={"case","claim"} and row["case"]==case,
                "campaign witness or frozen reference mismatch")
        claim = row["claim"]
        require(claim["moves"]==case["moves"],"claim witness mismatch")
        claim_obligations(claim)
        if case["score"] is not None:
            lo,hi=claim["range"]
            require(lo<=case["score"]<=hi,"independent scalar score outside claimed bounds")


def replay_checks(rows):
    results=[]
    for batch in chunks(rows):
        # Run a separate independent checker stream for each resource profile.
        for mode in ("ordinary","zero"):
            selected=[row for row in batch if row["case"]["budget"]==mode]
            if not selected: continue
            claims=[claim_obligations(row["claim"]) for row in selected]
            obligations=[claim for group in claims for claim in group]
            payload="".join(f'{row["moves"] or "."} {row["threshold"]}\n' for row in obligations)
            limit=0 if mode=="zero" else SPEC["check_nodes"]
            command=[str(CHECKER),str(SPEC["cache"]),str(SPEC["check_ms"]),"--report-unknown",str(limit)]
            try:
                proc=subprocess.run(command,input=payload,text=True,capture_output=True,check=True,timeout=90)
                lines=proc.stdout.splitlines()
                require(len(lines)==len(obligations),"independent campaign omitted bounds")
            except subprocess.TimeoutExpired:
                # No incomplete stream can certify a claim.
                lines=["? 0 0"]*len(obligations)
            cursor=0
            for row, group in zip(selected,claims,strict=True):
                checked=0
                for expected,line in zip(group,lines[cursor:cursor+len(group)],strict=True):
                    fields=line.split()
                    require(len(fields)==3 and fields[0] in ("0","1","?") and
                            all(x.isdecimal() for x in fields[1:]),"invalid checker verdict")
                    if fields[0]=="?": continue
                    require(int(fields[0])==int(expected["expected"]),
                            f'independent campaign contradicted witness {expected["moves"]!r}')
                    checked+=1
                cursor+=len(group)
                results.append({"group":row["case"]["group"],"exact_claimed":row["claim"]["status"]=="exact",
                                "verified":checked==len(group),"checked":checked,
                                "unknown":len(group)-checked,
                                "candidate_claimed":row["claim"]["candidate_proved"]})
    return results


def summarize(results):
    groups={}
    for row in results:
        c=groups.setdefault(row["group"],Counter())
        c["attempted"]+=1
        c["exact_claimed"]+=int(row["exact_claimed"])
        c["verified_exact"]+=int(row["verified"] and row["exact_claimed"])
        c["verified_bounded"]+=int(row["verified"] and not row["exact_claimed"])
        c["inconclusive"]+=int(not row["verified"])
        c["checked_thresholds"]+=row["checked"]
        c["unknown_thresholds"]+=row["unknown"]
        c["verified_candidate"]+=int(row["verified"] and row["candidate_claimed"])
    return {name:dict(counts) for name,counts in sorted(groups.items())}


def collect(profile):
    cases=workload(profile)
    rows=native_claims(cases)
    verify_rows(rows,cases)
    report=summarize(replay_checks(rows))
    payload={"format":FORMAT,"profile":profile,"limits":SPEC,"workload_sha256":digest(cases),
             "engine_sha256":file_digest(ENGINE),"checker_sha256":file_digest(CHECKER),
             "rows":rows,"recorded_summary":report}
    return {"payload":payload,"sha256":digest(payload)}


def verify(receipt):
    require(type(receipt) is dict and set(receipt)=={"payload","sha256"},"invalid campaign receipt")
    payload=receipt["payload"]
    require(type(payload) is dict and set(payload)=={"format","profile","limits","workload_sha256",
            "engine_sha256","checker_sha256","rows","recorded_summary"} and
            payload["format"]==FORMAT and payload["limits"]==SPEC,"unsupported campaign receipt")
    require(digest(payload)==receipt["sha256"],"campaign digest mismatch")
    cases=workload(payload["profile"])
    require(digest(cases)==payload["workload_sha256"],"frozen workload digest mismatch")
    verify_rows(payload["rows"],cases)
    actual=summarize(replay_checks(payload["rows"]))
    return {"groups":actual,"attempted":len(cases),"recorded_summary_matches":actual==payload["recorded_summary"]}


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    c=sub.add_parser("collect")
    c.add_argument("output",type=Path)
    c.add_argument("--profile",choices=("quick","full"),default="quick")
    v=sub.add_parser("verify")
    v.add_argument("receipt",type=Path)
    args=parser.parse_args()
    try:
        if args.command=="collect":
            doc=collect(args.profile)
            with args.output.open("x",encoding="utf-8") as stream:
                json.dump(doc,stream,sort_keys=True,separators=(",",":"));stream.write("\n")
            print(json.dumps(doc["payload"]["recorded_summary"],sort_keys=True))
        else:
            require(args.receipt.stat().st_size<=60_000_000,"campaign too large")
            print(json.dumps(verify(json.loads(args.receipt.read_text())),sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as error:
        parser.exit(2,f"query campaign rejected: {error}\n")


if __name__=="__main__":
    main()
