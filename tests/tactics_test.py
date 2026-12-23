"""Independent scalar audit of the native tactical pruning rules."""
import json
from random import Random
import subprocess
import unittest

from oracle import Rules

RULES = Rules()
MIRROR = str.maketrans("1234567", "7654321")


def scalar_tactics(moves):
    board, won = RULES.replay(moves)
    terminal = won or len(moves) == RULES.capacity
    legal, immediate, safe = [], [], []
    if not terminal:
        player = len(moves) % 2 + 1
        for col in RULES.legal(board):
            legal.append(col + 1)
            child, victory = RULES.drop(board, col, player)
            if victory:
                immediate.append(col + 1)
                safe.append(col + 1)
            elif not any(RULES.drop(child, reply, 3 - player)[1]
                         for reply in RULES.legal(child)):
                safe.append(col + 1)
    return {"moves": moves, "terminal": terminal, "legal": legal,
            "immediate_wins": immediate, "non_losing": safe}


def corpus():
    rng = Random(0xC01A2026)
    moves = {"", "121212", "1212121",
             "236621256412444324752137557547335667136117"}
    for _ in range(128):
        board = RULES.empty()
        path = ""
        for ply in range(RULES.capacity):
            col = rng.choice(RULES.legal(board))
            board, won = RULES.drop(board, col, ply % 2 + 1)
            path += str(col + 1)
            if ply % 2 == 0 or won or ply == RULES.capacity - 1:
                moves.add(path)
                moves.add(path.translate(MIRROR))
            if won:
                break
    return sorted(moves, key=lambda path: (len(path), path))


def run_batch(histories):
    result = subprocess.run(
        ["build/columnproof", "tactics-batch"], input="".join(x + "\n" for x in histories),
        text=True, capture_output=True, check=True, timeout=10,
    )
    return [json.loads(line) for line in result.stdout.splitlines()]


class TacticalAudit(unittest.TestCase):
    def test_scalar_and_native_agree_across_reachable_positions(self):
        paths = corpus()
        rows = run_batch(paths)
        self.assertEqual(len(rows), len(paths))
        statistics = dict(positions=len(paths), nonwinning_positions=0, constrained_positions=0,
                          legal_drops=0, surviving_drops=0, forced_loss_positions=0)
        for path, actual in zip(paths, rows, strict=True):
            expected = scalar_tactics(path)
            self.assertEqual(actual, expected, path)
            if not expected["terminal"] and not expected["immediate_wins"]:
                statistics["nonwinning_positions"] += 1
                legal, safe = len(expected["legal"]), len(expected["non_losing"])
                statistics["legal_drops"] += legal
                statistics["surviving_drops"] += safe
                statistics["constrained_positions"] += safe < legal
                statistics["forced_loss_positions"] += safe == 0
        self.assertGreater(statistics["constrained_positions"], 0)
        self.assertGreater(statistics["forced_loss_positions"], 0)
        print(json.dumps(statistics, sort_keys=True))

    def test_single_query_and_invalid_moves(self):
        p = subprocess.run(["build/columnproof", "tactics", "121212"], capture_output=True,
                           text=True, check=True, timeout=2)
        self.assertEqual(json.loads(p.stdout), scalar_tactics("121212"))
        irrelevant = subprocess.run(["build/columnproof", "tactics", "121212", "--nodes", "0"],
                                    capture_output=True, text=True, timeout=2)
        self.assertEqual(irrelevant.returncode, 2)
        self.assertIn("no search options", irrelevant.stderr)
        bad = run_batch(["0", "1111111", "12121212", "1" * 100])
        self.assertEqual([row["error"] for row in bad],
                         ["invalid column", "full column", "move after terminal position",
                          "history exceeds board capacity"])


if __name__ == "__main__":
    unittest.main()
