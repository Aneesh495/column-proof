"""Independently replay every frozen query campaign row and honest unknown."""
from copy import deepcopy
import unittest

from query_campaign import collect, verify, digest, workload, LADDER_SPEC


class QueryCampaignTest(unittest.TestCase):
    def test_quick_exact_coverage_and_unresolved_budget(self):
        receipt=collect("quick")
        actual=verify(receipt)
        groups=actual["groups"]
        self.assertEqual(actual["attempted"],168)
        self.assertEqual(sum(row["attempted"] for row in groups.values()),168)
        for name,row in groups.items():
            self.assertEqual(row["attempted"],row["verified_exact"]+row["verified_bounded"]+row["inconclusive"])
            self.assertGreaterEqual(row["checked_thresholds"]+row["unknown_thresholds"],2*row["attempted"])
        self.assertEqual(groups["zero-budget"]["inconclusive"],8)
        self.assertEqual(groups["zero-budget"]["verified_exact"],0)
        self.assertEqual(groups["zero-budget"]["unknown_thresholds"],16)
        self.assertGreater(groups["early-win"]["verified_exact"],0)
        self.assertGreater(groups["late-unfiltered"]["verified_exact"],0)
        print("independent arbitrary-query campaign:",groups)
        forged=deepcopy(receipt)
        forged["payload"]["rows"].pop()
        forged["sha256"]=digest(forged["payload"])
        with self.assertRaisesRegex(ValueError,"denominator mismatch"):
            verify(forged)
        forged=deepcopy(receipt)
        forged["payload"]["rows"][0]["case"]["moves"]="4"
        forged["sha256"]=digest(forged["payload"])
        with self.assertRaisesRegex(ValueError,"frozen reference mismatch"):
            verify(forged)

    def test_budget_ladder_real_bounded_and_independent_replay(self):
        cases = workload("ladder")
        self.assertEqual(len(cases),72)
        self.assertEqual(len({r["moves"] for r in cases}),24)
        tiers = [[r["moves"] for r in cases if r["budget"] == mode] for mode in LADDER_SPEC["node_budgets"]]
        self.assertEqual(tiers[0],tiers[1])
        self.assertEqual(tiers[1],tiers[2])
        receipt = collect("ladder")
        actual = verify(receipt)
        self.assertEqual((actual["attempted"],actual["distinct_witnesses"]),(72,24))
        groups = actual["groups"]
        self.assertEqual(len(groups),12)
        self.assertEqual(sum(row["verified_bounded"] for row in groups.values()) +
                         sum(row["verified_exact"] for row in groups.values()) +
                         sum(row["inconclusive"] for row in groups.values()),72)
        self.assertGreater(sum(row["verified_bounded"] for row in groups.values()),0)
        for name, row in groups.items():
            self.assertEqual(row["attempted"],6)
            self.assertLessEqual(row["verified_width_total"],row["claimed_width_total"])
        print("independent arbitrary-query ladder:",groups)
        # Changing the resource profile, even after recomputing the digest,
        # must not silently change the predeclared workload or checker budget.
        forged = deepcopy(receipt)
        forged["payload"]["limits"] = deepcopy(forged["payload"]["limits"])
        forged["payload"]["limits"]["node_budgets"]["tight"] = 8192
        forged["sha256"] = digest(forged["payload"])
        with self.assertRaisesRegex(ValueError,"unsupported campaign"):
            verify(forged)


if __name__=="__main__":
    unittest.main()
