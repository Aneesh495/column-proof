"""Mirror compression counts against a separate reachable-position traversal."""
import unittest

from oracle import Rules,candidates
from small import family


class MirrorTests(unittest.TestCase):
    def test_mirror_orbits_and_exact_packed_cache(self):
        rules=Rules(3,3,3)
        seen=set()
        def walk(board,ply,terminal=False):
            if board in seen:return
            seen.add(board)
            if not terminal:
                for _,child,won in candidates(rules,board,ply):walk(child,ply+1,won)
        walk(rules.empty(),0)
        report=family(rules)
        self.assertEqual(report["states"],len(seen))
        self.assertEqual(report["mirror_orbits"],len({min(b,b[::-1]) for b in seen}))
        self.assertEqual(report["self_mirrored"],sum(b==b[::-1] for b in seen))
        self.assertEqual(2*report["mirror_orbits"],report["states"]+report["self_mirrored"])
        self.assertLess(report["mirror_cache_entries"],report["ordinary_cache_entries"])
