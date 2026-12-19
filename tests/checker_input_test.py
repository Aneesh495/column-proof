"""The native checker must not report success when its input ends mid-record."""

import subprocess
import unittest

CHECKER = ['build/columnproof-check', '22', '30000']


def check(payload):
    return subprocess.run(CHECKER, input=payload, text=True, capture_output=True, timeout=120)


class CheckerInput(unittest.TestCase):
    def test_complete_records_still_succeed(self):
        for payload in ('', '\n', '4444 1\n', '4444 1', '4444 1\n4444 2\n'):
            with self.subTest(payload=payload):
                result = check(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = sum(1 for line in payload.splitlines() if line.strip())
                self.assertEqual(len(result.stdout.splitlines()), expected)

    def test_truncated_or_trailing_records_are_rejected(self):
        for payload in ('4444 1\nzz\n', '4444 1\n4444\n', '4444 1 extra\n', '4444 1\n4444 '):
            with self.subTest(payload=payload):
                result = check(payload)
                self.assertEqual(result.returncode, 2)
                self.assertIn('incomplete record', result.stderr)


if __name__ == '__main__':
    unittest.main()
