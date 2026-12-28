"""Source-bound, separately replayed scalar root sample; not a strong solve."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

import arena
from oracle import Rules, distance
from query_receipt import CHECKER, ENGINE, bounds, digest, file_digest, require

RULES = Rules()
FORMAT = "columnproof-root-campaign-v1"
LIMITS = {"cache":18,"ms":100,"nodes":100000,"check_ms":100,
          "check_nodes":100000,"batch_size":256}
FIELDS = {"moves","status","range","wdl","distance"}


def workload(profile):
    require(profile in ("quick","full"), "invalid root campaign profile")
    cases = arena.cases(arena.config(), quick_mode=(profile=="quick"))
    identities = set()
    for row in cases:
        board, won = RULES.replay(row["moves"])
        require(not won, "root workload has terminal move")
        identities.add(min(board,board[::-1]))
    require(len(identities)==len(cases),"root sample includes duplicate canonical positions")
    return cases


def chunks(rows):
    for start in range(0,len(rows),LIMITS["batch_size"]):
        yield rows[start:start+LIMITS["batch_size"]]


def native(cases):
    results = []
    for part in chunks(cases):
        command = [str(ENGINE),"batch","--value-only","--cache",str(LIMITS["cache"]),
                   "--ms",str(LIMITS["ms"]),"--nodes",str(LIMITS["nodes"])]
        proc = subprocess.run(command,input="".join(row["moves"]+"\n" for row in part),
                              capture_output=True,text=True,check=True,timeout=60)
        raw = [json.loads(line) for line in proc.stdout.splitlines()]
        require(len(raw)==len(part),"native root stream omitted a row")
        results.extend({"case":case,"claim":{k:val[k] for k in FIELDS}}
                       for case,val in zip(part,raw,strict=True))
    return results


def validate(rows,cases):
    require(type(rows) is list and len(rows)==len(cases),"root campaign denominator mismatch")
    for row,expected in zip(rows,cases,strict=True):
        require(type(row) is dict and set(row)=={"case","claim"} and row["case"]==expected,
                "frozen scalar case mismatch")
        claim = row["claim"]
        require(type(claim) is dict and set(claim)==FIELDS and claim["moves"]==expected["moves"],
                "root claim witness or shape mismatch")
        lo,hi = bounds(claim["range"])
        exact = lo==hi
        require(lo<=expected["score"]<=hi,"literal scalar score outside native bounds")
        require(claim["status"]==("exact" if exact else "bounded"),"root status mismatch")
        wdl = "win" if lo>0 else "loss" if hi<0 else "draw" if exact else None
        require(claim["wdl"]==wdl,"root WDL mismatch")
        require(claim["distance"]==(distance(RULES,lo,len(claim["moves"])) if exact else None),
                "root distance mismatch")


def threshold_rows(claim):
    lo,hi = claim["range"]
    moves = claim["moves"]
    for threshold,holds in ((lo,True),(hi+1,False)):
        if len(moves)%2:
            threshold,holds = 1-threshold,not holds
        yield moves,threshold,holds


def independently_check(rows):
    groups = {}
    for part in chunks(rows):
        obligations = [item for row in part for item in threshold_rows(row["claim"])]
        command = [str(CHECKER),str(LIMITS["cache"]),str(LIMITS["check_ms"]),
                   "--report-unknown",str(LIMITS["check_nodes"])]
        data = "".join(f'{moves or "."} {k}\n' for moves,k,_ in obligations)
        try:
            proc = subprocess.run(command,input=data,capture_output=True,text=True,
                                  check=True,timeout=90)
            replies = proc.stdout.splitlines()
            require(len(replies)==len(obligations),"independent root stream omitted a predicate")
        except subprocess.TimeoutExpired:
            replies = ["? 0 0"]*len(obligations)
        for index,row in enumerate(part):
            count = 0
            for (moves,k,holds),line in zip(obligations[index*2:index*2+2],
                                            replies[index*2:index*2+2],strict=True):
                fields = line.split()
                require(len(fields)==3 and fields[0] in ("0","1","?") and
                        all(x.isdecimal() for x in fields[1:]),"malformed root checker verdict")
                if fields[0]=="?":
                    continue
                require(int(fields[0])==int(holds), f"independent root contradiction at {moves!r} {k}")
                count += 1
            c = groups.setdefault(row["case"]["group"],Counter())
            exact = row["claim"]["status"]=="exact"
            c["attempted"] += 1
            c["scalar_interval_agreement"] += 1
            c["scalar_exact_agreement"] += int(exact)
            c["verified_exact"] += int(exact and count==2)
            c["verified_bounded"] += int(not exact and count==2)
            c["inconclusive"] += int(count!=2)
            c["checked_thresholds"] += count
            c["unknown_thresholds"] += 2-count
    return {name:dict(c) for name,c in sorted(groups.items())}


def collect(profile):
    cases = workload(profile)
    rows = native(cases)
    validate(rows,cases)
    report = independently_check(rows)
    payload = {"format":FORMAT,"profile":profile,"limits":LIMITS,"workload_sha256":digest(cases),
               "engine_sha256":file_digest(ENGINE),"checker_sha256":file_digest(CHECKER),
               "rows":rows,"recorded_summary":report}
    return {"payload":payload,"sha256":digest(payload)}


def replay(receipt):
    require(type(receipt) is dict and set(receipt)=={"payload","sha256"},"invalid root receipt")
    p = receipt["payload"]
    require(type(p) is dict and set(p)=={"format","profile","limits","workload_sha256",
            "engine_sha256","checker_sha256","rows","recorded_summary"} and p["format"]==FORMAT
            and p["limits"]==LIMITS,"unsupported root receipt")
    require(digest(p)==receipt["sha256"],"root receipt digest mismatch")
    cases = workload(p["profile"])
    require(digest(cases)==p["workload_sha256"],"root workload digest mismatch")
    validate(p["rows"],cases)
    actual = independently_check(p["rows"])
    return {"distinct_canonical_positions":len(cases),"groups":actual,
            "recorded_summary_matches":actual==p["recorded_summary"],
            "checker_identity_matches":p["checker_sha256"]==file_digest(CHECKER),
            "scope":"root values only; finite independently checked sample, not arbitrary strong solve"}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command",required=True)
    c = sub.add_parser("collect")
    c.add_argument("output",type=Path)
    c.add_argument("--profile",choices=("quick","full"),default="quick")
    v = sub.add_parser("verify")
    v.add_argument("receipt",type=Path)
    args = parser.parse_args()
    try:
        if args.command=="collect":
            doc=collect(args.profile)
            with args.output.open("x",encoding="utf-8") as handle:
                json.dump(doc,handle,sort_keys=True,separators=(",",":"));handle.write("\n")
            report=doc["payload"]["recorded_summary"]
        else:
            require(args.receipt.stat().st_size<=60_000_000,"root receipt too large")
            report=replay(json.loads(args.receipt.read_text(encoding="utf-8")))
        print(json.dumps(report,sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as error:
        parser.exit(2,f"root campaign rejected: {error}\n")


if __name__=="__main__":
    main()
