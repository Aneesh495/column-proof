from copy import deepcopy
import unittest
from root_campaign import collect,replay,digest


class RootCampaign(unittest.TestCase):
    def test_quick_unique_root_sample_and_semantic_controls(self):
        doc = collect("quick")
        evidence = replay(doc)
        self.assertEqual(evidence["distinct_canonical_positions"],140)
        self.assertTrue(evidence["checker_identity_matches"])
        self.assertEqual(sum(x["attempted"] for x in evidence["groups"].values()),140)
        for row in evidence["groups"].values():
            self.assertEqual(row["attempted"],row["scalar_interval_agreement"])
            self.assertEqual(row["attempted"],row["verified_exact"]+row["verified_bounded"]+row["inconclusive"])
        self.assertGreater(sum(r["verified_exact"] for r in evidence["groups"].values()),0)
        forged = deepcopy(doc)
        forged["payload"]["rows"].pop()
        forged["sha256"] = digest(forged["payload"])
        with self.assertRaisesRegex(ValueError,"denominator mismatch"):
            replay(forged)
        forged = deepcopy(doc)
        row = forged["payload"]["rows"][0]
        score = row["case"]["score"]
        false = -42 if score != -42 else 42
        row["claim"]["range"] = [false,false]
        forged["sha256"] = digest(forged["payload"])
        with self.assertRaisesRegex(ValueError,"scalar score outside"):
            replay(forged)


if __name__=="__main__":
    unittest.main()
