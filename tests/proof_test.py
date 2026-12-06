import copy
import json
from pathlib import Path
import unittest

from proof import absolute_claim, check


class ProofTest(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(Path('web/proof.json').read_bytes())

    def test_independent_example(self):
        self.assertEqual(check(self.fixture)['positions'][0]['score'], 2)

    def test_missing_and_branch(self):
        mutation = copy.deepcopy(self.fixture)
        upper = mutation['positions'][0]['upper']
        mutation['claims'][upper]['children'].pop()
        with self.assertRaisesRegex(ValueError, 'insufficient'):
            check(mutation)

    def test_replayed_child(self):
        mutation = copy.deepcopy(self.fixture)
        lower = mutation['positions'][0]['lower']
        mutation['claims'][lower]['children'][0] = lower
        with self.assertRaisesRegex(ValueError, 'does not extend'):
            check(mutation)

    def test_false_terminal(self):
        mutation = copy.deepcopy(self.fixture)
        leaf = next(row for row in mutation['claims'] if row['rule'] == 'scalar')
        leaf['rule'] = 'terminal'
        with self.assertRaisesRegex(ValueError, 'invalid terminal'):
            check(mutation)

    def test_book_rejects_an_unwitnessed_optimal_reply(self):
        opening = json.loads(Path('data/opening-proof.json').read_bytes())
        reply = next(row for row in opening['book'] if row['moves'] == '2')
        reply['best'] = reply['columns'][0] = 2
        with self.assertRaisesRegex(ValueError, 'matching optimal witness'):
            check(opening, native=True)

    def test_opening_frontier_conversion_changes_perspective_only_on_odd_plies(self):
        self.assertEqual(absolute_claim({'moves': '7', 'threshold': 4, 'holds': False}), (('1', -3), True))
        self.assertEqual(absolute_claim({'moves': '74', 'threshold': -2, 'holds': False}), (('14', -2), False))


if __name__ == '__main__':
    unittest.main()
