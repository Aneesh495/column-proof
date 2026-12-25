"""Outcome-preserving alternatives and distance-optimal actions are distinct."""
import functools
import json
import random
import subprocess
import unittest
from oracle import Rules, candidates, oracle

RULES=Rules()
def batch(paths, nodes=1000000):
    result=subprocess.run(["build/columnproof","batch","--cache","14","--ms","1000","--nodes",str(nodes)],
                          input="".join(p+"\n" for p in paths),text=True,capture_output=True,
                          check=True,timeout=30)
    return [json.loads(line) for line in result.stdout.splitlines()]

class OutcomeSupport(unittest.TestCase):
    def test_complete_versus_incomplete_support(self):
        row=batch([""],nodes=0)[0]
        self.assertIsNone(row["outcome_optimal"])
        self.assertIsNone(row["distance_tradeoffs"])
        terminal=batch(["1212121"])[0]
        self.assertEqual(terminal["outcome_optimal"],[])
        self.assertEqual(terminal["distance_tradeoffs"],[])

    def test_late_game_support_against_scalar_minimax(self):
        rng=random.Random(816)
        histories=set()
        while len(histories)<80:
            s=RULES.empty(); path=""
            for ply in range(rng.randrange(34,41)):
                safe=[(c,child) for c,child,won in candidates(RULES,s,ply) if not won]
                if not safe:break
                c,s=rng.choice(safe);path+=str(c+1)
            if len(path)>=34:histories.add(path)
        value=oracle(RULES)
        sign=lambda v:(v>0)-(v<0)
        tradeoffs=0
        for path,row in zip(sorted(histories),batch(sorted(histories)),strict=True):
            board,won=RULES.replay(path);self.assertFalse(won)
            scores={c+1:RULES.capacity-len(path) if won else -value(child,len(path)+1)
                    for c,child,won in candidates(RULES,board,len(path))}
            best=max(scores.values())
            expected=[c for c,v in scores.items() if sign(v)==sign(best)]
            distance=[c for c in expected if scores[c]!=best]
            self.assertTrue(row["alternatives_complete"],path)
            self.assertEqual(row["outcome_optimal"],expected,path)
            self.assertEqual(row["distance_tradeoffs"],distance,path)
            tradeoffs+=bool(distance)
        self.assertGreater(tradeoffs,0)
        print(f"80 exact late positions; {tradeoffs} had outcome-equivalent but distance-suboptimal moves")
