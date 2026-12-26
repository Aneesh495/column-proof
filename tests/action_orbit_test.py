"""Independent scalar legal-column orbit certificates, not solver results."""
import json
import subprocess
import unittest

from oracle import Rules
from tactics_test import corpus

RULES = Rules()


def scalar_orbits(moves):
    board, won = RULES.replay(moves)
    terminal = won or len(moves) == RULES.capacity
    legal = [] if terminal else [col + 1 for col in RULES.legal(board)]
    mirror = board == board[::-1]
    todo = set(legal)
    groups = []
    while todo:
        first = min(todo)
        todo.remove(first)
        orbit = [first]
        reflected = 8 - first
        if mirror and reflected in todo:
            todo.remove(reflected)
            orbit.append(reflected)
        groups.append(orbit)
    fixed = [len(legal)]
    if mirror:
        fixed.append(int(4 in legal))
    return dict(moves=moves, terminal=terminal, stabilizer=2 if mirror else 1,
                legal=legal, orbits=groups, fixed_counts=fixed)


class ActionOrbitTest(unittest.TestCase):
    def test_native_orbits_match_reachable_scalar_positions(self):
        histories = sorted(set(corpus()) | {"", "17", "1177", "1212121"}, key=lambda p: (len(p), p))
        result = subprocess.run(["build/columnproof", "orbits-batch"],
                                input="".join(x + "\n" for x in histories),
                                text=True, capture_output=True, check=True, timeout=10)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(histories))
        for path, actual in zip(histories, rows, strict=True):
            self.assertEqual(actual, scalar_orbits(path), path)
            self.assertEqual(sum(actual["fixed_counts"]),
                             actual["stabilizer"] * len(actual["orbits"]), path)
        self.assertGreater(len(rows), 1000)

    def test_color_stabilizer_is_not_occupancy_stabilizer(self):
        self.assertEqual(scalar_orbits("17")["stabilizer"], 1)
        self.assertEqual(scalar_orbits("1177")["stabilizer"], 2)
        for path in ("", "17", "1177", "1212121"):
            p = subprocess.run(["build/columnproof", "orbits", path], text=True,
                               capture_output=True, check=True, timeout=2)
            self.assertEqual(json.loads(p.stdout), scalar_orbits(path))
        invalid = subprocess.run(["build/columnproof", "orbits", "0"], text=True,
                                 capture_output=True, check=True, timeout=2)
        self.assertEqual(json.loads(invalid.stdout)["error"], "invalid column")


if __name__ == "__main__":
    unittest.main()
