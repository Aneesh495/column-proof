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

    def test_earliest_loss_proves_all_legal_move_scores_in_one_visit(self):
        controls = []
        for path in corpus():
            row = scalar_tactics(path)
            if not row["terminal"] and not row["immediate_wins"] and not row["non_losing"]:
                controls.append((path, row["legal"]))
        self.assertEqual(len(controls), 130)
        result = subprocess.run(
            ["build/columnproof", "batch", "--cache", "12",
             "--nodes", "1", "--ms", "1000"],
            input="".join(path + "\n" for path, _ in controls), text=True,
            capture_output=True, check=True, timeout=30,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(controls))
        for (path, legal), row in zip(controls, rows, strict=True):
            score = -(RULES.capacity - len(path) - 1)
            self.assertEqual(row["range"], [score, score], path)
            self.assertEqual(row["nodes"], 1, path)
            self.assertEqual(row["distance"], 2, path)
            self.assertEqual(row["optimal"], legal, path)
            self.assertEqual(row["outcome_optimal"], legal, path)
            self.assertEqual(row["distance_tradeoffs"], [], path)
            self.assertEqual(row["movescores"],
                             [{"column": col, "range": [score, score]} for col in legal], path)
            self.assertTrue(row["candidate_proved"], path)
            self.assertTrue(row["alternatives_complete"], path)
            self.assertIsNone(row["stop"], path)
            self.assertIn(row["candidate"], legal, path)
        for row in batch([path for path, _ in controls], 1):
            self.assertTrue(row["candidate_proved"])
            self.assertEqual(len(row["optimal"]), 1)
            self.assertIsNone(row["stop"])
        print(f"one-visit complete forced-loss support: {len(controls)} positions, "
              f"{sum(len(legal) for _, legal in controls)} legal drops")


if __name__ == "__main__":
    unittest.main()
