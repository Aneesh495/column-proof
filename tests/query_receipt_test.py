"""Verify declared arbitrary-witness bounds with the independent native checker."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from oracle import Rules, oracle
from query_receipt import collect, digest, replay, check_claim, claim_obligations, explain
from holdout import frozen

ROOT = Path(__file__).resolve().parents[1]
LIMITS = dict(cache=18, ms=1500, nodes=5000000, check_ms=800, check_nodes=5000000)
DEMO = "7663722372177157133642212515"
DRAW = "236621256412444324752137557547335667136117"


class QueryReceipt(unittest.TestCase):
    def test_exact_root_and_all_move_claims_replay(self):
        receipt = collect(DEMO, LIMITS)
        payload = receipt["payload"]
        self.assertEqual(payload["claim"]["range"], [2, 2])
        self.assertTrue(payload["claim"]["candidate_proved"])
        self.assertEqual(payload["claim"]["candidate"], 6)
        self.assertTrue(payload["claim"]["alternatives_complete"])
        self.assertEqual(payload["recorded_check"]["status"], "verified-bounds")
        self.assertEqual(replay(receipt)["status"], "verified-bounds")
        self.assertTrue(replay(receipt)["recorded_check_matches"])

    def test_unfiltered_late_queries_match_independent_scalar_values(self):
        rules = Rules()
        solve = oracle(rules)
        samples = [moves for group, moves in frozen() if group == 3][:12]
        self.assertEqual(len(samples), 12)
        checks = 0
        for moves in samples:
            with self.subTest(moves=moves):
                receipt = collect(moves, LIMITS)
                claim = receipt["payload"]["claim"]
                board, won = rules.replay(moves)
                self.assertFalse(won)
                self.assertEqual(claim["range"], [solve(board, len(moves))] * 2)
                self.assertEqual(receipt["payload"]["recorded_check"]["status"], "verified-bounds")
                self.assertEqual(replay(receipt)["status"], "verified-bounds")
                checks += receipt["payload"]["recorded_check"]["checked"]
        print(f"query receipt independent scalar late controls={len(samples)} checked bounds={checks}")

    def test_terminal_and_expired_budget_do_not_invent_results(self):
        limits = dict(LIMITS, nodes=0, check_nodes=0)
        for moves, score in (("1212121", -36), (DRAW, 0)):
            receipt = collect(moves, limits)
            self.assertEqual(receipt["payload"]["claim"]["range"], [score]*2)
            self.assertEqual(replay(receipt)["status"], "verified-bounds")
        receipt = collect("", limits)
        self.assertEqual(receipt["payload"]["claim"]["status"], "bounded")
        self.assertFalse(receipt["payload"]["claim"]["candidate_proved"])
        self.assertEqual(receipt["payload"]["recorded_check"]["status"], "inconclusive")
        self.assertEqual(replay(receipt)["unknown"], 2)
        forged = deepcopy(receipt)
        forged["payload"]["recorded_check"] = dict(status="verified-bounds", checked=2, unknown=0, obligations=2)
        forged["sha256"] = digest(forged["payload"])
        result = replay(forged)
        self.assertEqual(result["status"], "inconclusive")
        self.assertFalse(result["recorded_check_matches"])

    def test_rehashed_false_exact_bound_rejected_semantically(self):
        receipt = collect(DEMO, LIMITS)
        claim = receipt["payload"]["claim"]
        claim["range"] = [3, 3]
        claim["distance"] = 43 - 3 - len(DEMO)
        claim["optimal"] = []
        claim["candidate_proved"] = False
        claim["alternatives_complete"] = False
        for row in claim["movescores"]:
            row["range"] = [-63,63]
        receipt["sha256"] = digest(receipt["payload"])
        with self.assertRaisesRegex(ValueError, "independent checker contradicted"):
            replay(receipt)

    def test_cli_roundtrip_and_invalid_claim_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "receipt.json"
            command = [sys.executable, str(ROOT/"tools/query_receipt.py")]
            first = subprocess.run(command + ["collect", "1212121", str(target), "--nodes", "0", "--check-nodes", "0"],
                                   capture_output=True, text=True, timeout=10)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run(command + ["verify", str(target)], capture_output=True, text=True, timeout=10)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(json.loads(second.stdout)["status"], "verified-bounds")
            invalid = subprocess.run(command + ["collect", "12121218", str(Path(tmp)/"bad.json")],
                                     capture_output=True, text=True, timeout=10)
            self.assertEqual(invalid.returncode, 2)
            self.assertFalse((Path(tmp)/"bad.json").exists())
        claim = collect(DEMO, LIMITS)["payload"]["claim"]
        for field, value in (("candidate",8),("movescores",[]),("candidate_proved",False),
                             ("status","bounded"),("wdl","draw")):
            altered = dict(claim, **{field:value})
            with self.assertRaises(ValueError):
                claim_obligations(altered)

    def test_explain_real_root_move_and_candidate_provenance(self):
        receipt = collect(DEMO, LIMITS)
        result = explain(receipt)
        self.assertEqual(result["format"], "columnproof-query-explanation-v1")
        self.assertEqual(result["root"]["range"], [2,2])
        self.assertEqual(result["root"]["status"], "verified")
        self.assertEqual(result["recommendation"], {"column":6,"status":"verified-optimal"})
        self.assertTrue(all(row["status"] == "verified" for row in result["alternatives"]))
        self.assertEqual(sum(len(row["thresholds"]) for row in result["alternatives"])
                         + len(result["root"]["thresholds"]), result["obligations"])
        self.assertTrue(result["checker_identity_matches"])
        self.assertTrue(result["recorded_check_matches"])

    def test_explain_unseen_intervals_and_rehashed_record_never_certifies(self):
        receipt = collect("",dict(LIMITS,nodes=0,check_nodes=0))
        receipt["payload"]["recorded_check"] = dict(status="verified-bounds",checked=2,unknown=0,obligations=2)
        receipt["sha256"] = digest(receipt["payload"])
        result = explain(receipt)
        self.assertEqual(result["root"]["status"],"inconclusive")
        self.assertTrue(all(row["status"] == "not-reported" and row["range"] is None
                            for row in result["alternatives"]))
        self.assertEqual(result["recommendation"]["status"],"not-independently-proved")
        self.assertFalse(result["recorded_check_matches"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"receipt.json"
            path.write_text(json.dumps(receipt))
            result = subprocess.run([sys.executable,str(ROOT/"tools/query_receipt.py"),"explain",str(path)],
                                    capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,3,result.stderr)
            self.assertEqual(json.loads(result.stdout)["root"]["status"],"inconclusive")


if __name__ == "__main__":
    unittest.main()
