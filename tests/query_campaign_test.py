"""Independently replay every frozen query campaign row and honest unknown."""
from copy import deepcopy
import unittest

from query_campaign import collect, verify, digest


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


if __name__=="__main__":
    unittest.main()
