"""Independent scalar oracle on exactly one non-losing drop, without an immediate win."""
import json
from random import Random
import subprocess
import unittest

from oracle import Rules, candidates, oracle


class ForcedOrderingAudit(unittest.TestCase):
    def test_single_surviving_drop_keeps_exact_late_value(self):
        rules = Rules()
        rng = Random(1035)
        controls = {}
        for _ in range(2000):
            board, path = rules.empty(), ""
            for ply in range(38):
                options = [(i, child) for i, child, won in candidates(rules, board, ply) if not won]
                if not options:
                    break
                index, board = rng.choice(options)
                path += str(index + 1)
                if 32 <= len(path) <= 36:
                    moves = candidates(rules, board, len(path))
                    safe = [i for i, child, won in moves if won or not any(
                        reply[2] for reply in candidates(rules, child, len(path) + 1))]
                    if len(safe) == 1 and not any(move[2] for move in moves):
                        controls[path] = oracle(rules)(board, len(path))
                    if len(controls) >= 100:
                        break
            if len(controls) >= 100:
                break
        self.assertEqual(len(controls), 100)
        run = subprocess.run(
            ["build/columnproof", "batch", "--value-only", "--cache", "14",
             "--nodes", "1000000", "--ms", "1000"],
            input="".join(path + "\n" for path in controls),
            text=True, capture_output=True, check=True, timeout=30)
        rows = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(len(rows), len(controls))
        for (path, score), row in zip(controls.items(), rows, strict=True):
            self.assertEqual(row["status"], "exact", path)
            self.assertEqual(row["range"], [score, score], path)
