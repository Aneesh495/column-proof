"""Independently replay root and move bounds from any legal game witness.

A search receipt is not a universal solution or a signature. A checker
resource limit is recorded as inconclusive, never as a false predicate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from oracle import Rules, distance, label

ROOT = Path(__file__).resolve().parents[1]
RULES = Rules()
FORMAT = "columnproof-query-receipt-v1"
ENGINE = ROOT / "build/columnproof"
CHECKER = ROOT / "build/columnproof-check"
FIELDS = {"moves", "status", "range", "candidate", "optimal", "movescores",
          "candidate_proved", "alternatives_complete", "wdl", "distance"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def limits_checked(limits):
    require(type(limits) is dict and set(limits) == {"cache", "ms", "nodes", "check_ms", "check_nodes"},
            "invalid query limits")
    for key, lo, hi in (("cache", 12, 22), ("ms", 1, 60000), ("nodes", 0, 1000000000),
                        ("check_ms", 1, 2000), ("check_nodes", 0, 10000000)):
        require(type(limits[key]) is int and lo <= limits[key] <= hi, "query limit out of range")
    return limits


def bounds(value, unseen=False):
    require(type(value) is list and len(value) == 2 and all(type(x) is int for x in value),
            "invalid interval")
    if unseen and value == [-63, 63]:
        return None
    require(-42 <= value[0] <= value[1] <= 42, "interval out of range")
    return value


def claim_obligations(claim):
    require(type(claim) is dict and set(claim) == FIELDS, "invalid query claim shape")
    moves = claim["moves"]
    board, won = RULES.replay(moves)
    legal = [] if won else [c + 1 for c in RULES.legal(board)]
    lo, hi = bounds(claim["range"])
    exact = lo == hi
    require(claim["status"] == ("exact" if exact else "bounded"), "status disagrees with bounds")
    wdl = "win" if lo > 0 else "loss" if hi < 0 else "draw" if exact else None
    require(claim["wdl"] == wdl, "WDL disagrees with interval")
    expected_distance = distance(RULES, lo, len(moves)) if exact else None
    require(claim["distance"] == expected_distance, "distance disagrees with score")
    if not legal:
        require(exact and lo == (len(moves) - 43 if won else 0), "terminal score disagrees")
    candidate = claim["candidate"]
    require((type(candidate) is int and candidate in legal) if legal else candidate is None, "candidate illegal")
    optimal = claim["optimal"]
    require(type(optimal) is list and all(type(c) is int and c in legal for c in optimal)
            and optimal == sorted(set(optimal)), "invalid optimal columns")
    require(type(claim["candidate_proved"]) is bool and claim["candidate_proved"] == bool(optimal),
            "candidate proof flag disagrees")
    require(not optimal or (exact and candidate in optimal), "unproved optimal claim")
    rows = claim["movescores"]
    require(type(rows) is list and all(type(row) is dict and set(row) == {"column", "range"} for row in rows),
            "invalid move rows")
    require([row["column"] for row in rows] == legal and all(type(row["column"]) is int for row in rows),
            "move coverage disagrees with legal board")
    alternatives = {row["column"]: bounds(row["range"], unseen=True) for row in rows}
    complete = all(v is not None and v[0] == v[1] for v in alternatives.values())
    require(type(claim["alternatives_complete"]) is bool and claim["alternatives_complete"] == complete,
            "alternative completeness disagrees")
    if complete and legal:
        maximum = max(v[0] for v in alternatives.values())
        require(exact and lo == maximum and optimal == [c for c, v in alternatives.items() if v[0] == maximum],
                "complete moves disagree with exact root")
    for c in optimal:
        require(alternatives[c] is not None and alternatives[c][0] >= lo, "optimal candidate lacks lower bound")

    obligations = {}
    def add(history, threshold, holds):
        # Convert side-to-move negamax into the independent checker's
        # first-player absolute threshold predicate, including terminal children.
        if len(history) % 2:
            threshold, holds = 1 - threshold, not holds
        key = (history, threshold)
        require(key not in obligations or obligations[key] == holds, "contradictory thresholds")
        obligations[key] = holds
    def interval(history, lower, upper):
        add(history, lower, True)
        add(history, upper + 1, False)
    interval(moves, lo, hi)
    for c, value in alternatives.items():
        if value is not None:
            interval(moves + str(c), -value[1], -value[0])
    return [{"moves": m, "threshold": k, "expected": obligations[(m, k)]}
            for m, k in sorted(obligations)]


def checked_obligations(claim, limits):
    limits_checked(limits)
    obligations = claim_obligations(claim)
    payload = "".join(f'{row["moves"] or "."} {row["threshold"]}\n' for row in obligations)
    command = [str(CHECKER), str(limits["cache"]), str(limits["check_ms"]),
               "--report-unknown", str(limits["check_nodes"])]
    try:
        proc = subprocess.run(command, input=payload, capture_output=True, text=True,
                              timeout=(limits["check_ms"] / 1000 + 3) * len(obligations) + 5, check=False)
    except subprocess.TimeoutExpired:
        return [dict(row, verdict="unknown", nodes=None, microseconds=None) for row in obligations]
    require(proc.returncode == 0, "independent checker failed: " + proc.stderr.strip())
    replies = proc.stdout.splitlines()
    require(len(replies) == len(obligations), "independent checker output incomplete")
    checked = []
    for row, line in zip(obligations, replies, strict=True):
        parts = line.split()
        require(len(parts) == 3 and parts[0] in ("0","1","?") and
                all(v.isdecimal() for v in parts[1:]), "malformed independent checker result")
        if parts[0] != "?":
            require(int(parts[0]) == int(row["expected"]),
                    f'independent checker contradicted {row["moves"]!r} threshold {row["threshold"]}')
        checked.append(dict(row, verdict="unknown" if parts[0]=="?" else "verified",
                            nodes=int(parts[1]), microseconds=int(parts[2])))
    return checked


def summarize_checks(obligations):
    checked = sum(row["verdict"] == "verified" for row in obligations)
    return {"status": "verified-bounds" if checked == len(obligations) else "inconclusive",
            "checked": checked, "unknown": len(obligations) - checked, "obligations": len(obligations)}


def check_claim(claim, limits):
    return summarize_checks(checked_obligations(claim, limits))


def collect(moves, limits):
    RULES.replay(moves)
    limits_checked(limits)
    command = [str(ENGINE), "query", moves, "--cache", str(limits["cache"]),
               "--ms", str(limits["ms"]), "--nodes", str(limits["nodes"])]
    proc = subprocess.run(command, capture_output=True, text=True, check=True,
                          timeout=limits["ms"] / 1000 + 10)
    raw = json.loads(proc.stdout)
    require(raw.get("moves") == moves, "producer did not return the requested witness")
    claim = {key: raw[key] for key in FIELDS}
    result = check_claim(claim, limits)
    payload = {"format": FORMAT, "claim": claim, "limits": limits,
               "producer_sha256": file_digest(ENGINE), "checker_sha256": file_digest(CHECKER),
               "recorded_check": result}
    return {"payload": payload, "sha256": digest(payload)}


def receipt_payload(receipt):
    require(type(receipt) is dict and set(receipt) == {"payload", "sha256"}, "invalid receipt")
    payload = receipt["payload"]
    require(type(payload) is dict and set(payload) == {"format","claim","limits","producer_sha256",
            "checker_sha256","recorded_check"} and payload["format"] == FORMAT, "unsupported receipt")
    require(digest(payload) == receipt["sha256"], "receipt digest mismatch")
    return payload


def replay(receipt):
    payload = receipt_payload(receipt)
    # Never accept the recorded result as evidence. Rerun independently,
    # using only the explicitly recorded claim and declared bounded limits.
    actual = check_claim(payload["claim"], payload["limits"])
    return dict(actual, recorded_check_matches=(payload["recorded_check"] == actual),
                checker_identity_matches=(payload["checker_sha256"] == file_digest(CHECKER)))



def explain(receipt):
    """Recheck, then expose the actual provenance of each root and move claim."""
    payload = receipt_payload(receipt)
    claim = payload["claim"]
    rows = checked_obligations(claim, payload["limits"])
    summary = summarize_checks(rows)
    moves = claim["moves"]

    def report(history, interval):
        if interval is None:
            return {"range": None, "status": "not-reported", "thresholds": []}
        checks = [row for row in rows if row["moves"] == history]
        require(len(checks) == 2, "interval missing checker thresholds")
        return {"range": interval,
                "status": "verified" if all(row["verdict"] == "verified" for row in checks) else "inconclusive",
                "thresholds": checks}

    root = report(moves, claim["range"])
    alternatives = [{"column": row["column"],
                     **report(moves + str(row["column"]), bounds(row["range"], unseen=True))}
                    for row in claim["movescores"]]
    candidate = claim["candidate"]
    candidate_row = next((row for row in alternatives if row["column"] == candidate), None)
    proved = bool(candidate_row and root["status"] == "verified" and
                  candidate in claim["optimal"] and candidate_row["status"] == "verified")
    return {
        "format": "columnproof-query-explanation-v1", "moves": moves,
        **summary, "root": root, "alternatives": alternatives,
        "recommendation": {"column": candidate, "status": "none" if candidate is None else
                           "verified-optimal" if proved else "not-independently-proved"},
        "recorded_check_matches": payload["recorded_check"] == summary,
        "checker_identity_matches": payload["checker_sha256"] == file_digest(CHECKER),
        "receipt_sha256": receipt["sha256"],
    }


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collect")
    c.add_argument("moves")
    c.add_argument("output", type=Path)
    for name, default in (("cache", 18), ("ms", 1000), ("nodes", 2000000),
                          ("check-ms", 500), ("check-nodes", 2000000)):
        c.add_argument("--" + name, type=int, default=default)
    v = sub.add_parser("verify")
    v.add_argument("receipt", type=Path)
    e = sub.add_parser("explain")
    e.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "collect":
            result = collect(args.moves, {k: getattr(args, k) for k in
                             ("cache","ms","nodes","check_ms","check_nodes")})
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(result, stream, indent=2, sort_keys=True)
                stream.write("\n")
            report = result["payload"]["recorded_check"]
        else:
            require(args.receipt.stat().st_size <= 65536, "receipt too large")
            source = json.loads(args.receipt.read_text(encoding="utf-8"))
            report = explain(source) if args.command == "explain" else replay(source)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["status"] == "verified-bounds" else 3
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(2, f"query receipt rejected: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
