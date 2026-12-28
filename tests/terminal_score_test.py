"""A complete one-visit tactical score must agree with scalar game semantics."""
import json
import subprocess
import unittest
from tactics_test import corpus, scalar_tactics, RULES


def batch(paths, nodes):
    result = subprocess.run(
        ["build/columnproof", "batch", "--value-only", "--cache", "12",
         "--nodes", str(nodes), "--ms", "1000"],
        input="".join(path + "\n" for path in paths), text=True,
        capture_output=True, check=True, timeout=30,
    )
    return [json.loads(line) for line in result.stdout.splitlines()]


class TerminalScoreAudit(unittest.TestCase):
    def test_tactical_exact_score_with_one_visit(self):
        controls = []
        counts = {"win": 0, "loss": 0, "draw": 0}
        for path in corpus():
            row = scalar_tactics(path)
            if row["terminal"]:
                continue
            remaining = RULES.capacity - len(path)
            if row["immediate_wins"]:
                score, kind = remaining, "win"
            elif not row["non_losing"]:
                score, kind = -(remaining - 1), "loss"
            elif remaining <= 2:
                score, kind = 0, "draw"
            else:
                continue
            counts[kind] += 1
            controls.append((path, score, kind))
        self.assertGreater(counts["win"], 0)
        self.assertGreater(counts["loss"], 0)
        rows = batch([p for p, _, _ in controls], 1)
        self.assertEqual(len(rows), len(controls))
        for (path, score, kind), row in zip(controls, rows, strict=True):
            self.assertEqual(row["range"], [score, score], path)
            self.assertEqual(row["status"], "exact", path)
            self.assertEqual(row["wdl"], kind, path)
            self.assertEqual(row["nodes"], 1, path)
        # A zero visit budget must not silently acquire tactical proof.
        for row in batch([p for p, _, _ in controls[:20]], 0):
            self.assertEqual(row["nodes"], 0)
            self.assertEqual(row["status"], "bounded")
            self.assertEqual(row["stop"], "node-limit")
        print(f"one-visit native tactical distance controls: {counts}")


if __name__ == "__main__":
    unittest.main()
